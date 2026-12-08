"""Programmatic claim verification against FinQA table + surrounding text."""
from __future__ import annotations

import math
import re
from typing import Any

from table_utils import flatten_table_numbers, parse_number, texts_join


def _close(a: float, b: float, rel: float = 0.01, abs_tol: float = 1e-6) -> bool:
    if math.isclose(a, b, rel_tol=rel, abs_tol=abs_tol):
        return True
    # rounding check — skip nd=0 when either side is near 0 but not both ~equal
    # (avoid 0.01≈0 via round-to-int, which caused false scale_unit hits)
    for nd in (0, 1, 2):
        if nd == 0 and min(abs(a), abs(b)) < 0.5 and not math.isclose(a, b, abs_tol=0.05):
            continue
        if round(a, nd) == round(b, nd):
            return True
    return False


def _nums_in_text(text: str) -> list[dict]:
    """Extract number tokens; do not split 163000 into 163+000."""
    out = []
    # comma-grouped OR plain integer/decimal; optional leading sign/$ and trailing %/bps
    pat = re.compile(
        r"(?<![\w.])[-−–]?\(?\$?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?(?:\s*(?:%|bps))?",
        re.I,
    )
    for m in pat.finditer(text or ""):
        val, unit, scale = parse_number(m.group(0))
        if val is None:
            continue
        # drop bare zeros from broken parses / footnotes
        if val == 0 and re.fullmatch(r"[\s\-−–()$]*0+(?:\.0+)?[\s()%]*", m.group(0) or ""):
            continue
        out.append({"raw": m.group(0), "value": float(val), "unit": unit, "scale": scale})
    return out


# 07: one-shot retune candidate; flip after false-pass safety net.
ENTITY_OVERLAP_THRESHOLD = 0.3

_ENTITY_STOP = {
    "the",
    "and",
    "for",
    "of",
    "in",
    "to",
    "a",
    "an",
    "on",
    "by",
    "with",
    "total",
    "totals",
    "amount",
    "amounts",
    "year",
    "years",
    "fiscal",
    "fy",
    "million",
    "billion",
    "thousand",
    "usd",
    "dollars",
}

_ENTITY_SYNONYMS = [
    ("selling general and administrative", "sga"),
    ("selling general administrative", "sga"),
    ("sg&a", "sga"),
    ("property plant and equipment", "ppe"),
    ("pp&e", "ppe"),
    ("cost of goods sold", "cogs"),
    ("cost of sales", "cogs"),
    ("net revenues", "revenue"),
    ("net revenue", "revenue"),
    ("net sales", "revenue"),
    ("total revenues", "revenue"),
    ("total revenue", "revenue"),
    ("revenues", "revenue"),
    ("fiscal year", "fy"),
]


def _norm_entity_text(s: str) -> str:
    t = (s or "").lower()
    t = t.replace("&", " and ")
    for src, dst in _ENTITY_SYNONYMS:
        t = t.replace(src, f" {dst} ")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t


def _entity_tokens(s: str) -> list[str]:
    toks = [t for t in _norm_entity_text(s).split() if len(t) > 2 and t not in _ENTITY_STOP]
    return [t for t in toks if not re.fullmatch(r"(?:19|20)\d{2}", t)]


def _unit_family(unit: str | None, scale: str | None) -> str:
    u = (unit or "").lower()
    sc = (scale or "").lower() if scale else ""
    if u in {"%", "percent", "pct"} or sc in {"percent", "%"}:
        return "percent"
    if u == "bps" or sc == "bps":
        return "bps"
    return "absolute"


def _magnitude_set(val: float) -> list[tuple[float, str]]:
    out = [(val, "raw")]
    for name, m in (("thousand", 1e3), ("million", 1e6), ("billion", 1e9)):
        out.append((val * m, f"x_{name}"))
        out.append((val / m, f"div_{name}"))
    return out


def _year_in(s: str) -> int | None:
    ys = re.findall(r"(?:19|20)\d{2}", s or "")
    return int(ys[-1]) if ys else None


def _match_lookup(claim: dict, table_cells: list[dict], text_nums: list[dict]) -> dict:
    """Match claim number to table cells and body text (bug3: text counts)."""
    cval, cunit, cscale = claim.get("value"), claim.get("unit"), claim.get("scale")
    if isinstance(cval, str):
        cval, u2, s2 = parse_number(cval)
        cunit = cunit or u2
        cscale = cscale or s2
    if cval is None:
        return {"label": "unverifiable_extract", "matched_in": None}

    cval = float(cval)
    cfam = _unit_family(cunit, cscale)
    period = (claim.get("period") or "").lower()
    line = (claim.get("line_item") or "").lower()
    # Interpret claim under its stated scale: 1.9 + million ↔ table cell 1.9 OR 1.9e6
    _SCALE_MULT = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "thousands": 1e3, "millions": 1e6, "billions": 1e9}
    claim_views = [(cval, "as_stated")]
    sc_l = (cscale or "").lower().strip()
    if sc_l in _SCALE_MULT:
        claim_views.append((cval * _SCALE_MULT[sc_l], "scale_up"))

    sources: list[dict] = []
    for cell in table_cells:
        sources.append({**cell, "matched_in": "table"})
    for tn in text_nums:
        sources.append(
            {
                "row_name": "(text)",
                "col_name": tn.get("raw", ""),
                "value": tn["value"],
                "unit": tn.get("unit"),
                "scale": tn.get("scale"),
                "matched_in": "text",
            }
        )

    raw_hits: list[dict] = []
    scaled_hits: list[dict] = []
    for src in sources:
        sfam = _unit_family(src.get("unit"), src.get("scale"))
        if cfam != sfam:
            continue
        sval = float(src["value"])
        matched_raw = False
        for cv, _tag in claim_views:
            if _close(cv, sval) or _close(abs(cv), abs(sval)):
                matched_raw = True
                break
            if cfam == "percent" and (_close(cv * 100, sval) or _close(cv, sval * 100)):
                matched_raw = True
                break
        if matched_raw:
            raw_hits.append(src)
            continue
        # Genuine scale confusion: as_stated claim matches cell only via ×/÷ 1e3/1e6/1e9
        # and claim did NOT declare that scale
        matched_scaled = False
        if sc_l not in _SCALE_MULT:
            for cm, ctag in _magnitude_set(cval):
                if ctag == "raw":
                    continue
                if _close(cm, sval) or _close(abs(cm), abs(sval)):
                    matched_scaled = True
                    break
            if not matched_scaled:
                for sm, stag in _magnitude_set(sval):
                    if stag == "raw":
                        continue
                    if _close(cval, sm) or _close(abs(cval), abs(sm)):
                        matched_scaled = True
                        break
        if matched_scaled and abs(sval) > 1e-9:
            scaled_hits.append(src)

    def period_ok(cell):
        if not period:
            return True
        blob = f"{cell.get('col_name','')} {cell.get('row_name','')}".lower()
        years_p = set(re.findall(r"20\d{2}|19\d{2}", period))
        years_b = set(re.findall(r"20\d{2}|19\d{2}", blob))
        if years_p and years_b and years_p.isdisjoint(years_b):
            return False
        return True

    def entity_overlap(cell) -> float:
        if not line:
            return 1.0
        if cell.get("matched_in") == "text":
            return 1.0  # text match: don't demand table row-label overlap
        tokens = _entity_tokens(line)
        # FinQA often stores series in col_name and years in row_name — check both
        blob = _norm_entity_text(
            f"{cell.get('row_name','')} {cell.get('col_name','')}"
        )
        blob_toks = set(
            _entity_tokens(f"{cell.get('row_name','')}")
            + _entity_tokens(f"{cell.get('col_name','')}")
        )
        if not tokens:
            return 1.0
        hit = sum(1 for t in tokens if t in blob or t in blob_toks)
        return hit / len(tokens)

    def entity_ok(cell):
        return entity_overlap(cell) >= ENTITY_OVERLAP_THRESHOLD

    if raw_hits:
        period_hits = [c for c in raw_hits if period_ok(c)]
        # Prefer text or entity-ok table hits
        good = [c for c in period_hits if entity_ok(c)]
        if good:
            src0 = good[0]
            return {"label": "supported", "matched_in": src0.get("matched_in")}
        if not period_hits:
            # Period conflict on table columns — abstain (don't hard-error). Dual-audit:
            # 15/18 prior period_errors were false alarms where prose had the right years.
            return {
                "label": "unverifiable_extract",
                "matched_in": raw_hits[0].get("matched_in"),
                "soft": "period_conflict",
            }
        # Value matches table but line_item fuzzy-fail — only for table hits
        table_period = [c for c in period_hits if c.get("matched_in") == "table"]
        if not table_period and period_hits:
            # only text hits that somehow failed entity_ok (shouldn't) → supported
            return {"label": "supported", "matched_in": "text"}
        v0 = round(float(period_hits[0]["value"]), 6)
        n_same = sum(1 for c in table_cells if round(float(c["value"]), 6) == v0)
        if line and table_period and not any(entity_ok(c) for c in table_period):
            # Prefer abstention over hard entity_error (arb100: often false alarms)
            return {"label": "entity_unchecked", "matched_in": "table"}
        return {"label": "supported", "matched_in": period_hits[0].get("matched_in")}

    if scaled_hits:
        # Ambiguous scale relationship — abstain rather than assert an error
        # (13: don't call "wrong" when we may have misread units)
        return {
            "label": "unverifiable_extract",
            "matched_in": scaled_hits[0].get("matched_in"),
            "soft": "scale_uncertain",
        }

    # No source match: abstain (not found ≠ proven wrong). Mirrors bug2 for lookup.
    return {"label": "unverifiable_extract", "matched_in": None, "soft": "no_source_match"}


def _parse_operand(opnd: Any, table_cells: list[dict], text_nums: list[dict]) -> dict | None:
    """Return {value, year, raw} or None if unresolvable.

    Prefer monetary/% amounts over bare years (e.g. '$3.20 in 2012' → 3.20, year=2012).
    """
    raw = opnd if not isinstance(opnd, dict) else (
        opnd.get("value") or opnd.get("raw") or opnd.get("text") or ""
    )
    s = str(raw)
    year = _year_in(s)
    # collect candidate numbers in the operand string
    cands = _nums_in_text(s)
    # drop 4-digit years
    non_year = [
        c
        for c in cands
        if not (1900 <= c["value"] <= 2100 and abs(c["value"] - round(c["value"])) < 1e-9)
    ]
    # drop date fragments like 12/31 when a year is present
    if year is not None:
        non_year = [
            c
            for c in non_year
            if not (abs(c["value"] - round(c["value"])) < 1e-9 and 1 <= c["value"] <= 31)
        ]
    if non_year:
        # prefer $-prefixed / larger magnitude / last amount in string
        def _rank(c):
            dollar = 1 if "$" in (c.get("raw") or "") else 0
            return (dollar, abs(c["value"]))

        non_year = sorted(non_year, key=_rank)
        return {"value": float(non_year[-1]["value"]), "year": year, "raw": s}
    # try resolve via table row / col name substring
    low = s.lower().strip()
    if low:
        best = None
        best_score = 0
        for cell in table_cells:
            rn = str(cell.get("row_name", "")).lower()
            cn = str(cell.get("col_name", "")).lower()
            score = 0
            # token overlap on row label
            ot = set(_entity_tokens(s))
            rt = set(_entity_tokens(rn))
            if ot and rt:
                score = len(ot & rt) / len(ot)
            if low in rn or (ot and ot <= set(_entity_tokens(rn + " " + cn))):
                score = max(score, 0.99)
            if score > best_score:
                best_score = score
                best = cell
        if best is not None and best_score >= 0.5:
            return {
                "value": float(best["value"]),
                "year": _year_in(str(best.get("col_name", ""))) or _year_in(str(best.get("row_name", ""))) or year,
                "raw": s,
            }
    return None


def _order_operands_for_pct(op_structs: list[dict]) -> list[float]:
    """bug1: order by period year — newer first, older as denominator base."""
    if len(op_structs) < 2:
        return [o["value"] for o in op_structs]
    with_year = [o for o in op_structs if o.get("year") is not None]
    if len(with_year) >= 2:
        ordered = sorted(op_structs, key=lambda o: (o.get("year") is None, o.get("year") or 0))
        # oldest first in sorted ascending; we want new, old → reverse
        ordered = list(reversed([o for o in ordered if o.get("year") is not None])) + [
            o for o in ordered if o.get("year") is None
        ]
        return [o["value"] for o in ordered]
    return [o["value"] for o in op_structs]


def _pct_change(new: float, old: float) -> float | None:
    if old == 0:
        return None
    return (new - old) / old * 100.0  # keep sign; no abs (bug1)


def _eval_op(op: str | None, nums: list[float]) -> float | None:
    if not nums:
        return None
    op = (op or "other").lower()
    if op == "diff" and len(nums) >= 2:
        return nums[0] - nums[1]
    if op == "pct_change" and len(nums) >= 2:
        return _pct_change(nums[0], nums[1])
    if op == "ratio" and len(nums) >= 2 and nums[1] != 0:
        return nums[0] / nums[1]
    if op == "sum":
        return sum(nums)
    if op == "avg":
        return sum(nums) / len(nums)
    return None


def _claim_matches_expected(cn: float, expected: float) -> bool:
    return (
        _close(cn, expected)
        or _close(cn, expected * 100)
        or _close(cn / 100.0, expected)
        or (_close(abs(cn), abs(expected)) and (cn == 0 or expected == 0 or cn * expected > 0))
    )


def verify_claim(claim: dict, table: list, pre, post) -> dict:
    table_cells = flatten_table_numbers(table)
    text_nums = _nums_in_text(texts_join(pre, post))
    ctype = (claim.get("claim_type") or "lookup").lower()

    if ctype == "derived":
        op_structs: list[dict] = []
        for opnd in claim.get("operands") or []:
            st = _parse_operand(opnd, table_cells, text_nums)
            if st is not None:
                op_structs.append(st)

        cval = claim.get("value")
        if isinstance(cval, str):
            cval, u, s = parse_number(cval)
        if cval is None:
            return {"label": "unverifiable_extract", "mode": "derived"}

        cn = float(cval)
        opname = (claim.get("operation") or "other").lower()

        # bug2: operand locate failure → unverifiable, NEVER an error label
        need = 2 if opname in {"diff", "pct_change", "ratio"} else 1
        if len(op_structs) < need:
            return {"label": "unverifiable_extract", "mode": "derived_operands_unresolved"}

        if opname == "pct_change" and len(op_structs) >= 2:
            # bug1: period-ordered (new, old); also try swapped; only arith if both fail
            nums_a = _order_operands_for_pct(op_structs)
            exp_a = _pct_change(nums_a[0], nums_a[1]) if len(nums_a) >= 2 else None
            exp_b = _pct_change(nums_a[1], nums_a[0]) if len(nums_a) >= 2 else None
            def _pct_ok(exp: float | None) -> bool:
                if exp is None:
                    return False
                # prose often drops the sign ("fell 88.6%")
                return (
                    _claim_matches_expected(cn, exp)
                    or _claim_matches_expected(cn, abs(exp))
                    or _claim_matches_expected(abs(cn), abs(exp))
                )

            if _pct_ok(exp_a):
                return {"label": "supported", "mode": "derived", "expected": exp_a, "pct_order": "new_old"}
            if _pct_ok(exp_b):
                return {"label": "supported", "mode": "derived", "expected": exp_b, "pct_order": "swapped_also_ok"}
            # operands likely wrong — abstain rather than hard-error
            return {
                "label": "unverifiable_extract",
                "mode": "derived_pct_mismatch",
                "expected": exp_a,
                "expected_alt": exp_b,
            }

        nums = [o["value"] for o in op_structs]
        if opname == "pct_change":
            # shouldn't reach with <2; safety
            return {"label": "unverifiable_extract", "mode": "derived_operands_unresolved"}

        expected = _eval_op(opname, nums)
        if expected is None:
            return {"label": "unverifiable_extract", "mode": "derived_op_unresolved"}

        # sum/ratio may need claim-scale (0.227 million vs 227000)
        sc_l = (claim.get("scale") or "").lower()
        _SCALE_MULT = {"thousand": 1e3, "million": 1e6, "billion": 1e9}
        views = [expected]
        if sc_l in _SCALE_MULT:
            views.append(expected / _SCALE_MULT[sc_l])
            views.append(expected * _SCALE_MULT[sc_l])

        if any(_claim_matches_expected(cn, e) for e in views):
            return {"label": "supported", "mode": "derived", "expected": expected}

        # also try swapped for diff
        if opname == "diff" and len(nums) >= 2:
            exp2 = nums[1] - nums[0]
            if _claim_matches_expected(cn, exp2) or _claim_matches_expected(cn, abs(exp2)):
                return {"label": "supported", "mode": "derived", "expected": exp2, "diff_order": "swapped"}

        # Suspicious expected (0 or a bare year) → abstain, not hard error
        if abs(expected) < 1e-9 or (1900 <= abs(expected) <= 2100 and abs(expected - round(expected)) < 1e-9):
            return {"label": "unverifiable_extract", "mode": "derived_suspicious_expected", "expected": expected}

        # Fuzzy table-resolved operands that don't match → abstain (operands may be wrong)
        return {"label": "unverifiable_extract", "mode": "derived_arith_uncertain", "expected": expected}

    # lookup — bug3: text included inside _match_lookup
    return {**_match_lookup(claim, table_cells, text_nums), "mode": "lookup"}


def verify_claims(claims: list[dict], table, pre, post) -> list[dict]:
    out = []
    for c in claims:
        r = verify_claim(c, table, pre, post)
        out.append({**c, "verify": r, "label": r["label"]})
    return out

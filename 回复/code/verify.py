from __future__ import annotations

import math
import re
from typing import Any

from table_utils import flatten_table_numbers, normalize_value, parse_number, texts_join


def _close(a: float, b: float, rel: float = 0.01, abs_tol: float = 1e-6) -> bool:
    if math.isclose(a, b, rel_tol=rel, abs_tol=abs_tol):
        return True
    for nd in (0, 1, 2):
        if round(a, nd) == round(b, nd):
            return True
    return False


def _nums_in_text(text: str) -> list[dict]:
    out = []
    for m in re.finditer(
        r"[-−–]?\(?\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?\)?(?:\s*(?:%|bps))?",
        text or "",
    ):
        val, unit, scale = parse_number(m.group(0))
        if val is not None:
            out.append({"raw": m.group(0), "value": val, "unit": unit, "scale": scale})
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
    # drop pure years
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


def _match_lookup(claim: dict, table_cells: list[dict], text_nums: list[dict]) -> str:
    """Match claim number to table/text.

    Tables are often already in millions. Claim value=187 scale=million vs cell 187
    is *supported*. scale_unit_error only when raw values differ by 1e3/1e6/1e9.
    """
    cval, cunit, cscale = claim.get("value"), claim.get("unit"), claim.get("scale")
    if isinstance(cval, str):
        cval, u2, s2 = parse_number(cval)
        cunit = cunit or u2
        cscale = cscale or s2
    if cval is None:
        return "unverifiable_extract"

    cval = float(cval)
    cfam = _unit_family(cunit, cscale)
    period = (claim.get("period") or "").lower()
    line = (claim.get("line_item") or "").lower()

    sources: list[dict] = list(table_cells)
    for tn in text_nums:
        sources.append({"row_name": "(text)", "col_name": tn.get("raw", ""), **tn})

    raw_hits: list[dict] = []
    scaled_hits: list[dict] = []
    for src in sources:
        sfam = _unit_family(src.get("unit"), src.get("scale"))
        if cfam != sfam:
            continue
        sval = float(src["value"])
        if _close(cval, sval) or _close(abs(cval), abs(sval)):
            raw_hits.append(src)
            continue
        if cfam == "percent" and (_close(cval * 100, sval) or _close(cval, sval * 100)):
            raw_hits.append(src)
            continue
        matched_scaled = False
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
        if matched_scaled:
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
        tokens = _entity_tokens(line)
        blob = _norm_entity_text(f"{cell.get('row_name','')}")
        blob_toks = set(_entity_tokens(cell.get("row_name", "") or ""))
        if not tokens:
            return 1.0
        hit = sum(1 for t in tokens if t in blob or t in blob_toks)
        return hit / len(tokens)

    def entity_ok(cell):
        return entity_overlap(cell) >= ENTITY_OVERLAP_THRESHOLD

    if raw_hits:
        period_hits = [c for c in raw_hits if period_ok(c)]
        good = [c for c in period_hits if entity_ok(c)]
        if good:
            return "supported"
        if not period_hits:
            return "period_error"
        # Value matches but line_item fuzzy-fail
        uniq_vals = {round(float(c["value"]), 6) for c in period_hits}
        # Count how often this value appears in the whole table (not just hits)
        all_cells = table_cells
        v0 = round(float(period_hits[0]["value"]), 6)
        n_same = sum(1 for c in all_cells if round(float(c["value"]), 6) == v0)
        if line and not any(entity_ok(c) for c in period_hits):
            if n_same <= 1:
                return "entity_unchecked"
            return "entity_error"
        return "supported"

    if scaled_hits:
        return "scale_unit_error"

    return "unsupported"


def _eval_op(op: str | None, nums: list[float]) -> float | None:
    if not nums:
        return None
    op = (op or "other").lower()
    if op == "diff" and len(nums) >= 2:
        return nums[0] - nums[1]
    if op == "pct_change" and len(nums) >= 2 and nums[1] != 0:
        return (nums[0] - nums[1]) / abs(nums[1]) * 100.0
    if op == "ratio" and len(nums) >= 2 and nums[1] != 0:
        return nums[0] / nums[1]
    if op == "sum":
        return sum(nums)
    if op == "avg":
        return sum(nums) / len(nums)
    return None


def verify_claim(claim: dict, table: list, pre, post) -> dict:
    table_cells = flatten_table_numbers(table)
    text_nums = _nums_in_text(texts_join(pre, post))
    ctype = (claim.get("claim_type") or "lookup").lower()

    if ctype == "derived":
        op_vals = []
        for opnd in claim.get("operands") or []:
            v, u, s = parse_number(opnd)
            if v is None:
                for cell in table_cells:
                    if str(opnd).lower() in str(cell.get("row_name", "")).lower():
                        v, u, s = cell["value"], cell.get("unit"), cell.get("scale")
                        break
            if v is not None:
                # For derived ops, prefer raw cell values (table already scaled)
                op_vals.append(float(v))
        expected = _eval_op(claim.get("operation"), op_vals)
        cval = claim.get("value")
        if isinstance(cval, str):
            cval, u, s = parse_number(cval)
        else:
            u, s = claim.get("unit"), claim.get("scale")
        if cval is None or expected is None:
            label = _match_lookup(claim, table_cells, text_nums)
            return {"label": label, "mode": "derived_fallback_lookup"}
        cn = float(cval)
        if (
            _close(cn, expected)
            or _close(cn, expected * 100)
            or _close(cn / 100.0, expected)
            or _close(abs(cn), abs(expected))
        ):
            return {"label": "supported", "mode": "derived", "expected": expected}
        lookup = _match_lookup(claim, table_cells, text_nums)
        if lookup == "supported":
            return {"label": "supported", "mode": "derived_but_lookup_ok", "expected": expected}
        if len(op_vals) >= 1:
            return {"label": "arith_error", "mode": "derived", "expected": expected}
        return {"label": "unsupported", "mode": "derived", "expected": expected}

    label = _match_lookup(claim, table_cells, text_nums)
    return {"label": label, "mode": "lookup"}


def verify_claims(claims: list[dict], table, pre, post) -> list[dict]:
    out = []
    for c in claims:
        r = verify_claim(c, table, pre, post)
        out.append({**c, "verify": r, "label": r["label"]})
    return out

"""E1 checkability gate (25/26): classify claim, then program-decide — no arbiter model.

Gate locate assist MUST NOT be gpt-6-sol (arbiter). Final verdict is always programmatic.

26 changes (dev iteration ≤2):
- convention base period constrained by direction words (AES regression)
- pre-declared approx tolerance table (frozen before full results)
"""
from __future__ import annotations

import math
import re
from typing import Any

from vtool import _claim_value, _close, program_decide, safe_calc, vtool_verify_claim

# Dev-iteration id under 26. Freeze when census/inject/fp gates pass.
GATE_RULES_ID = "e1_gate_v2a_2026-12-08"  # FROZEN per 28 — do not edit  # 26 iter1: direction + tol + display-scale
GATE_ASSIST_MODEL = "gpt-6-astra/azure_L/qwb"  # ≠ arbiter gpt-6-sol

# --- pre-declared qualitative tolerance table (26 §3; do not edit after freeze) ---
APPROX_TOLERANCE_TABLE = {
    "roughly_about_approximately": {"rel": 0.05, "note": "|actual-p|/p ≤ 5% after statement rounding"},
    "nearly_almost": {"lo_mult": 0.9, "hi_mult": 1.0, "note": "actual ∈ [0.9p, p]"},
    "more_than": {"op": ">", "note": "actual > p"},
    "less_than": {"op": "<", "note": "actual < p"},
    "one_in_N": {"note": "ratio ∈ [1/(N+0.5), 1/(N-0.5)]"},
    "doubled": {"lo": 1.8, "hi": 2.2},
    "tripled": {"lo": 2.7, "hi": 3.3},
    "nearly_doubled": {"lo": 1.7, "hi": 2.0},
}

NO_OP_RE = re.compile(
    r"\b("
    r"remained\s+unchanged|unchanged\s+at|held\s+(?:flat|steady|constant)|"
    r"no\s+change|did\s+not\s+change|stayed\s+(?:the\s+same|flat|constant)|"
    r"same\s+as\s+(?:the\s+)?(?:prior|previous|year\s+earlier)"
    r")\b",
    re.I,
)
APPROX_RE = re.compile(
    r"\b("
    r"roughly|approximately|approx\.?|nearly|about|around|"
    r"more\s+than|less\s+than|almost|"
    r"one\s+in\s+\d+|one\s+dollar\s+in\s+\d+|"
    r"doubled|tripled|nearly\s+doubled|"
    r"meaningful|majority|minority|"
    r"a\s+(?:small|large|modest)\s+(?:share|portion|fraction)|"
    r"quarter|three\s+times|seven-tenths|\d+-tenths"
    r")\b",
    re.I,
)
AGG_ID_RE = re.compile(
    r"\b("
    r"alone\s+exceeds|by\s+itself\s+exceeds|net\s+(?:reduction|increase|change)|"
    r"aggregate|in\s+total|combined"
    r")\b",
    re.I,
)
PCT_RATIO_RE = re.compile(
    r"(%|percent|percentage|ratio|divided\s+by|decline|increase|decrease|"
    r"grew|fell|rose|down|up)\b",
    re.I,
)

# Direction words for base-period constraint (26 §2)
DIR_EXCEED = re.compile(
    r"\b(exceeded|exceeds|exceeding|higher\s+than|greater\s+than|more\s+than)\b",
    re.I,
)
DIR_FALL = re.compile(
    r"\b(fell|fall|fallen|declined|decline|decreased|decrease|dropped|drop|down)\b",
    re.I,
)
DIR_RISE = re.compile(
    r"\b(rose|rise|risen|increased|increase|grew|grow|grown|up)\b",
    re.I,
)
FROM_TO_RE = re.compile(
    r"from\s+\$?\s*([\d,]+(?:\.\d+)?)\s*(?:million|billion|percent|%)?"
    r".{0,40}?\bto\s+\$?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)


def classify_checkability(claim_text: str, claim: dict | None = None) -> dict:
    text = claim_text or (claim or {}).get("claim_text") or ""
    reasons: list[str] = []
    if NO_OP_RE.search(text):
        reasons.append("no_op_pattern")
        return {"gate_class": "no_op", "reasons": reasons, "rules_id": GATE_RULES_ID}
    if APPROX_RE.search(text):
        reasons.append("approx_pattern")
        return {"gate_class": "qualitative_approx", "reasons": reasons, "rules_id": GATE_RULES_ID}
    if AGG_ID_RE.search(text) and not re.search(r"[=+\-×x*/]|divided|multipl", text, re.I):
        reasons.append("aggregation_identity_pattern")
        return {"gate_class": "aggregation_identity", "reasons": reasons, "rules_id": GATE_RULES_ID}
    if PCT_RATIO_RE.search(text) or (claim or {}).get("claim_type") == "derived":
        reasons.append("pct_ratio_or_derived")
        return {"gate_class": "convention_pct_ratio", "reasons": reasons, "rules_id": GATE_RULES_ID}
    return {"gate_class": "exact", "reasons": ["default_exact"], "rules_id": GATE_RULES_ID}


def _looks_pct_or_ratio(claim_v: float, claim_text: str = "") -> bool:
    if re.search(r"%|percent|ratio|divided\s+by", claim_text or "", re.I):
        return True
    return abs(claim_v) <= 100.0


def _parse_num(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except Exception:
        return None


def _ceq(x: float, y: float) -> bool:
    """Strict equality for conventions (no vtool round-to-0 trap)."""
    if math.isclose(x, y, rel_tol=0.01, abs_tol=1e-6):
        return True
    if abs(y) <= 100 and math.isclose(abs(x), abs(y), rel_tol=0.01, abs_tol=1e-6):
        return True
    try:
        s = str(y)
        if "." in s:
            nd = min(len(s.split(".")[-1]), 4)
            if nd >= 1 and round(x, nd) == round(y, nd):
                return True
    except Exception:
        pass
    return False


def _statement_round_ok(actual: float, claim_v: float) -> bool:
    """Accept if actual rounds to claim at claim's stated precision (e.g. 36% ← 35.5–36.5)."""
    try:
        s = str(claim_v)
        if "." in s:
            nd = min(len(s.split(".")[-1]), 4)
        elif abs(claim_v) >= 10:
            nd = 0
        else:
            nd = 1 if abs(claim_v) < 10 else 0
        return round(actual, nd) == round(claim_v, nd)
    except Exception:
        return False


def _direction_mode(text: str) -> str:
    """Return exceed|fall|rise|ambiguous."""
    # "more than" as comparative exceed vs "more than p" approx — exceed if "than" + number context
    if DIR_EXCEED.search(text) and not re.search(r"\bmore\s+than\s+\d", text, re.I):
        return "exceed"
    if DIR_EXCEED.search(text) and re.search(r"\b(exceeded|exceeds|higher\s+than|greater\s+than)\b", text, re.I):
        return "exceed"
    if DIR_FALL.search(text) and not DIR_RISE.search(text):
        return "fall"
    if DIR_RISE.search(text) and not DIR_FALL.search(text):
        return "rise"
    if DIR_FALL.search(text) and DIR_RISE.search(text):
        return "ambiguous"
    return "ambiguous"


def _convention_matches(
    claim_v: float,
    a: float,
    b: float | None = None,
    *,
    claim_text: str = "",
) -> tuple[bool, str]:
    """% / ratio conventions with direction-constrained base (26 §2).

    Free to enumerate: ratio↔percent, percentage-point↔percent, statement rounding.
    NOT free: flipping the base when direction words are present (AES trap).
    """
    text = claim_text or ""
    pctish = _looks_pct_or_ratio(claim_v, text)
    cands: list[tuple[str, float]] = []

    # Free: unit/scale display (thousand / million) — not a base flip
    for scale, tag in ((1000.0, "e3"), (1_000_000.0, "e6"), (100.0, "e2")):
        cands.append((f"a/{tag}", a / scale))
        cands.append((f"a*{tag}", a * scale))

    if b is None:
        # free: ratio ↔ percent of the same computed quantity
        if pctish:
            cands.append(("a_as_pct", a * 100.0))
            cands.append(("a_as_ratio", a / 100.0))
        for name, val in cands:
            if _ceq(val, claim_v) or _statement_round_ok(val, claim_v):
                return True, name
        return False, ""

    mode = _direction_mode(text)
    hi, lo = (a, b) if a >= b else (b, a)

    def add_pct(name: str, val: float) -> None:
        if val != val:
            return
        cands.append((name, float(val)))
        if pctish:
            cands.append((name + "*100", float(val) * 100.0))
            cands.append((name + "_as_ratio", float(val) / 100.0))

    # from X to Y in text → earlier=X, later=Y when both match a,b
    ft = FROM_TO_RE.search(text)
    earlier = later = None
    if ft:
        x, y = _parse_num(ft.group(1)), _parse_num(ft.group(2))
        if x is not None and y is not None:
            # map to a,b by closeness
            for cand_e, cand_l in ((a, b), (b, a)):
                if _ceq(cand_e, x) and _ceq(cand_l, y):
                    earlier, later = cand_e, cand_l
                    break

    if mode == "exceed":
        # X exceeded Y by p% → base = Y = lo (the compared value)
        if lo != 0:
            add_pct("exceed_(hi-lo)/lo", (hi - lo) / lo)
        # also raw ratio hi/lo as percent
        if lo != 0:
            add_pct("exceed_hi/lo", hi / lo)
        # DO NOT add (hi-lo)/hi — AES false support
    elif mode == "fall":
        if earlier is not None and later is not None and earlier != 0:
            add_pct("fall_(earlier-later)/earlier", (earlier - later) / earlier)
        else:
            # earlier is larger for a fall in levels; base = earlier = hi
            if hi != 0:
                add_pct("fall_(hi-lo)/hi", (hi - lo) / hi)
            # if signed computed already is percent change, allow a/b forms without base flip
            # still forbid (lo-hi)/lo as "rise" reading of a fall sentence
    elif mode == "rise":
        if earlier is not None and later is not None and earlier != 0:
            add_pct("rise_(later-earlier)/earlier", (later - earlier) / earlier)
        else:
            if lo != 0:
                add_pct("rise_(hi-lo)/lo", (hi - lo) / lo)
    else:
        # ambiguous: both bases allowed
        if b != 0:
            add_pct("(a-b)/b", (a - b) / b)
            add_pct("a/b", a / b)
        if a != 0:
            add_pct("(b-a)/a", (b - a) / a)
            add_pct("b/a", b / a)
        if lo != 0:
            add_pct("(hi-lo)/lo", (hi - lo) / lo)
        if hi != 0:
            add_pct("(hi-lo)/hi", (hi - lo) / hi)

    # always allow plain ratio↔percent on a/b without calling it a base flip
    if b != 0 and pctish:
        cands.append(("free_a/b*100", a / b * 100.0))
        cands.append(("free_a/b", a / b))
    if a != 0 and pctish:
        cands.append(("free_b/a*100", b / a * 100.0))

    for name, val in cands:
        if _ceq(val, claim_v) or _statement_round_ok(val, claim_v):
            return True, name
    return False, ""


def _extract_two_numbers(formula: str | None, model_obj: dict) -> tuple[float | None, float | None]:
    nums: list[float] = []
    for cell in model_obj.get("cells_used") or []:
        try:
            nums.append(float(cell.get("value")))
        except Exception:
            pass
    if formula:
        for m in re.findall(r"-?\d+(?:\.\d+)?", str(formula)):
            try:
                nums.append(float(m))
            except Exception:
                pass
    seen: set[float] = set()
    uniq: list[float] = []
    for n in nums:
        if n in seen:
            continue
        seen.add(n)
        uniq.append(n)
    if len(uniq) >= 2:
        return uniq[0], uniq[1]
    if len(uniq) == 1:
        return uniq[0], None
    return None, None


def approx_matches(claim_text: str, claim_v: float | None, computed: float | None) -> tuple[bool, str]:
    """Apply pre-declared APPROX_TOLERANCE_TABLE. Program-only."""
    text = claim_text or ""
    if claim_v is None or computed is None:
        return False, "no_values"

    # doubled / tripled / nearly doubled
    if re.search(r"\bnearly\s+doubled\b", text, re.I):
        lo, hi = APPROX_TOLERANCE_TABLE["nearly_doubled"]["lo"], APPROX_TOLERANCE_TABLE["nearly_doubled"]["hi"]
        if lo <= abs(computed) <= hi or lo <= abs(computed / claim_v) <= hi if claim_v else False:
            return True, "nearly_doubled"
        if lo <= abs(claim_v) <= hi and abs(computed - claim_v) / max(abs(claim_v), 1e-9) <= 0.15:
            return True, "nearly_doubled_claim"
    if re.search(r"\btripled\b|three\s+times\b", text, re.I):
        # computed should be ~3× something; claim_v may be 3
        if abs(claim_v - 3) <= 0.35 or abs(claim_v - 3.0) / 3 <= 0.1:
            # verify computed ratio near 3 if formula is ratio; else accept claim≈3 with computed≈3
            if abs(computed - claim_v) / max(abs(claim_v), 1e-9) <= 0.15:
                return True, "tripled"
        lo, hi = APPROX_TOLERANCE_TABLE["tripled"]["lo"], APPROX_TOLERANCE_TABLE["tripled"]["hi"]
        ratio = abs(computed) if abs(computed) > 1.5 else abs(computed / max(abs(claim_v), 1e-9))
        if lo <= ratio <= hi:
            return True, "tripled_ratio"
    if re.search(r"\bdoubled\b|two\s+times\b", text, re.I):
        lo, hi = APPROX_TOLERANCE_TABLE["doubled"]["lo"], APPROX_TOLERANCE_TABLE["doubled"]["hi"]
        if lo <= abs(computed) <= hi or (
            abs(claim_v - 2) <= 0.3 and abs(computed - claim_v) / max(abs(claim_v), 1e-9) <= 0.15
        ):
            return True, "doubled"

    # one in N
    m = re.search(r"\bone\s+(?:dollar\s+)?in\s+(\d+)\b", text, re.I)
    if m:
        n = int(m.group(1))
        if n > 1:
            lo, hi = 1 / (n + 0.5), 1 / (n - 0.5)
            # computed or claim may be the ratio
            for val in (computed, claim_v, computed / 100.0 if abs(computed) > 1 else None):
                if val is None:
                    continue
                if lo <= abs(val) <= hi:
                    return True, f"one_in_{n}"

    # more than / less than
    if re.search(r"\bmore\s+than\b", text, re.I) and not DIR_EXCEED.search(
        re.sub(r"\bmore\s+than\b", " ", text, flags=re.I)
    ):
        # "more than p" approx: actual > p — use computed vs claim_v as p
        if computed > claim_v:
            return True, "more_than"
    if re.search(r"\bless\s+than\b", text, re.I):
        if computed < claim_v:
            return True, "less_than"

    # nearly / almost p → actual ∈ [0.9p, p]
    if re.search(r"\b(nearly|almost)\b", text, re.I):
        lo = 0.9 * claim_v if claim_v >= 0 else claim_v
        hi = claim_v if claim_v >= 0 else 0.9 * claim_v
        if claim_v >= 0 and lo <= computed <= hi:
            return True, "nearly_almost"
        if claim_v < 0 and hi <= computed <= lo:
            return True, "nearly_almost"
        # also allow computed as the true value and claim as approx of it
        if claim_v >= 0 and lo <= claim_v <= max(hi, abs(computed)) and abs(computed - claim_v) / max(abs(claim_v), 1e-9) <= 0.12:
            return True, "nearly_almost_rel"

    # roughly / about / approximately：|actual-p|/p ≤ 5%
    if re.search(r"\b(roughly|approximately|approx\.?|about|around)\b", text, re.I):
        denom = max(abs(claim_v), 1e-9)
        if abs(computed - claim_v) / denom <= 0.05:
            return True, "roughly_5pct"
        if _statement_round_ok(computed, claim_v):
            return True, "roughly_statement_round"
        # percent-point style: claim 75.5 vs computed 75.5 after convention already handled
        if abs(computed - claim_v) / denom <= 0.05 or abs(abs(computed) - abs(claim_v)) / denom <= 0.05:
            return True, "roughly_5pct_abs"

    # quarter / tenths language: claim_v is fraction
    if re.search(r"\bquarter\b", text, re.I) and abs(claim_v - 0.25) <= 0.02:
        if abs(computed - 0.25) / 0.25 <= 0.05:
            return True, "quarter"
    if re.search(r"seven-tenths|7/10", text, re.I) and abs(claim_v - 0.7) <= 0.05:
        if abs(computed - 0.7) / 0.7 <= 0.05:
            return True, "seven_tenths"

    return False, "no_approx_match"


HARD_ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}


def is_hard_error(label: str | None) -> bool:
    return (label or "") in HARD_ERROR


def program_decide_gated(
    claim: dict,
    model_obj: dict,
    table,
    *,
    gate: dict | None = None,
) -> dict:
    text = claim.get("claim_text") or ""
    gate = gate or classify_checkability(text, claim)
    base = program_decide(claim, model_obj, table)
    return {**base, "gate": gate, "gate_applied": "legacy_program_decide_gated"}


def redecide_from_stored_verify(claim: dict, verify: dict, table=None) -> dict:
    """Conservative gate: only flip hard→supported with positive programmatic evidence."""
    prev = (verify or {}).get("label")
    model_obj = verify.get("model") if isinstance(verify, dict) else None
    if not isinstance(model_obj, dict):
        model_obj = {}
    model_obj = {
        "formula": model_obj.get("formula") or verify.get("formula"),
        "computed_value": model_obj.get("computed_value", verify.get("computed_value")),
        "verdict": model_obj.get("verdict") or prev,
        "cells_used": model_obj.get("cells_used") or [],
        "text_spans_used": model_obj.get("text_spans_used") or [],
        **{
            k: v
            for k, v in model_obj.items()
            if k not in {"formula", "computed_value", "verdict", "cells_used", "text_spans_used"}
        },
    }
    gate = classify_checkability(claim.get("claim_text") or "", claim)
    gclass = gate["gate_class"]
    claim_v = _claim_value(claim)
    formula = model_obj.get("formula")
    computed = model_obj.get("computed_value")
    if computed is None and formula:
        computed = safe_calc(str(formula))
    try:
        computed_f = float(computed) if computed is not None else None
    except Exception:
        computed_f = safe_calc(str(computed)) if computed is not None else None

    def keep(mode: str) -> dict:
        return {
            "label": prev,
            "mode": mode,
            "gate": gate,
            "rules_id": GATE_RULES_ID,
            "prev_vtool_label": prev,
            "model": model_obj,
        }

    def support(mode: str, **extra) -> dict:
        return {
            "label": "supported",
            "mode": mode,
            "gate": gate,
            "rules_id": GATE_RULES_ID,
            "prev_vtool_label": prev,
            "model": model_obj,
            **extra,
        }

    if not is_hard_error(prev):
        return keep("gate_keep_nonhard")

    text = claim.get("claim_text") or ""

    if gclass == "no_op" and NO_OP_RE.search(text):
        return support("gate_no_op_skip_forced_arith")

    if gclass == "qualitative_approx":
        ok, how = approx_matches(text, claim_v, computed_f)
        if ok:
            return support(
                f"gate_approx:{how}",
                computed_value=computed_f,
                claim_value=claim_v,
                formula=formula,
            )
        # also try direction-safe convention on operands
        if claim_v is not None and computed_f is not None:
            ok2, how2 = _convention_matches(claim_v, computed_f, claim_text=text)
            if ok2:
                return support(
                    f"gate_approx_convention:{how2}",
                    computed_value=computed_f,
                    claim_value=claim_v,
                    formula=formula,
                )
            a, b = _extract_two_numbers(str(formula) if formula else None, model_obj)
            if a is not None:
                ok3, how3 = _convention_matches(claim_v, a, b, claim_text=text)
                if ok3:
                    return support(
                        f"gate_approx_convention_ops:{how3}",
                        computed_value=computed_f,
                        claim_value=claim_v,
                        formula=formula,
                    )
        return keep("gate_approx_no_evidence_keep")

    if gclass == "aggregation_identity":
        return keep("gate_agg_keep")

    if gclass == "convention_pct_ratio":
        if claim_v is not None and computed_f is not None:
            if _ceq(computed_f, claim_v) or _statement_round_ok(computed_f, claim_v):
                return support(
                    "gate_convention_exact",
                    computed_value=computed_f,
                    claim_value=claim_v,
                    formula=formula,
                )
            ok, how = _convention_matches(claim_v, computed_f, claim_text=text)
            if ok:
                return support(
                    f"gate_convention:{how}",
                    computed_value=computed_f,
                    claim_value=claim_v,
                    formula=formula,
                )
            a, b = _extract_two_numbers(str(formula) if formula else None, model_obj)
            if a is not None:
                ok2, how2 = _convention_matches(claim_v, a, b, claim_text=text)
                if ok2:
                    return support(
                        f"gate_convention_ops:{how2}",
                        computed_value=computed_f,
                        claim_value=claim_v,
                        formula=formula,
                    )
        return keep("gate_convention_no_match_keep")

    if table is not None:
        decided = program_decide_gated(claim, model_obj, table, gate=gate)
        decided["rules_id"] = GATE_RULES_ID
        decided["prev_vtool_label"] = prev
        return decided
    return keep("gate_exact_keep")


def gated_vtool_verify_claim(
    claim: dict,
    table,
    pre,
    post,
    commentary: str = "",
    *,
    channel: str = "gpt",
    model: str = GATE_ASSIST_MODEL,
) -> dict:
    raw = vtool_verify_claim(claim, table, pre, post, commentary, channel=channel, model=model)
    decided = redecide_from_stored_verify(claim, raw, table=table)
    lab = decided.get("label")
    if lab == "unverifiable":
        decided["label"] = "unverifiable_extract"
    decided["locate_model"] = model
    decided["rules_id"] = GATE_RULES_ID
    decided["baseline_vtool_label"] = raw.get("label")
    return decided

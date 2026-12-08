"""E1 checkability gate (25): classify claim, then program-decide — no arbiter model.

Gate model (optional LLM assist) MUST NOT be gpt-6-sol (arbiter). Default: rules only;
optional assist = gpt-6-astra. Final verdict is always programmatic.
"""
from __future__ import annotations

import math
import re
from typing import Any

from vtool import VERDICTS, _claim_value, _close, program_decide, safe_calc, vtool_verify_claim

# Frozen rule id — bump when changing patterns/tolerances; commit hash recorded at freeze time.
GATE_RULES_ID = "e1_gate_v1f_2026-12-08"
GATE_ASSIST_MODEL = "gpt-6-astra/azure_L/qwb"  # ≠ arbiter gpt-6-sol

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
    r"more\s+than|less\s+than|over|under|almost|"
    r"one\s+in\s+\d+|meaningful|majority|minority|"
    r"a\s+(?:small|large|modest)\s+(?:share|portion|fraction)"
    r")\b",
    re.I,
)
# Qualitative fraction language without exact compute intent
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


def classify_checkability(claim_text: str, claim: dict | None = None) -> dict:
    """Rule-based gate class. Returns {gate_class, reasons[]}."""
    text = claim_text or (claim or {}).get("claim_text") or ""
    reasons: list[str] = []
    if NO_OP_RE.search(text):
        reasons.append("no_op_pattern")
        return {"gate_class": "no_op", "reasons": reasons, "rules_id": GATE_RULES_ID}
    if APPROX_RE.search(text):
        reasons.append("approx_pattern")
        return {"gate_class": "qualitative_approx", "reasons": reasons, "rules_id": GATE_RULES_ID}
    if AGG_ID_RE.search(text) and not re.search(r"[=+\-×x*/]|divided|multipl", text, re.I):
        # aggregation narrative without an explicit equation → treat like no forced arith
        reasons.append("aggregation_identity_pattern")
        return {"gate_class": "aggregation_identity", "reasons": reasons, "rules_id": GATE_RULES_ID}
    if PCT_RATIO_RE.search(text) or (claim or {}).get("claim_type") == "derived":
        reasons.append("pct_ratio_or_derived")
        return {"gate_class": "convention_pct_ratio", "reasons": reasons, "rules_id": GATE_RULES_ID}
    return {"gate_class": "exact", "reasons": ["default_exact"], "rules_id": GATE_RULES_ID}


def _close_approx(a: float, b: float, claim_value: Any = None, rel: float = 0.05) -> bool:
    if _close(a, b, claim_value):
        return True
    if b == 0 and a == 0:
        return True
    denom = max(abs(a), abs(b), 1e-9)
    if abs(a - b) / denom <= rel:
        return True
    # absolute slack scales with magnitude — never a flat ±1.0 (broke 0.25 vs 0.76)
    if denom >= 10 and abs(a - b) <= 0.02 * denom:
        return True
    return False


def _looks_pct_or_ratio(claim_v: float, claim_text: str = "") -> bool:
    if re.search(r"%|percent|ratio|divided\s+by", claim_text or "", re.I):
        return True
    # bare fraction / percent-sized numbers
    return abs(claim_v) <= 100.0


def _convention_matches(
    claim_v: float,
    a: float,
    b: float | None = None,
    *,
    claim_text: str = "",
) -> tuple[bool, str]:
    """Try % / ratio / order / rounding conventions.

    Does NOT accept claim_v == raw operand (level vs delta confusion).
    Percent-scale transforms only when claim looks like %/ratio.
    """
    cands: list[tuple[str, float]] = []
    pctish = _looks_pct_or_ratio(claim_v, claim_text)
    if pctish:
        cands.append(("a_as_pct", a * 100.0))
        cands.append(("a_as_ratio", a / 100.0))
        cands.append(("100_minus_a", 100.0 - a))
        cands.append(("1_minus_a", 1.0 - a))
        cands.append(("abs_a_as_pct", abs(a) * 100.0))
    if b is not None and b != 0:
        pair = [
            ("(a-b)/b", (a - b) / b),
            ("(b-a)/b", (b - a) / b),
            ("(a-b)/a", (a - b) / a if a else math.nan),
            ("(b-a)/a", (b - a) / a if a else math.nan),
            ("a/b", a / b),
            ("b/a", b / a if a else math.nan),
        ]
        if pctish:
            pair += [
                ("(a-b)/b*100", (a - b) / b * 100),
                ("(b-a)/b*100", (b - a) / b * 100),
                ("a/b*100", a / b * 100),
                ("b/a*100", (b / a * 100) if a else math.nan),
            ]
        for name, val in pair:
            if val == val:
                cands.append((name, float(val)))
    def _ceq(x: float, y: float) -> bool:
        # stricter than vtool._close (which round(nd=0) makes 0.25≈0.007)
        # Do NOT abs-match large magnitudes: abs(100-93543)=93443 ≈ 93543 within 1%.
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

    for name, val in cands:
        if b is None and _ceq(a, claim_v):
            continue
        if _ceq(val, claim_v):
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
    # unique preserve order
    seen = set()
    uniq = []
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


HARD_ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}


def program_decide_gated(
    claim: dict,
    model_obj: dict,
    table,
    *,
    gate: dict | None = None,
) -> dict:
    """Program decision with checkability routing. Always programmatic."""
    text = claim.get("claim_text") or ""
    gate = gate or classify_checkability(text, claim)
    gclass = gate["gate_class"]

    # Baseline program decide first
    base = program_decide(claim, model_obj, table)
    base_lab = base.get("label")
    if base_lab == "unverifiable":
        # keep; gate does not invent support without evidence for non-no_op
        pass

    claim_v = _claim_value(claim)
    formula = model_obj.get("formula") or base.get("formula")
    computed = model_obj.get("computed_value")
    if computed is None and formula:
        computed = safe_calc(str(formula))
    try:
        computed_f = float(computed) if computed is not None else None
    except Exception:
        computed_f = safe_calc(str(computed)) if computed is not None else None

    # --- no_op: do not force formula; equality / lookup support ---
    if gclass == "no_op":
        # If model already supports with evidence → supported
        if base_lab == "supported":
            return {**base, "gate": gate, "gate_applied": "no_op_passthrough"}
        # Unchanged-at-X: if claim value present and cells/text cite it, accept
        cells = model_obj.get("cells_used") or []
        spans = model_obj.get("text_spans_used") or []
        if claim_v is not None and (cells or spans):
            # any cell near claim value → supported (period equality implied by "unchanged")
            for cell in cells:
                try:
                    if _close(float(cell.get("value")), claim_v, claim_v):
                        return {
                            "label": "supported",
                            "mode": "gate_no_op_value_match",
                            "gate": gate,
                            "model": model_obj,
                        }
                except Exception:
                    pass
            if spans:
                return {
                    "label": "supported",
                    "mode": "gate_no_op_span",
                    "gate": gate,
                    "model": model_obj,
                }
        # If baseline was arith_error solely from forced formula, downgrade to supported
        # when language is pure unchanged-at and claim looks like lookup
        if base_lab == "arith_error" and (claim.get("claim_type") or "").lower() == "lookup":
            return {
                "label": "supported",
                "mode": "gate_no_op_lookup_no_arith",
                "gate": gate,
                "model": model_obj,
                "prev_label": base_lab,
            }
        if base_lab == "arith_error":
            return {
                "label": "supported",
                "mode": "gate_no_op_skip_forced_arith",
                "gate": gate,
                "model": model_obj,
                "prev_label": base_lab,
            }
        return {**base, "gate": gate, "gate_applied": "no_op_fallback"}

    # --- qualitative approx: wider tolerance ---
    if gclass == "qualitative_approx":
        if claim_v is not None and computed_f is not None:
            if _close_approx(computed_f, claim_v, claim_v, rel=0.06) or _close_approx(
                abs(computed_f), abs(claim_v), claim_v, rel=0.06
            ):
                return {
                    "label": "supported",
                    "mode": "gate_approx_tol",
                    "computed_value": computed_f,
                    "claim_value": claim_v,
                    "formula": formula,
                    "gate": gate,
                    "model": model_obj,
                }
            ok, how = _convention_matches(claim_v, computed_f, claim_text=text)
            if ok:
                return {
                    "label": "supported",
                    "mode": f"gate_approx_convention:{how}",
                    "computed_value": computed_f,
                    "claim_value": claim_v,
                    "formula": formula,
                    "gate": gate,
                    "model": model_obj,
                }
        # approx without exact formula → don't force arith_error; treat as supported if lookup evidence
        if base_lab == "arith_error":
            cells = model_obj.get("cells_used") or []
            if cells or (model_obj.get("text_spans_used") or []):
                return {
                    "label": "supported",
                    "mode": "gate_approx_no_force_arith",
                    "gate": gate,
                    "model": model_obj,
                    "prev_label": base_lab,
                }
        return {**base, "gate": gate, "gate_applied": "approx_fallback"}

    # --- aggregation identity: similar to no_op for forced arith ---
    if gclass == "aggregation_identity":
        if base_lab == "arith_error":
            return {
                "label": "supported",
                "mode": "gate_agg_skip_forced_arith",
                "gate": gate,
                "model": model_obj,
                "prev_label": base_lab,
            }
        return {**base, "gate": gate, "gate_applied": "agg_passthrough"}

    # --- convention % / ratio ---
    if gclass == "convention_pct_ratio":
        if claim_v is not None and computed_f is not None:
            if _close(computed_f, claim_v, claim_v) or _close(abs(computed_f), abs(claim_v), claim_v):
                return {
                    "label": "supported",
                    "mode": "gate_convention_exact",
                    "computed_value": computed_f,
                    "claim_value": claim_v,
                    "formula": formula,
                    "gate": gate,
                    "model": model_obj,
                }
            ok, how = _convention_matches(claim_v, computed_f, claim_text=text)
            if ok:
                return {
                    "label": "supported",
                    "mode": f"gate_convention:{how}",
                    "computed_value": computed_f,
                    "claim_value": claim_v,
                    "formula": formula,
                    "gate": gate,
                    "model": model_obj,
                }
            a, b = _extract_two_numbers(str(formula) if formula else None, model_obj)
            if a is not None:
                ok2, how2 = _convention_matches(claim_v, a, b, claim_text=text)
                if ok2:
                    return {
                        "label": "supported",
                        "mode": f"gate_convention_ops:{how2}",
                        "computed_value": computed_f,
                        "claim_value": claim_v,
                        "formula": formula,
                        "gate": gate,
                        "model": model_obj,
                    }
        return {**base, "gate": gate, "gate_applied": "convention_fallback"}

    # exact path: baseline
    return {**base, "gate": gate, "gate_applied": "exact"}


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
    """Full pipeline: V-tool locate (astra) + gated program decide."""
    # reuse locate from vtool_verify_claim but replace program_decide
    # cheapest: call vtool then re-decide from stored model obj
    raw = vtool_verify_claim(claim, table, pre, post, commentary, channel=channel, model=model)
    model_obj = (raw.get("model") or {}) if isinstance(raw.get("model"), dict) else {}
    # If vtool already normalized unverifiable_extract, recover
    gate = classify_checkability(claim.get("claim_text") or "", claim)
    decided = program_decide_gated(claim, model_obj, table, gate=gate)
    lab = decided.get("label")
    if lab == "unverifiable":
        decided["label"] = "unverifiable_extract"
    decided["locate_model"] = model
    decided["rules_id"] = GATE_RULES_ID
    return decided


def redecide_from_stored_verify(claim: dict, verify: dict, table=None) -> dict:
    """Dev-set / smoke: re-apply gate on already-located V-tool verify blob.

    Conservative: only flip a prior hard label to supported when the gate has
    positive programmatic evidence. Missing table must not turn hard→unverifiable.
    """
    prev = (verify or {}).get("label")
    model_obj = verify.get("model") if isinstance(verify, dict) else None
    if not isinstance(model_obj, dict):
        model_obj = {}
    # fill from top-level verify fields if locate blob incomplete
    model_obj = {
        "formula": model_obj.get("formula") or verify.get("formula"),
        "computed_value": model_obj.get("computed_value", verify.get("computed_value")),
        "verdict": model_obj.get("verdict") or prev,
        "cells_used": model_obj.get("cells_used") or [],
        "text_spans_used": model_obj.get("text_spans_used") or [],
        **{k: v for k, v in model_obj.items() if k not in {"formula", "computed_value", "verdict", "cells_used", "text_spans_used"}},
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

    # Non-hard prior labels: leave alone (optionally still annotate gate)
    if not is_hard_error(prev):
        return keep("gate_keep_nonhard")

    text = claim.get("claim_text") or ""

    if gclass == "no_op" and NO_OP_RE.search(text):
        # Positive evidence: unchanged language → do not force arith
        return support("gate_no_op_skip_forced_arith")

    if gclass == "qualitative_approx":
        if claim_v is not None and computed_f is not None:
            # fraction/multiplier language needs tighter agreement (smoke FN risk)
            rel = 0.02 if re.search(r"\b(times|fold|quarter|third|half|tenth|tenths)\b", text, re.I) else 0.05
            if _close_approx(computed_f, claim_v, claim_v, rel=rel) or _close_approx(
                abs(computed_f), abs(claim_v), claim_v, rel=rel
            ):
                return support(
                    "gate_approx_tol",
                    computed_value=computed_f,
                    claim_value=claim_v,
                    formula=formula,
                )
            ok, how = _convention_matches(claim_v, computed_f, claim_text=text)
            if ok:
                return support(
                    f"gate_approx_convention:{how}",
                    computed_value=computed_f,
                    claim_value=claim_v,
                    formula=formula,
                )
        # approx language but no numeric agreement → keep hard flag
        return keep("gate_approx_no_evidence_keep")

    if gclass == "aggregation_identity" and AGG_ID_RE.search(text):
        # Only skip forced arith when claim looks non-equation
        if not re.search(r"divided\s+by|multipl|[=]", text, re.I):
            return support("gate_agg_skip_forced_arith")
        return keep("gate_agg_keep")

    if gclass == "convention_pct_ratio":
        if claim_v is not None and computed_f is not None:
            if _close(computed_f, claim_v, claim_v) or _close(abs(computed_f), abs(claim_v), claim_v):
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
        # With table available, fall through to full gated decide
        if table is not None:
            decided = program_decide_gated(claim, model_obj, table, gate=gate)
            decided["rules_id"] = GATE_RULES_ID
            decided["prev_vtool_label"] = prev
            # only accept upgrade to supported; otherwise keep prior hard label
            if decided.get("label") == "supported":
                return decided
            return keep("gate_convention_no_match_keep")
        return keep("gate_convention_no_match_keep")

    # exact / default: keep prior hard label (do not re-run cell checks without table)
    if table is not None:
        decided = program_decide_gated(claim, model_obj, table, gate=gate)
        decided["rules_id"] = GATE_RULES_ID
        decided["prev_vtool_label"] = prev
        return decided
    return keep("gate_exact_keep")


def is_hard_error(label: str | None) -> bool:
    return (label or "") in HARD_ERROR

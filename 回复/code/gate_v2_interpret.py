"""E1 v2 interpret-then-verify (27).

CRITICAL: interpretation must NOT see cell values — only claim text + row/col names.
Otherwise the model can pick a reading that fits the numbers (AES trap).
Spec model ≠ arbiter (no gpt-6-sol). Program evaluates all acceptable readings;
error only if EVERY reading fails.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from agents import _parse_json_obj
from gate_checkability import approx_matches, is_hard_error  # tol table helpers from 26
from llm import chat
from table_utils import flatten_table_numbers, parse_number, table_to_markdown
from vtool import _claim_value

GATE_RULES_ID = "e1_gate_v2b_interpret_c_2026-12-08"  # 28: method = v2b; keep non-arith hard
GATE_ASSIST_MODEL = "gpt-6-astra/azure_L/qwb"  # ≠ sol
PROMPT = (Path(__file__).resolve().parents[1] / "prompts" / "interpret_assert.txt").read_text()

_NUM_MASK = re.compile(
    r"[-−–]?\(?\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?\)?(?:\s*(?:%|bps|pp))?",
    re.I,
)


def redact_numbers(text: str) -> str:
    if not text:
        return ""
    return _NUM_MASK.sub("___", text)


def table_headers_only_md(table: list[list[Any]] | None) -> str:
    """Markdown table with headers/row names kept; numeric cells → ___."""
    if not table:
        return "(empty table)"
    rows = []
    for r_i, row in enumerate(table):
        out_row = []
        for c_i, cell in enumerate(row):
            s = "" if cell is None else str(cell).strip()
            if r_i == 0 or c_i == 0:
                # keep header row and first-column labels; still mask embedded numbers lightly
                out_row.append(redact_numbers(s) if r_i != 0 and c_i == 0 and parse_number(s)[0] is not None and not any(
                    ch.isalpha() for ch in s
                ) else s)
            else:
                val, _, _ = parse_number(s)
                out_row.append("___" if val is not None else redact_numbers(s))
        rows.append(out_row)
    return table_to_markdown(rows)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _lookup_cell(table, row_label: str, col_header: str) -> float | None:
    if not table or (not row_label and not col_header):
        return None
    flat = flatten_table_numbers(table)
    rr, cc = _norm(row_label), _norm(col_header)
    # prefer both match
    for c in flat:
        r, h = _norm(c["row_name"]), _norm(c["col_name"])
        if rr and cc:
            if (rr in r or r in rr) and (cc in h or h in cc or cc == h):
                return float(c["value"])
        elif rr and (rr in r or r in rr):
            return float(c["value"])
        elif cc and (cc in h or h in cc):
            return float(c["value"])
    return None


def _as_float(x: Any) -> float | None:
    """Coerce model/claim values; reject list/dict (common LLM slip)."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, (list, tuple)):
        for y in x:
            v = _as_float(y)
            if v is not None:
                return v
        return None
    if isinstance(x, dict):
        for k in ("value", "claim_value", "num", "amount"):
            if k in x:
                v = _as_float(x[k])
                if v is not None:
                    return v
        return None
    try:
        v, _, _ = parse_number(str(x))
        return float(v) if v is not None else None
    except Exception:
        return None


def _ceq(a: float, b: float, nd: int | None = None) -> bool:
    a2, b2 = _as_float(a), _as_float(b)
    if a2 is None or b2 is None:
        return False
    if math.isclose(a2, b2, rel_tol=0.01, abs_tol=1e-6):
        return True
    if nd is not None:
        return round(a2, nd) == round(b2, nd)
    try:
        s = str(b2)
        if "." in s:
            n = min(len(s.split(".")[-1]), 4)
            return round(a2, n) == round(b2, n)
    except Exception:
        pass
    return False


def _eval_template(template: str, focus: float, base: float) -> float | None:
    t = (template or "").strip().lower().replace(" ", "")
    mapping = {
        "(focus-base)/base*100": (focus - base) / base * 100 if base else None,
        "(focus-base)/base": (focus - base) / base if base else None,
        "(base-focus)/base*100": (base - focus) / base * 100 if base else None,
        "(base-focus)/base": (base - focus) / base if base else None,
        "(focus-base)/focus*100": (focus - base) / focus * 100 if focus else None,
        "focus/base*100": focus / base * 100 if base else None,
        "focus/base": focus / base if base else None,
        "focus-base": focus - base,
        "base-focus": base - focus,
        "focus": focus,
        "base": base,
    }
    # normalize template keys
    key = t.replace("×", "*")
    if key in mapping:
        return mapping[key]
    # fuzzy
    if "focus-base" in key and "/base" in key and "100" in key:
        return (focus - base) / base * 100 if base else None
    if "base-focus" in key and "/base" in key and "100" in key:
        return (base - focus) / base * 100 if base else None
    if key in {"focus/base*100", "(focus)/base*100"}:
        return focus / base * 100 if base else None
    return None


def _default_template(direction: str, quantity_type: str) -> str:
    d = (direction or "").lower()
    q = (quantity_type or "").lower()
    if d == "exceed" or q in {"pct_change", "difference"} and d == "exceed":
        return "(focus - base) / base * 100"
    if d == "fall":
        return "(base - focus) / base * 100"  # base=earlier
    if d == "rise":
        return "(focus - base) / base * 100"
    if q == "ratio" or q == "share":
        return "focus / base * 100"
    if q in {"level", "delta", "difference"}:
        return "focus"
    if d == "unchanged":
        return "focus"
    return "(focus - base) / base * 100"


def _compare_ok(compare: str, approx_cue: str, actual: float, claim_v: float | None, text: str) -> bool:
    if claim_v is None:
        return False
    cmp = (compare or "eq").lower()
    cue = (approx_cue or "none").lower()
    if cmp == "unchanged" or cue == "unchanged":
        return _ceq(actual, claim_v) or abs(actual - claim_v) / max(abs(claim_v), 1e-9) <= 0.01
    if cmp == "gt" or cue == "more_than":
        return actual > claim_v
    if cmp == "lt" or cue == "less_than":
        return actual < claim_v
    if cmp == "approx" or cue not in {"none", ""}:
        ok, _ = approx_matches(text if cue != "none" else f"roughly {text}", claim_v, actual)
        if ok:
            return True
        # fallback 5% for roughly family
        if abs(actual - claim_v) / max(abs(claim_v), 1e-9) <= 0.05:
            return True
        return _ceq(actual, claim_v)
    # eq with statement rounding
    return _ceq(actual, claim_v)


def evaluate_reading(reading: dict, table, claim: dict, claim_text: str) -> dict:
    """Program: fetch cells by labels, compute, compare."""
    base_spec = reading.get("base") or {}
    focus_spec = reading.get("focus") or {}
    base_v = _lookup_cell(table, base_spec.get("row_label") or "", base_spec.get("col_header") or "")
    focus_v = _lookup_cell(table, focus_spec.get("row_label") or "", focus_spec.get("col_header") or "")
    claim_v = _as_float(reading.get("claim_value"))
    if claim_v is None:
        claim_v = _as_float(_claim_value(claim))
    # sometimes claim text number
    if claim_v is None:
        cv, _, _ = parse_number(claim_text)
        claim_v = _as_float(cv)

    direction = (reading.get("direction") or "").lower()
    qtype = (reading.get("quantity_type") or "").lower()
    template = reading.get("formula_template") or _default_template(direction, qtype)

    if qtype == "none" or direction == "unchanged" or (reading.get("compare") or "") == "unchanged":
        # no forced arith: if focus equals claim (level) → supported
        if focus_v is not None and claim_v is not None and _ceq(focus_v, claim_v):
            return {"ok": True, "mode": "v2_unchanged_level", "focus": focus_v, "claim_v": claim_v}
        if focus_v is not None and base_v is not None and _ceq(focus_v, base_v):
            return {"ok": True, "mode": "v2_unchanged_equal_periods", "focus": focus_v, "base": base_v}
        return {"ok": False, "mode": "v2_unchanged_fail", "focus": focus_v, "base": base_v}

    if focus_v is None and base_v is None:
        return {"ok": False, "mode": "v2_no_cells", "unverifiable": True}

    # level-only
    if template.strip().lower() in {"focus", "focus-base"} and (base_v is None or template.strip().lower() == "focus"):
        if focus_v is None or claim_v is None:
            return {"ok": False, "mode": "v2_level_missing", "unverifiable": True}
        ok = _compare_ok(reading.get("compare") or "eq", reading.get("approx_cue") or "none", focus_v, claim_v, claim_text)
        return {"ok": ok, "mode": "v2_level", "actual": focus_v, "claim_v": claim_v}

    if focus_v is None or base_v is None:
        return {"ok": False, "mode": "v2_missing_operand", "focus": focus_v, "base": base_v, "unverifiable": True}

    actual = _eval_template(template, focus_v, base_v)
    if actual is None:
        # try direction defaults
        for tmpl in (
            _default_template(direction, qtype),
            "(focus - base) / base * 100",
            "(base - focus) / base * 100",
            "focus / base * 100",
        ):
            actual = _eval_template(tmpl, focus_v, base_v)
            if actual is not None:
                template = tmpl
                break
    if actual is None or claim_v is None:
        return {"ok": False, "mode": "v2_eval_fail", "unverifiable": True, "template": template}

    ok = _compare_ok(reading.get("compare") or "eq", reading.get("approx_cue") or "none", actual, float(claim_v), claim_text)
    return {
        "ok": ok,
        "mode": "v2_formula",
        "actual": actual,
        "claim_v": claim_v,
        "focus": focus_v,
        "base": base_v,
        "template": template,
    }


def interpret_claim(
    claim: dict,
    table,
    pre=None,
    post=None,
    *,
    channel: str = "gpt",
    model: str = GATE_ASSIST_MODEL,
) -> dict:
    claim_text = claim.get("claim_text") or ""
    meta = {
        k: claim.get(k)
        for k in ("claim_type", "unit", "scale", "period", "line_item", "operation")
        # deliberately omit value — reading must not depend on it
    }
    pre_s = pre if isinstance(pre, str) else "\n".join(pre or [])
    post_s = post if isinstance(post, str) else "\n".join(post or [])
    prompt = (
        PROMPT.replace("{claim_text}", claim_text)
        .replace("{claim_meta}", json.dumps(meta, ensure_ascii=False))
        .replace("{table_headers_md}", table_headers_only_md(table))
        .replace("{context_redacted}", redact_numbers(pre_s)[:2000] + "\n" + redact_numbers(post_s)[:2000])
    )
    raw = chat(
        [{"role": "user", "content": prompt}],
        channel=channel,
        model=model,
        temperature=0.0,
        max_tokens=1200,
    )
    try:
        obj = _parse_json_obj(raw)
    except Exception:
        obj = {"ambiguous": True, "readings": [], "parse_error": True, "raw_head": raw[:300]}
    # ensure readings list
    readings = obj.get("readings")
    if not isinstance(readings, list) or not readings:
        readings = [
            {
                "quantity_type": obj.get("quantity_type") or "pct_change",
                "direction": obj.get("direction") or "none",
                "base": obj.get("base") or {},
                "focus": obj.get("focus") or {},
                "compare": obj.get("compare") or "eq",
                "approx_cue": obj.get("approx_cue") or "none",
                "formula_template": _default_template(obj.get("direction") or "", obj.get("quantity_type") or ""),
                "claim_value": obj.get("claim_value"),
            }
        ]
        obj["readings"] = readings
    # inject claim_value from claim object into readings if missing
    cv = _claim_value(claim)
    for r in readings:
        if r.get("claim_value") is None and cv is not None:
            r["claim_value"] = cv
    obj["rules_id"] = GATE_RULES_ID
    obj["model"] = model
    return obj


def v2_verify_claim(
    claim: dict,
    table,
    pre=None,
    post=None,
    commentary: str = "",
    *,
    channel: str = "gpt",
    model: str = GATE_ASSIST_MODEL,
    fallback_label: str | None = None,
) -> dict:
    """Interpret (no values) then program-evaluate.

    - supported only if some reading positively matches;
    - arith_error if some reading computes and mismatches;
    - if all readings unverifiable / no cells: keep fallback_label (usually prior V-tool),
      so we do not drop confirmed true errors into a soft bucket (27 freeze recall).
    """
    spec = interpret_claim(claim, table, pre, post, channel=channel, model=model)
    text = claim.get("claim_text") or ""
    results = []
    for rd in spec.get("readings") or []:
        results.append(evaluate_reading(rd, table, claim, text))
    any_ok = any(r.get("ok") for r in results)
    any_mismatch = any((not r.get("ok")) and (not r.get("unverifiable")) for r in results)
    all_unv = (not results) or all(r.get("unverifiable") for r in results)
    fb = fallback_label or claim.get("label")
    # Only override non-arith hard labels with support when interpret found mismatch-class issues.
    # scale/period/entity/unsupported true-errors often "look like" matching levels — keep prior.
    non_arith_hard = {
        "scale_unit_error",
        "period_error",
        "entity_error",
        "unsupported",
    }
    if any_ok:
        if fb in non_arith_hard:
            label = fb
            mode = "v2_keep_nonarith_hard"
        else:
            label = "supported"
            mode = "v2_interpret_support"
    elif any_mismatch:
        label = "arith_error"
        mode = "v2_interpret_mismatch"
    else:
        # cannot evaluate — do not invent support; keep prior hard label if any
        label = fb if fb else "unverifiable_extract"
        mode = "v2_interpret_fallback"
    return {
        "label": label,
        "mode": mode,
        "rules_id": GATE_RULES_ID,
        "spec": spec,
        "reading_results": results,
        "locate_model": model,
        "fallback_label": fb,
        "all_unverifiable": all_unv,
    }

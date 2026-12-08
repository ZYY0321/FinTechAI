"""V-tool verifier (14): LLM locates operands/formula; program checks equality."""
from __future__ import annotations

import ast
import json
import math
import re
from typing import Any

from agents import _parse_json_obj
from llm import chat
from table_utils import flatten_table_numbers, parse_number, table_to_markdown, texts_join

ROOT_PROMPTS = __file__.replace("vtool.py", "")  # unused
from pathlib import Path

PROMPT = (Path(__file__).resolve().parents[1] / "prompts" / "vtool_verify.txt").read_text()

VERDICTS = {
    "supported",
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
    "unverifiable",
}


def _fill(tmpl: str, **kw) -> str:
    out = tmpl
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else str(v))
    return out


def safe_calc(expr: str) -> float | None:
    expr = (expr or "").strip()
    if not expr or len(expr) > 200:
        return None
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.Load)):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            continue
        if hasattr(ast, "Num") and isinstance(node, ast.Num):  # type: ignore[attr-defined]
            continue
        if isinstance(node, (ast.UAdd, ast.USub, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)):
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            continue
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)
        ):
            continue
        return None
    try:
        return float(eval(compile(tree, "<v>", "eval"), {"__builtins__": {}}, {}))
    except Exception:
        return None


def _close(a: float, b: float, claim_value: Any = None) -> bool:
    if math.isclose(a, b, rel_tol=0.01, abs_tol=1e-6):
        return True
    # round to claim decimal places if claim looks like a float string/number
    try:
        s = str(claim_value)
        if "." in s:
            nd = len(s.split(".")[-1].rstrip("0")) if s.split(".")[-1] else 0
            nd = min(nd, 6)
            if round(a, nd) == round(b, nd):
                return True
        for nd in (0, 1, 2):
            if round(a, nd) == round(b, nd):
                return True
    except Exception:
        pass
    return False


def _norm_label(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def cells_verbatim_ok(cells: list[dict], table) -> tuple[bool, str]:
    if not cells:
        return True, "no_cells"
    flat = flatten_table_numbers(table)
    # also keep raw string row/col pairs from flatten
    catalog = []
    for c in flat:
        catalog.append(
            (
                _norm_label(str(c.get("row_name", ""))),
                _norm_label(str(c.get("col_name", ""))),
                float(c["value"]),
            )
        )
    for cell in cells:
        rr = _norm_label(str(cell.get("row_label", "")))
        cc = _norm_label(str(cell.get("col_header", "")))
        try:
            vv = float(cell.get("value"))
        except Exception:
            return False, f"bad_value:{cell}"
        hit = False
        for r, c, v in catalog:
            if rr and rr not in r and r not in rr and rr != r:
                # require exact or containment either way for slight whitespace
                if rr != r:
                    continue
            if cc and cc not in c and c not in cc and cc != c:
                if cc != c:
                    continue
            if _close(vv, v):
                hit = True
                break
        # stricter: prefer exact normalized equality on labels
        if not hit:
            for r, c, v in catalog:
                if rr == r and (not cc or cc == c) and _close(vv, v):
                    hit = True
                    break
        if not hit:
            return False, f"cell_not_in_table:{cell.get('row_label')}|{cell.get('col_header')}|{cell.get('value')}"
    return True, "ok"


def _claim_value(claim: dict) -> float | None:
    v = claim.get("value")
    if isinstance(v, str):
        v, _, _ = parse_number(v)
    try:
        return float(v) if v is not None else None
    except Exception:
        return None


def program_decide(
    claim: dict,
    model_obj: dict,
    table,
) -> dict:
    """Program-side equality + schema enforcement (14)."""
    ctype = (claim.get("claim_type") or "lookup").lower()
    verdict = (model_obj.get("verdict") or "").strip().lower()
    if verdict not in VERDICTS:
        verdict = "unverifiable"

    cells = model_obj.get("cells_used") or []
    if not isinstance(cells, list):
        cells = []
    ok, why = cells_verbatim_ok(cells, table)
    if cells and not ok:
        return {
            "label": "unverifiable",
            "mode": "vtool_cell_reject",
            "reject": why,
            "model": model_obj,
        }

    claim_v = _claim_value(claim)
    formula = model_obj.get("formula")
    computed = model_obj.get("computed_value")
    if computed is None and formula:
        computed = safe_calc(str(formula))
    try:
        computed_f = float(computed) if computed is not None else None
    except Exception:
        computed_f = safe_calc(str(computed)) if computed is not None else None

    # derived must have formula+computed
    if ctype == "derived" or (formula and computed_f is not None):
        if not formula or computed_f is None:
            return {
                "label": "unverifiable",
                "mode": "vtool_missing_formula",
                "model": model_obj,
            }
        # program equality
        if claim_v is None:
            return {"label": "unverifiable", "mode": "vtool_no_claim_value", "model": model_obj}
        if _close(computed_f, claim_v, claim_v) or _close(abs(computed_f), abs(claim_v), claim_v):
            return {
                "label": "supported",
                "mode": "vtool",
                "computed_value": computed_f,
                "claim_value": claim_v,
                "formula": formula,
                "model": model_obj,
            }
        # mismatch → arith_error (program decides)
        return {
            "label": "arith_error",
            "mode": "vtool",
            "computed_value": computed_f,
            "claim_value": claim_v,
            "formula": formula,
            "model": model_obj,
        }

    # lookup / no formula: trust model verdict if cells/text cited, else unverifiable
    if verdict == "supported":
        if cells or (model_obj.get("text_spans_used") or []):
            return {"label": "supported", "mode": "vtool_lookup", "model": model_obj}
        return {"label": "unverifiable", "mode": "vtool_lookup_no_evidence", "model": model_obj}
    if verdict in {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}:
        return {"label": verdict, "mode": "vtool_lookup", "model": model_obj}
    return {"label": "unverifiable", "mode": "vtool", "model": model_obj}


def vtool_verify_claim(
    claim: dict,
    table,
    pre,
    post,
    commentary: str = "",
    *,
    channel: str = "gpt",
    model: str = "gpt-6-astra/azure_L/qwb",
) -> dict:
    table_md = table_to_markdown(table) if table is not None else ""
    claim_json = {
        k: claim.get(k)
        for k in (
            "claim_text",
            "value",
            "unit",
            "scale",
            "period",
            "line_item",
            "claim_type",
            "operation",
            "operands",
        )
    }
    calc_block = "(optional) You may set formula to a Python arithmetic expression; computed_value should match it."
    prompt = _fill(
        PROMPT,
        claim_json=json.dumps(claim_json, ensure_ascii=False),
        commentary=(commentary or "")[:3000],
        table_md=table_md,
        pre_text=(pre if isinstance(pre, str) else "\n".join(pre or []))[:3000],
        post_text=(post if isinstance(post, str) else "\n".join(post or []))[:3000],
        calc_block=calc_block,
    )

    def _once() -> dict:
        raw = chat(
            [{"role": "user", "content": prompt}],
            channel=channel,
            model=model,
            temperature=0.0,
            max_tokens=1200,
        )
        try:
            return _parse_json_obj(raw)
        except Exception:
            return {"verdict": "unverifiable", "parse_error": True, "raw_head": raw[:200]}

    obj = _once()
    result = program_decide(claim, obj, table)
    # retry once on cell reject or missing formula for derived
    if result.get("mode") in {"vtool_cell_reject", "vtool_missing_formula"}:
        obj = _once()
        result = program_decide(claim, obj, table)
        if result.get("mode") in {"vtool_cell_reject", "vtool_missing_formula"}:
            result = {
                "label": "unverifiable",
                "mode": result.get("mode"),
                "model": obj,
                "retried": True,
            }
    # normalize label name for pipeline
    lab = result.get("label")
    if lab == "unverifiable":
        result["label"] = "unverifiable_extract"
    return result


def vtool_verify_claims(claims: list[dict], table, pre, post, commentary: str = "", **kw) -> list[dict]:
    out = []
    for c in claims:
        if c.get("extract_failed") or c.get("label") == "extract_failed":
            out.append(c)
            continue
        r = vtool_verify_claim(c, table, pre, post, commentary, **kw)
        out.append({**c, "verify": r, "label": r["label"]})
    return out

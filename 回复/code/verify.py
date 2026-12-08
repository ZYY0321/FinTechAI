from __future__ import annotations

import math
import re
from typing import Any

from table_utils import flatten_table_numbers, normalize_value, parse_number, texts_join


def _close(a: float, b: float, rel: float = 0.01, abs_tol: float = 1e-6) -> bool:
    if math.isclose(a, b, rel_tol=rel, abs_tol=abs_tol):
        return True
    # rounding to integer / 1 decimal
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


def _match_lookup(claim: dict, table_cells: list[dict], text_nums: list[dict]) -> str:
    cval, cunit, cscale = claim.get("value"), claim.get("unit"), claim.get("scale")
    if isinstance(cval, str):
        cval, u2, s2 = parse_number(cval)
        cunit = cunit or u2
        cscale = cscale or s2
    if cval is None:
        return "unverifiable_extract"

    cn, cfam = normalize_value(float(cval), cunit, cscale)
    period = (claim.get("period") or "").lower()
    line = (claim.get("line_item") or "").lower()

    candidates = []
    for cell in table_cells:
        vn, fam = normalize_value(cell["value"], cell.get("unit"), cell.get("scale"))
        if fam != cfam and not (fam == "absolute" and cfam == "absolute"):
            # allow absolute vs absolute only primarily; percent families must match
            if {fam, cfam} != {"absolute"}:
                # still allow if both absolute-like
                if fam != cfam:
                    continue
        if _close(cn, vn) or _close(abs(cn), abs(vn)):
            candidates.append(cell)
    for tn in text_nums:
        vn, fam = normalize_value(tn["value"], tn.get("unit"), tn.get("scale"))
        if fam == cfam and (_close(cn, vn) or _close(abs(cn), abs(vn))):
            candidates.append({"row_name": "(text)", "col_name": tn["raw"], **tn})

    if not candidates:
        # try scale mismatch: claim in millions, table raw
        for cell in table_cells:
            for sc in (None, "thousand", "million", "billion"):
                vn, fam = normalize_value(cell["value"], cell.get("unit"), sc)
                cn2, _ = normalize_value(float(cval), cunit, sc if cscale is None else cscale)
                if fam == "absolute" and _close(cn2 if cscale else cn, vn):
                    return "scale_unit_error"
            # reverse: claim without scale, cell with implied
            for sc in ("thousand", "million", "billion"):
                vn, _ = normalize_value(cell["value"], cell.get("unit"), sc)
                if _close(cn, vn):
                    return "scale_unit_error"
        return "unsupported"

    # period / entity checks (heuristic)
    def period_ok(cell):
        if not period:
            return True
        blob = f"{cell.get('col_name','')} {cell.get('row_name','')}".lower()
        # extract years from period and blob
        years_p = set(re.findall(r"20\d{2}|19\d{2}", period))
        years_b = set(re.findall(r"20\d{2}|19\d{2}", blob))
        if years_p and years_b and years_p.isdisjoint(years_b):
            return False
        return True

    def entity_ok(cell):
        if not line:
            return True
        blob = f"{cell.get('row_name','')}".lower()
        # weak overlap
        tokens = [t for t in re.split(r"[^a-z0-9]+", line) if len(t) > 2]
        if not tokens:
            return True
        hit = sum(1 for t in tokens if t in blob)
        return hit >= max(1, len(tokens) // 2)

    good = [c for c in candidates if period_ok(c) and entity_ok(c)]
    if good:
        return "supported"
    # exists but period wrong?
    if any(not period_ok(c) for c in candidates):
        return "period_error"
    if any(not entity_ok(c) for c in candidates):
        return "entity_error"
    return "supported"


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
        # resolve operand numbers from table/text by parse_number on operand strings
        op_vals = []
        for opnd in claim.get("operands") or []:
            v, u, s = parse_number(opnd)
            if v is None:
                # try find matching cell by row name substring
                for cell in table_cells:
                    if str(opnd).lower() in str(cell.get("row_name", "")).lower():
                        v, u, s = cell["value"], cell.get("unit"), cell.get("scale")
                        break
            if v is not None:
                vn, _ = normalize_value(v, u, s)
                op_vals.append(vn)
        expected = _eval_op(claim.get("operation"), op_vals)
        cval = claim.get("value")
        if isinstance(cval, str):
            cval, u, s = parse_number(cval)
        else:
            u, s = claim.get("unit"), claim.get("scale")
        if cval is None or expected is None:
            # fallback to lookup
            label = _match_lookup(claim, table_cells, text_nums)
            return {"label": label, "mode": "derived_fallback_lookup"}
        cn, fam = normalize_value(float(cval), u, s)
        # pct_change expected already in percent
        if _close(cn, expected) or _close(cn, expected * 100) or _close(cn / 100.0, expected):
            return {"label": "supported", "mode": "derived", "expected": expected}
        # operands found but wrong result
        if len(op_vals) >= 1:
            # check if claimed value exists as lookup elsewhere -> maybe wrong op
            lookup = _match_lookup(claim, table_cells, text_nums)
            if lookup == "supported":
                return {"label": "supported", "mode": "derived_but_lookup_ok", "expected": expected}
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

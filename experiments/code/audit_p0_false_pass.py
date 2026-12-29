#!/usr/bin/env python3
"""Independent false-pass audit on C1 supported claims (seed=42, n=60).

Does NOT trust verify.py labels. Recomputes lookup cell binding and derived
formulas against sample10 tables/text, then judges whether 'supported' was correct.
"""
from __future__ import annotations

import json
import math
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

from table_utils import flatten_table_numbers, parse_number, texts_join

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "results" / "p0" / "all_v2.json"
SAMPLE10 = ROOT / "data" / "sample10.json"
OUT_JSON = ROOT / "results" / "p0" / "false_pass_audit60.json"
OUT_MD = ROOT / "P0_核验器双向审计.md"

SEED = 42
N = 60
FALSE_ERROR_RATE = 3.6  # existing human audit: 4/110


def _close(a: float, b: float, rel: float = 0.02, abs_tol: float = 0.05) -> bool:
    if math.isclose(a, b, rel_tol=rel, abs_tol=abs_tol):
        return True
    for nd in (0, 1, 2):
        if round(a, nd) == round(b, nd):
            return True
    return False


def _tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", (s or "").lower()) if len(t) > 2]


def _entity_score(line: str, row_name: str) -> float:
    if not line:
        return 0.5  # unspecified
    toks = _tokens(line)
    if not toks:
        return 0.5
    blob = (row_name or "").lower()
    hit = sum(1 for t in toks if t in blob)
    return hit / len(toks)


def _years(s: str) -> set[str]:
    return set(re.findall(r"20\d{2}|19\d{2}", s or ""))


def _period_score(period: str, col_name: str, row_name: str = "") -> float:
    if not period:
        return 0.5
    yp = _years(period)
    yb = _years(f"{col_name} {row_name}")
    if not yp:
        # soft text match e.g. quarter phrases — keep neutral
        return 0.5
    if not yb:
        return 0.4
    if yp & yb:
        return 1.0
    return 0.0


def _table_header_scale(table: list) -> str | None:
    if not table:
        return None
    blob = " ".join(str(c) for c in table[0]).lower()
    # also first column of later rows sometimes carries unit note
    if len(table) > 1:
        blob += " " + str(table[1][0] if table[1] else "").lower()
    # scan full small tables
    blob = " ".join(str(c) for r in table[:3] for c in r).lower()
    if "billion" in blob or "( in bn" in blob:
        return "billion"
    if "million" in blob or "in millions" in blob or "( in millions" in blob:
        return "million"
    if "thousand" in blob:
        return "thousand"
    return None


def _value_matches(claim_val: float, claim_scale: str | None, cell_val: float, table_scale: str | None) -> tuple[bool, str]:
    """Return (match?, how). Claim may say 187 million while cell is 187 under million header."""
    cv = float(claim_val)
    sv = float(cell_val)
    if _close(cv, sv) or _close(abs(cv), abs(sv)):
        return True, "raw"
    # percent 0.46 vs 46
    if _close(cv * 100, sv) or _close(cv, sv * 100):
        return True, "percent_x100"
    # claim has scale word, table already in that unit
    cs = (claim_scale or "").lower() if claim_scale else ""
    ts = (table_scale or "").lower() if table_scale else ""
    if cs and ts and cs == ts and (_close(cv, sv) or _close(abs(cv), abs(sv))):
        return True, f"scale_header_{ts}"
    # magnitude bridge only when scales differ
    for name, m in (("thousand", 1e3), ("million", 1e6), ("billion", 1e9)):
        if _close(cv * m, sv) or _close(cv, sv * m) or _close(abs(cv) * m, abs(sv)) or _close(abs(cv), abs(sv) * m):
            return True, f"magnitude_{name}"
    return False, ""


def _nums_in_text(text: str) -> list[dict]:
    out = []
    for m in re.finditer(
        r"[-−–]?\(?\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?\)?(?:\s*(?:%|bps))?",
        text or "",
    ):
        raw = m.group(0)
        val, unit, scale = parse_number(raw)
        if val is None:
            continue
        start, end = m.span()
        ctx = text[max(0, start - 60) : min(len(text), end + 60)]
        out.append({"raw": raw, "value": val, "unit": unit, "scale": scale, "ctx": ctx, "row_name": "(text)", "col_name": raw})
    return out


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


def _claim_number(claim: dict) -> tuple[float | None, str | None, str | None]:
    cval, cunit, cscale = claim.get("value"), claim.get("unit"), claim.get("scale")
    if isinstance(cval, str):
        cval, u2, s2 = parse_number(cval)
        cunit = cunit or u2
        cscale = cscale or s2
    if cval is None:
        return None, cunit, cscale
    return float(cval), cunit, cscale


def resolve_operand(opnd: str, cells: list[dict], text_nums: list[dict], line_item: str, table_scale: str | None) -> dict:
    """Bind operand string to best table/text source."""
    # Prefer explicit number in operand; ignore year-like parens for sign
    cleaned = re.sub(r"\((?:[^)]*)\)", " ", str(opnd))  # strip parenthetical notes
    v, u, s = parse_number(cleaned)
    if v is None:
        v, u, s = parse_number(opnd)
    years = _years(str(opnd))
    candidates = []
    sources = list(cells) + list(text_nums)
    for src in sources:
        if v is not None:
            ok, how = _value_matches(v, s or table_scale, float(src["value"]), table_scale if src.get("row_name") != "(text)" else None)
            if not ok and not (_close(float(v), float(src["value"])) or _close(abs(float(v)), abs(float(src["value"])))):
                continue
            how = how or "raw"
        else:
            # name-only operand: match row
            if _entity_score(str(opnd), src.get("row_name", "")) < 0.5:
                continue
            how = "name"
        es = _entity_score(line_item, src.get("row_name", ""))
        # also score operand text vs row
        es = max(es, _entity_score(str(opnd), src.get("row_name", "")))
        ps = _period_score(" ".join(years), src.get("col_name", ""), src.get("row_name", ""))
        if years and _years(src.get("col_name", "") + " " + src.get("row_name", "")):
            if years & _years(src.get("col_name", "") + " " + src.get("row_name", "")):
                ps = 1.0
            else:
                ps = 0.0
        score = es * 2 + ps * 2 + (1.0 if how else 0)
        candidates.append({"src": src, "how": how, "score": score, "parsed_opnd": v})
    candidates.sort(key=lambda x: -x["score"])
    if not candidates:
        return {"ok": False, "parsed": v, "bind": None, "note": "no_source"}
    best = candidates[0]
    # ambiguity: another candidate with close score but different cell
    ambiguous = False
    for alt in candidates[1:5]:
        s0, s1 = best["src"], alt["src"]
        if (s0.get("r"), s0.get("c"), s0.get("row_name"), s0.get("col_name")) != (
            s1.get("r"),
            s1.get("c"),
            s1.get("row_name"),
            s1.get("col_name"),
        ) and abs(alt["score"] - best["score"]) < 0.75:
            # same value different cell
            if _close(float(s0["value"]), float(s1["value"])) or True:
                if s0.get("row_name") != s1.get("row_name") or s0.get("col_name") != s1.get("col_name"):
                    ambiguous = True
                    break
    bind = {
        "row_name": best["src"].get("row_name"),
        "col_name": best["src"].get("col_name"),
        "value": best["src"].get("value"),
        "raw": best["src"].get("raw"),
        "r": best["src"].get("r"),
        "c": best["src"].get("c"),
        "how": best["how"],
        "score": best["score"],
    }
    return {"ok": True, "parsed": v if v is not None else float(best["src"]["value"]), "bind": bind, "ambiguous": ambiguous, "n_cand": len(candidates)}


def audit_lookup(claim: dict, cells: list[dict], text_nums: list[dict], table_scale: str | None) -> dict:
    cval, cunit, cscale = _claim_number(claim)
    period = claim.get("period") or ""
    line = claim.get("line_item") or ""
    if cval is None:
        return {
            "human_ok": False,
            "verdict": "false_pass",
            "reason": "no_numeric_value",
            "binding": None,
        }

    value_hits = []
    for src in list(cells) + list(text_nums):
        ts = None if src.get("row_name") == "(text)" else table_scale
        ok, how = _value_matches(cval, cscale, float(src["value"]), ts)
        if not ok:
            continue
        es = _entity_score(line, src.get("row_name", ""))
        ps = _period_score(period, src.get("col_name", ""), src.get("row_name", ""))
        value_hits.append({"src": src, "how": how, "entity": es, "period": ps, "score": es * 3 + ps * 3})

    value_hits.sort(key=lambda x: -x["score"])

    # Semantic target: best row/col for line+period, then compare value
    semantic = []
    for src in cells:
        es = _entity_score(line, src.get("row_name", ""))
        ps = _period_score(period, src.get("col_name", ""), src.get("row_name", ""))
        if es >= 0.5 and ps >= 0.4:
            semantic.append({"src": src, "entity": es, "period": ps, "score": es * 3 + ps * 3})
    semantic.sort(key=lambda x: -x["score"])

    binding = None
    if value_hits:
        best = value_hits[0]
        binding = {
            "row_name": best["src"].get("row_name"),
            "col_name": best["src"].get("col_name"),
            "value": best["src"].get("value"),
            "raw": best["src"].get("raw"),
            "how": best["how"],
            "entity_score": best["entity"],
            "period_score": best["period"],
            "from": "text" if best["src"].get("row_name") == "(text)" else "table",
        }

    # Decision rules
    good_hits = [h for h in value_hits if h["entity"] >= 0.5 and h["period"] >= 0.4]
    period_ok_hits = [h for h in value_hits if h["period"] >= 0.4]
    unique_vals = {round(float(h["src"]["value"]), 6) for h in value_hits}

    # Case: semantic cells exist and disagree with claim
    if semantic and line and _years(period):
        top_sem = [s for s in semantic if s["entity"] >= 0.6 and s["period"] >= 0.9]
        if top_sem:
            # if best semantic cell value doesn't match claim → false
            sem_ok = any(_value_matches(cval, cscale, float(s["src"]["value"]), table_scale)[0] for s in top_sem[:3])
            if not sem_ok and value_hits:
                # matched some other cell
                return {
                    "human_ok": False,
                    "verdict": "false_pass",
                    "reason": "value_matches_wrong_cell_semantic_disagrees",
                    "binding": binding,
                    "semantic_cell": {
                        "row_name": top_sem[0]["src"].get("row_name"),
                        "col_name": top_sem[0]["src"].get("col_name"),
                        "value": top_sem[0]["src"].get("value"),
                    },
                    "n_value_hits": len(value_hits),
                }
            if not sem_ok and not value_hits:
                return {
                    "human_ok": False,
                    "verdict": "false_pass",
                    "reason": "semantic_cell_value_mismatch",
                    "binding": {
                        "row_name": top_sem[0]["src"].get("row_name"),
                        "col_name": top_sem[0]["src"].get("col_name"),
                        "value": top_sem[0]["src"].get("value"),
                    },
                    "n_value_hits": 0,
                }

    if good_hits:
        return {
            "human_ok": True,
            "verdict": "true_supported",
            "reason": "value+entity+period",
            "binding": binding,
            "n_value_hits": len(value_hits),
        }

    # unique table number + period ok (mirrors fix ③, but we still check period)
    table_only = [h for h in value_hits if h["src"].get("row_name") != "(text)"]
    if table_only and len({round(float(h["src"]["value"]), 6) for h in table_only}) == 1 and any(h["period"] >= 0.4 for h in table_only):
        # If line_item specified and NO entity overlap on any hit → suspicious false pass
        if line and all(h["entity"] < 0.34 for h in table_only):
            return {
                "human_ok": False,
                "verdict": "false_pass",
                "reason": "unique_value_but_entity_mismatch",
                "binding": binding,
                "n_value_hits": len(value_hits),
            }
        return {
            "human_ok": True,
            "verdict": "true_supported",
            "reason": "unique_value_period_ok",
            "binding": binding,
            "n_value_hits": len(value_hits),
            "note": "entity weak but value unique in table",
        }

    if period_ok_hits and not line:
        return {
            "human_ok": True,
            "verdict": "true_supported",
            "reason": "value+period_no_line",
            "binding": binding,
            "n_value_hits": len(value_hits),
        }

    # text-only support with period years in context
    text_hits = [h for h in value_hits if h["src"].get("row_name") == "(text)"]
    if text_hits:
        th = text_hits[0]
        ctx = th["src"].get("ctx", "")
        y_ok = not _years(period) or (_years(period) & _years(ctx)) or _period_score(period, ctx) >= 0.4
        if y_ok:
            return {
                "human_ok": True,
                "verdict": "true_supported",
                "reason": "text_value",
                "binding": binding,
                "n_value_hits": len(value_hits),
            }

    if value_hits:
        # has value match but entity/period fail
        worst = "entity_period_fail"
        if all(h["period"] < 0.4 for h in value_hits):
            worst = "period_mismatch_only"
        elif all(h["entity"] < 0.5 for h in value_hits):
            worst = "entity_mismatch_only"
        return {
            "human_ok": False,
            "verdict": "false_pass",
            "reason": worst,
            "binding": binding,
            "n_value_hits": len(value_hits),
        }

    return {
        "human_ok": False,
        "verdict": "false_pass",
        "reason": "no_value_match_in_table_or_text",
        "binding": None,
        "n_value_hits": 0,
    }


def audit_derived(claim: dict, cells: list[dict], text_nums: list[dict], table_scale: str | None) -> dict:
    cval, cunit, cscale = _claim_number(claim)
    op = claim.get("operation")
    operands = claim.get("operands") or []
    line = claim.get("line_item") or ""
    period = claim.get("period") or ""

    binds = []
    op_vals = []
    for opnd in operands:
        r = resolve_operand(str(opnd), cells, text_nums, line, table_scale)
        binds.append({"operand": opnd, **r})
        if r.get("ok") and r.get("parsed") is not None:
            # use absolute for money cells that got sign-flipped by notes? prefer bind value with claim-intended sign
            pv = float(r["parsed"])
            # If operand text has no minus/paren-as-negative accounting, use abs when table cell positive
            bind_v = float(r["bind"]["value"]) if r.get("bind") else pv
            # Prefer the magnitude from bind, sign from operand parse without paren-note bug
            cleaned = re.sub(r"\((?:[^)]*)\)", " ", str(opnd))
            pv2, _, _ = parse_number(cleaned)
            if pv2 is not None:
                op_vals.append(float(pv2))
            else:
                op_vals.append(abs(bind_v) if not str(opnd).strip().startswith("-") else bind_v)

    expected = _eval_op(op, op_vals)
    formula = f"{op}({', '.join(str(x) for x in op_vals)}) = {expected}"

    # Check wrong-cell coincidence: values match formula but binds fail entity/period
    wrong_cell = False
    for b in binds:
        if not b.get("ok"):
            continue
        bind = b.get("bind") or {}
        es = _entity_score(line, bind.get("row_name", ""))
        ps = _period_score(period if not _years(str(b.get("operand"))) else " ".join(_years(str(b.get("operand")))), bind.get("col_name", ""), bind.get("row_name", ""))
        # operand-local years override
        oy = _years(str(b.get("operand")))
        if oy:
            by = _years(f"{bind.get('col_name','')} {bind.get('row_name','')}")
            if by and oy.isdisjoint(by):
                wrong_cell = True
        if line and bind.get("row_name") != "(text)" and es < 0.34 and _entity_score(str(b.get("operand")), bind.get("row_name", "")) < 0.34:
            wrong_cell = True
        if b.get("ambiguous"):
            # mark note only; not auto false
            pass

    arith_ok = False
    if cval is not None and expected is not None:
        cn = float(cval)
        if (
            _close(cn, expected)
            or _close(cn, expected * 100)
            or _close(cn / 100.0, expected)
            or _close(abs(cn), abs(expected))
            or _close(cn, abs(expected))
            or _close(abs(cn), expected)
        ):
            arith_ok = True

    # Fallback: claim value itself is a direct lookup (derived_but_lookup_ok path)
    lookup_fallback = audit_lookup(claim, cells, text_nums, table_scale)

    if arith_ok and not wrong_cell and all(b.get("ok") for b in binds) and len(op_vals) >= 1:
        return {
            "human_ok": True,
            "verdict": "true_supported",
            "reason": "formula_ok_operands_ok",
            "formula": formula,
            "operand_binds": binds,
            "expected": expected,
        }

    if arith_ok and wrong_cell:
        return {
            "human_ok": False,
            "verdict": "false_pass",
            "reason": "arith_ok_but_wrong_operand_cells",
            "formula": formula,
            "operand_binds": binds,
            "expected": expected,
        }

    if arith_ok and not all(b.get("ok") for b in binds):
        # operands partially unresolved but numbers in operand strings compute correctly
        if all(b.get("parsed") is not None for b in binds):
            return {
                "human_ok": True,
                "verdict": "true_supported",
                "reason": "formula_ok_operands_from_literal",
                "formula": formula,
                "operand_binds": binds,
                "expected": expected,
                "note": "some operands not bound to table/text cell",
            }

    if not arith_ok and lookup_fallback.get("human_ok"):
        # Verifier may have used derived_but_lookup_ok — claim number exists but formula wrong
        return {
            "human_ok": False,
            "verdict": "false_pass",
            "reason": "formula_fail_but_lookup_value_exists",
            "formula": formula,
            "operand_binds": binds,
            "expected": expected,
            "lookup_fallback": lookup_fallback,
        }

    if not arith_ok:
        return {
            "human_ok": False,
            "verdict": "false_pass",
            "reason": "formula_mismatch_or_unresolved",
            "formula": formula,
            "operand_binds": binds,
            "expected": expected,
        }

    return {
        "human_ok": True,
        "verdict": "true_supported",
        "reason": "formula_ok",
        "formula": formula,
        "operand_binds": binds,
        "expected": expected,
    }


def main():
    v2 = json.loads(V2.read_text())
    samples = {ex["id"]: ex for ex in json.loads(SAMPLE10.read_text())}

    pool = []
    for si, row in enumerate(v2["rows"]):
        claims = row["conditions"]["C1"]["claims"]
        for ci, c in enumerate(claims):
            if c.get("label") != "supported":
                continue
            pool.append(
                {
                    "sample_i": si,
                    "claim_i": ci,
                    "id": row["id"],
                    "claim_type": (c.get("claim_type") or "lookup").lower(),
                    "claim": c,
                    "commentary": row["conditions"]["C1"].get("commentary", ""),
                }
            )

    rng = random.Random(SEED)
    order = list(range(len(pool)))
    rng.shuffle(order)
    picked = [pool[i] for i in order[:N]]

    results = []
    for p in picked:
        ex = samples[p["id"]]
        table = ex.get("table") or ex.get("table_ori")
        cells = flatten_table_numbers(table)
        table_scale = _table_header_scale(table)
        text_nums = _nums_in_text(texts_join(ex.get("pre_text"), ex.get("post_text")))
        # also allow numbers from generated commentary? NO — ground truth is source table/text only

        c = p["claim"]
        if p["claim_type"] == "derived":
            audit = audit_derived(c, cells, text_nums, table_scale)
        else:
            audit = audit_lookup(c, cells, text_nums, table_scale)

        results.append(
            {
                "id": p["id"],
                "sample_i": p["sample_i"],
                "claim_i": p["claim_i"],
                "claim_type": p["claim_type"],
                "claim_text": c.get("claim_text"),
                "value": c.get("value"),
                "unit": c.get("unit"),
                "scale": c.get("scale"),
                "period": c.get("period"),
                "line_item": c.get("line_item"),
                "operation": c.get("operation"),
                "operands": c.get("operands"),
                "verifier": c.get("verify"),
                "table_scale": table_scale,
                "audit": audit,
            }
        )

    # Summaries
    false_passes = [r for r in results if r["audit"]["verdict"] == "false_pass"]
    by_type = Counter(r["claim_type"] for r in results)
    fp_by_type = Counter(r["claim_type"] for r in false_passes)
    reason_c = Counter(r["audit"]["reason"] for r in false_passes)

    summary = {
        "pool_supported": len(pool),
        "pool_by_type": dict(Counter(p["claim_type"] for p in pool)),
        "sampled": len(results),
        "sampled_by_type": dict(by_type),
        "seed": SEED,
        "false_pass_n": len(false_passes),
        "false_pass_rate": len(false_passes) / len(results),
        "false_pass_by_type": {
            t: {
                "n_fp": fp_by_type.get(t, 0),
                "n": by_type[t],
                "rate": fp_by_type.get(t, 0) / by_type[t] if by_type[t] else 0,
            }
            for t in sorted(by_type)
        },
        "false_pass_reasons": dict(reason_c),
        "existing_false_error_rate_pct": FALSE_ERROR_RATE,
    }

    OUT_JSON.write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False))
    print(json.dumps(summary, indent=2))
    print("--- FALSE PASSES ---")
    for r in false_passes:
        print(
            f"[{r['claim_type']}] {r['id']} :: {r['claim_text']!r}"
            f"\n  reason={r['audit']['reason']}"
            f"\n  binding/formula={r['audit'].get('binding') or r['audit'].get('formula')}"
        )


if __name__ == "__main__":
    main()

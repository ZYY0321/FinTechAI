#!/usr/bin/env python3
"""Adjudicate 100 program-error ∩ J1-supported cases (12). No judge rationale."""
from __future__ import annotations

import ast
import json
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import _parse_json_obj
from llm import chat
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
J = ROOT / "results" / "j"
SAMPLE = J / "arb100_sample.json"
OUT = J / "arb100_results.jsonl"
PROMPT = (ROOT / "prompts" / "arbiter_claim.txt").read_text()
# Must NOT be J1 judge (opus) or extractor (fable). Use gpt-6-astra.
CHANNEL = "gpt"
MODEL = "gpt-6-astra/azure_L/qwb"
WORKERS = int(os.environ.get("ARB_WORKERS", "8"))


def _fill(tmpl: str, **kw) -> str:
    out = tmpl
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else str(v))
    return out


def safe_calc(expr: str) -> str:
    expr = (expr or "").strip()
    if not expr or len(expr) > 120:
        return "ERROR"
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return "ERROR"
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
        return "ERROR"
    try:
        return str(eval(compile(tree, "<c>", "eval"), {"__builtins__": {}}, {}))
    except Exception:
        return "ERROR"


def local_python_note(claim: dict) -> str:
    """Try computing from operands if present."""
    ops = claim.get("operands") or []
    nums = []
    for op in ops:
        if isinstance(op, dict):
            v = op.get("value")
        else:
            v = op
        try:
            s = str(v).replace(",", "").replace("$", "").replace("%", "").strip()
            nums.append(float(s))
        except Exception:
            continue
    notes = []
    if len(nums) >= 2:
        a, b = nums[0], nums[1]
        notes.append(f"op0-op1={a-b}")
        if b:
            notes.append(f"(op0-op1)/op1*100={(a-b)/b*100}")
        if a:
            notes.append(f"(op0-op1)/op0*100={(a-b)/a*100}")
        notes.append(f"op0/op1={a/b if b else 'nan'}")
    val = claim.get("value")
    notes.append(f"stated_value={val}")
    return "; ".join(notes)


def load_done() -> set[str]:
    done = set()
    if not OUT.exists():
        return done
    for line in OUT.read_text().splitlines():
        if not line.strip():
            continue
        try:
            done.add(json.loads(line)["uid"])
        except Exception:
            pass
    return done


def adjudicate(item: dict) -> dict:
    sid = item["id"]
    ex = DATA.get(sid) or {}
    table = ex.get("table") or ex.get("table_ori")
    # FULL table — do not truncate (12 concern)
    table_md = table_to_markdown(table) if table is not None else item.get("table_md") or ""
    claim = item.get("claim") or {}
    verify = claim.get("verify") or {}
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
    py_note = local_python_note(claim)
    prompt = _fill(
        PROMPT,
        claim_json=json.dumps(claim_json, ensure_ascii=False),
        program_label=str(item.get("program_label")),
        verify_json=json.dumps(verify, ensure_ascii=False)[:2000],
        commentary=(item.get("commentary") or "")[:4000],
        table_md=table_md,  # full
        pre_text=str(item.get("pre_text") or "")[:3000],
        post_text=str(item.get("post_text") or "")[:3000],
    )
    prompt += f"\n\nLocal python operand scratchpad (may be incomplete): {py_note}\n"
    raw = chat(
        [{"role": "user", "content": prompt}],
        channel=CHANNEL,
        model=MODEL,
        temperature=0.0,
        max_tokens=1200,
    )
    try:
        obj = _parse_json_obj(raw)
    except Exception:
        obj = {"who": "unverifiable", "parse_error": True}
    who = obj.get("who")
    if who not in {"program_right", "judge_right", "both_wrong", "unverifiable"}:
        who = "unverifiable"
    # optional: if arbiter gave formula, eval it
    formula = obj.get("formula")
    formula_val = safe_calc(formula) if formula else None
    return {
        "uid": item["uid"],
        "id": sid,
        "writer": item.get("writer"),
        "claim_type": item.get("claim_type"),
        "program_label": item.get("program_label"),
        "claim_text": (claim.get("claim_text") or "")[:300],
        "value": claim.get("value"),
        "who": who,
        "formula": formula,
        "formula_eval": formula_val,
        "key_cells": obj.get("key_cells"),
        "rationale": (obj.get("rationale") or "")[:500],
        "table_chars": len(table_md),
        "j1_materials_note": "J1 used table_md[:6000] and commentary[:2500]; arbiter used FULL table",
    }


def main():
    sample = json.loads(SAMPLE.read_text())
    items = sample["items"]
    done = load_done()
    pending = [x for x in items if x["uid"] not in done]
    print(f"arb100 pending={len(pending)}/{len(items)} workers={WORKERS}", flush=True)
    lock = threading.Lock()

    def _one(it: dict) -> None:
        try:
            row = adjudicate(it)
        except Exception as e:  # noqa: BLE001
            row = {"uid": it["uid"], "who": "unverifiable", "error": str(e), "traceback": traceback.format_exc()[-400:]}
        with lock:
            with OUT.open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_one, it) for it in pending]
        n = 0
        for f in as_completed(futs):
            f.result()
            n += 1
            if n % 10 == 0 or n == len(pending):
                print(f"  arb {n}/{len(pending)}", flush=True)
    print("DONE arb100", flush=True)


if __name__ == "__main__":
    main()

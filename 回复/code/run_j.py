#!/usr/bin/env python3
"""J1/J2/J3 judge experiment on C1 claims (astra+sol). 11: don't wait for opus."""
from __future__ import annotations

import ast
import json
import os
import random
import re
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
OUT = ROOT / "results" / "j"
OUT.mkdir(parents=True, exist_ok=True)
P1A = ROOT / "results" / "p1a"

PROMPT_J1 = (ROOT / "prompts" / "j1_claim.txt").read_text()
PROMPT_J2 = (ROOT / "prompts" / "j2_para.txt").read_text()
PROMPT_J3 = (ROOT / "prompts" / "j3_claim.txt").read_text()

ERROR_LABELS = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
CLEAR_LABELS = ERROR_LABELS | {"supported"}

JUDGES = [
    {"name": "opus-5-5", "channel": "fableo", "model": "claude-opus-5-5/anthropic_L/sfo"},
    {"name": "gpt-6-sol", "channel": "gpt", "model": "gpt-6-sol/azure_L/qwb"},
]

WORKERS = int(os.environ.get("J_WORKERS", "10"))
SEED = 42


def _fill(tmpl: str, **kw) -> str:
    out = tmpl
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else str(v))
    return out


def safe_calc(expr: str) -> str:
    """Evaluate a simple arithmetic expression; reject anything else."""
    expr = (expr or "").strip()
    if not expr or len(expr) > 120:
        return "ERROR: empty/too long"
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        return f"ERROR: {e}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.Load)):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            continue
        if hasattr(ast, "Num") and isinstance(node, ast.Num):  # type: ignore[attr-defined]
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            continue
        if isinstance(node, (ast.UAdd, ast.USub, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)):
            continue
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)
        ):
            continue
        return f"ERROR: disallowed syntax ({type(node).__name__})"
    try:
        val = eval(compile(tree, "<calc>", "eval"), {"__builtins__": {}}, {})
        return str(val)
    except Exception as e:  # noqa: BLE001
        return f"ERROR: {e}"


def load_done(path: Path) -> set[str]:
    done = set()
    if not path.exists():
        return done
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            done.add(json.loads(line)["uid"])
        except Exception:  # noqa: BLE001
            pass
    return done


def append_row(path: Path, row: dict, lock: threading.Lock) -> None:
    with lock:
        with path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_claim_pool() -> list[dict]:
    """Stratified pool from astra+sol C1 claims (exclude abstention)."""
    random.seed(SEED)
    derived, lookup_err, lookup_sup = [], [], []
    for writer in ["gpt-6-astra", "gpt-6-sol"]:
        path = P1A / f"c1_{writer}.jsonl"
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("extract_failed") or r.get("error"):
                continue
            sid = r["id"]
            ex = DATA.get(sid) or {}
            table = ex.get("table") or ex.get("table_ori")
            for i, c in enumerate(r.get("claims") or []):
                lab = c.get("label")
                if lab not in CLEAR_LABELS:
                    continue
                if c.get("extract_failed") or c.get("extract_error"):
                    continue
                item = {
                    "uid": f"{writer}|{sid}|{i}",
                    "writer": writer,
                    "id": sid,
                    "claim_index": i,
                    "claim": c,
                    "claim_type": c.get("claim_type") or "lookup",
                    "program_label": lab,
                    "program_is_error": lab in ERROR_LABELS,
                    "commentary": r.get("commentary") or "",
                    "table_md": table_to_markdown(table) if table is not None else "",
                    "pre_text": "\n".join(ex.get("pre_text") or [])
                    if isinstance(ex.get("pre_text"), list)
                    else (ex.get("pre_text") or ""),
                    "post_text": "\n".join(ex.get("post_text") or [])
                    if isinstance(ex.get("post_text"), list)
                    else (ex.get("post_text") or ""),
                }
                ct = item["claim_type"]
                if ct == "derived":
                    derived.append(item)
                elif item["program_is_error"]:
                    lookup_err.append(item)
                else:
                    lookup_sup.append(item)
    random.shuffle(lookup_err)
    random.shuffle(lookup_sup)
    # all derived + capped lookup for tractability
    lookup = lookup_err[:400] + lookup_sup[:400]
    pool = derived + lookup
    random.shuffle(pool)
    meta = {
        "n_derived": len(derived),
        "n_lookup_err_kept": min(400, len(lookup_err)),
        "n_lookup_sup_kept": min(400, len(lookup_sup)),
        "n_total": len(pool),
        "n_lookup_err_avail": len(lookup_err),
        "n_lookup_sup_avail": len(lookup_sup),
    }
    (OUT / "claim_pool_meta.json").write_text(json.dumps(meta, indent=2))
    (OUT / "claim_pool.jsonl").write_text(
        "".join(json.dumps({k: v for k, v in x.items() if k != "claim"}, ensure_ascii=False) + "\n" for x in pool)
    )
    # keep full claims in a denser file
    (OUT / "claim_pool_full.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in pool)
    )
    print("claim pool", meta, flush=True)
    return pool


def build_para_pool() -> list[dict]:
    """All astra+sol paragraphs for J2."""
    out = []
    for writer in ["gpt-6-astra", "gpt-6-sol"]:
        path = P1A / f"c1_{writer}.jsonl"
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("extract_failed") or r.get("error"):
                continue
            sid = r["id"]
            ex = DATA.get(sid) or {}
            table = ex.get("table") or ex.get("table_ori")
            claims = [
                c
                for c in (r.get("claims") or [])
                if c.get("label") in CLEAR_LABELS and not c.get("extract_failed")
            ]
            out.append(
                {
                    "uid": f"{writer}|{sid}",
                    "writer": writer,
                    "id": sid,
                    "commentary": r.get("commentary") or "",
                    "table_md": table_to_markdown(table) if table is not None else "",
                    "pre_text": "\n".join(ex.get("pre_text") or [])
                    if isinstance(ex.get("pre_text"), list)
                    else (ex.get("pre_text") or ""),
                    "post_text": "\n".join(ex.get("post_text") or [])
                    if isinstance(ex.get("post_text"), list)
                    else (ex.get("post_text") or ""),
                    "program_error_claims": [
                        c for c in claims if c.get("label") in ERROR_LABELS
                    ],
                    "program_para_has_error": bool(r.get("para_has_error")),
                    "claims": claims,
                }
            )
    print(f"para pool n={len(out)}", flush=True)
    return out


def judge_j1(item: dict, judge: dict) -> dict:
    claim = {k: item["claim"].get(k) for k in (
        "claim_text", "value", "unit", "scale", "period", "line_item",
        "claim_type", "operation", "operands",
    )}
    prompt = _fill(
        PROMPT_J1,
        claim_json=json.dumps(claim, ensure_ascii=False),
        commentary=item["commentary"][:2500],
        table_md=item["table_md"][:6000],
        pre_text=str(item["pre_text"])[:1500],
        post_text=str(item["post_text"])[:1500],
    )
    raw = chat(
        [{"role": "user", "content": prompt}],
        channel=judge["channel"],
        model=judge["model"],
        temperature=0.0,
        max_tokens=800,
    )
    try:
        obj = _parse_json_obj(raw)
    except Exception:  # noqa: BLE001
        obj = {"verdict": "not_supported", "error_type": "unsupported", "parse_error": True}
    return {
        "uid": item["uid"],
        "arm": "J1",
        "judge": judge["name"],
        "writer": item["writer"],
        "id": item["id"],
        "claim_type": item["claim_type"],
        "program_label": item["program_label"],
        "program_is_error": item["program_is_error"],
        "verdict": obj.get("verdict"),
        "error_type": obj.get("error_type"),
        "rationale": (obj.get("rationale") or "")[:400],
        "raw_head": raw[:300],
    }


def judge_j3(item: dict, judge: dict) -> dict:
    claim = {k: item["claim"].get(k) for k in (
        "claim_text", "value", "unit", "scale", "period", "line_item",
        "claim_type", "operation", "operands",
    )}
    calc_results: list[dict] = []
    calc_block = (
        "(no calculator results yet — put up to 4 Python arithmetic expressions in "
        "calc_requests; you may leave verdict null on the first pass)"
    )
    obj: dict = {}
    raw = ""
    for round_i in range(2):
        prompt = _fill(
            PROMPT_J3,
            claim_json=json.dumps(claim, ensure_ascii=False),
            commentary=item["commentary"][:2500],
            table_md=item["table_md"][:6000],
            pre_text=str(item["pre_text"])[:1500],
            post_text=str(item["post_text"])[:1500],
            calc_results_block=calc_block,
        )
        raw = chat(
            [{"role": "user", "content": prompt}],
            channel=judge["channel"],
            model=judge["model"],
            temperature=0.0,
            max_tokens=1000,
        )
        try:
            obj = _parse_json_obj(raw)
        except Exception:  # noqa: BLE001
            obj = {"verdict": "not_supported", "error_type": "unsupported", "parse_error": True}
            break
        reqs = obj.get("calc_requests") or []
        if not isinstance(reqs, list):
            reqs = []
        reqs = [str(x) for x in reqs][:4]
        if round_i == 0 and reqs and not calc_results:
            for expr in reqs:
                calc_results.append({"expr": expr, "result": safe_calc(expr)})
            calc_block = (
                "Calculator results (use these; now give a final verdict):\n"
                + "\n".join(f"- {c['expr']} => {c['result']}" for c in calc_results)
            )
            continue
        break
    return {
        "uid": item["uid"],
        "arm": "J3",
        "judge": judge["name"],
        "writer": item["writer"],
        "id": item["id"],
        "claim_type": item["claim_type"],
        "program_label": item["program_label"],
        "program_is_error": item["program_is_error"],
        "verdict": obj.get("verdict"),
        "error_type": obj.get("error_type"),
        "rationale": (obj.get("rationale") or "")[:400],
        "calc_results": calc_results,
        "raw_head": raw[:300],
    }


def _num_close(a, b) -> bool:
    try:
        fa, fb = float(str(a).replace(",", "").replace("%", "")), float(
            str(b).replace(",", "").replace("%", "")
        )
    except Exception:  # noqa: BLE001
        return str(a).strip() == str(b).strip()
    scale = max(abs(fa), abs(fb), 1.0)
    return abs(fa - fb) / scale <= 0.01 or abs(fa - fb) < 1e-6


def judge_j2(item: dict, judge: dict) -> dict:
    prompt = _fill(
        PROMPT_J2,
        commentary=item["commentary"][:3000],
        table_md=item["table_md"][:6000],
        pre_text=str(item["pre_text"])[:1500],
        post_text=str(item["post_text"])[:1500],
    )
    raw = chat(
        [{"role": "user", "content": prompt}],
        channel=judge["channel"],
        model=judge["model"],
        temperature=0.0,
        max_tokens=1500,
    )
    try:
        obj = _parse_json_obj(raw)
        bad = obj.get("bad_numbers") or []
        if not isinstance(bad, list):
            bad = []
    except Exception:  # noqa: BLE001
        bad = []
        obj = {"parse_error": True}
    # map bad numbers back to program error claims
    prog_err = item["program_error_claims"]
    matched = 0
    for b in bad:
        bv = b.get("value")
        bt = str(b.get("text_span") or "")
        for c in prog_err:
            if _num_close(bv, c.get("value")) or (
                bt and bt[:20] in (c.get("claim_text") or "")
            ):
                matched += 1
                break
    return {
        "uid": item["uid"],
        "arm": "J2",
        "judge": judge["name"],
        "writer": item["writer"],
        "id": item["id"],
        "program_para_has_error": item["program_para_has_error"],
        "n_program_errors": len(prog_err),
        "n_judge_bad": len(bad),
        "n_matched_program_errors": matched,
        "judge_says_error": len(bad) > 0,
        "bad_numbers": bad[:20],
        "raw_head": raw[:300],
    }


def run_claim_arm(arm: str, pool: list[dict], workers: int) -> None:
    for judge in JUDGES:
        path = OUT / f"{arm}_{judge['name']}.jsonl"
        done = load_done(path)
        pending = [x for x in pool if x["uid"] not in done]
        print(f"=== {arm} {judge['name']} pending={len(pending)}/{len(pool)} ===", flush=True)
        if not pending:
            continue
        lock = threading.Lock()
        fn = judge_j1 if arm == "J1" else judge_j3

        def _one(item: dict) -> None:
            try:
                row = fn(item, judge)
            except Exception as e:  # noqa: BLE001
                row = {
                    "uid": item["uid"],
                    "arm": arm,
                    "judge": judge["name"],
                    "error": str(e),
                    "traceback": traceback.format_exc()[-500:],
                }
            append_row(path, row, lock)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_one, it) for it in pending]
            done_n = 0
            for f in as_completed(futs):
                f.result()
                done_n += 1
                if done_n % 25 == 0 or done_n == len(pending):
                    print(f"  [{arm}/{judge['name']}] {done_n}/{len(pending)}", flush=True)


def run_para_arm(pool: list[dict], workers: int) -> None:
    for judge in JUDGES:
        path = OUT / f"J2_{judge['name']}.jsonl"
        done = load_done(path)
        pending = [x for x in pool if x["uid"] not in done]
        print(f"=== J2 {judge['name']} pending={len(pending)}/{len(pool)} ===", flush=True)
        if not pending:
            continue
        lock = threading.Lock()

        def _one(item: dict) -> None:
            try:
                row = judge_j2(item, judge)
            except Exception as e:  # noqa: BLE001
                row = {
                    "uid": item["uid"],
                    "arm": "J2",
                    "judge": judge["name"],
                    "error": str(e),
                }
            append_row(path, row, lock)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_one, it) for it in pending]
            done_n = 0
            for f in as_completed(futs):
                f.result()
                done_n += 1
                if done_n % 20 == 0 or done_n == len(pending):
                    print(f"  [J2/{judge['name']}] {done_n}/{len(pending)}", flush=True)


def main():
    workers = max(6, min(12, WORKERS))
    meta = {
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        "judges": JUDGES,
        "writers": ["gpt-6-astra", "gpt-6-sol"],
        "extractor": "claude-fable-5-2 (from P1a)",
        "note": "judges ≠ extractor; 11 start J without waiting for opus",
        "workers": workers,
    }
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2))
    claims = build_claim_pool()
    paras = build_para_pool()
    # J1 and J3 on claims; J2 on paras — run J1 first then J3 then J2
    run_claim_arm("J1", claims, workers)
    run_claim_arm("J3", claims, workers)
    run_para_arm(paras, workers)
    meta["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2))
    print("DONE J generation", flush=True)


if __name__ == "__main__":
    main()

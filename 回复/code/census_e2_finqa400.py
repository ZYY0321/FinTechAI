#!/usr/bin/env python3
"""E2 FinQA400: adjudicate all V-tool hard flags (174) with gpt-6-sol (same protocol as 20).

Since v2a and gated-v2b are subsets of V-tool hard flags, adjudicating all V-tool hard flags
gives exact confirmed counts & precision for V-tool, +v2a, and +v2b (gated) on held-out FinQA400.
"""
from __future__ import annotations

import json
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import _parse_json_obj
from llm import chat
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample400_seed43.json").read_text())}
SRC = ROOT / "results" / "e2" / "finqa400"
OUT = SRC / "census"
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = (ROOT / "prompts" / "vtool_hard_census.txt").read_text()
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
WORKERS = int(os.environ.get("VTOOL_WORKERS", "12"))
MODEL = "gpt-6-sol/azure_L/qwb"


def collect() -> list[dict]:
    items = []
    for writer in ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]:
        path = SRC / f"c1_{writer}_verify3.jsonl"
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("extract_failed") or r.get("error"):
                continue
            for i, c in enumerate(r.get("claims") or []):
                lv = c.get("label_vtool")
                if lv not in ERROR:
                    continue
                claim = {
                    k: v
                    for k, v in c.items()
                    if k not in {"label", "verify", "verify_vtool", "verify_v2b", "label_vtool", "label_v2a", "label_v2b"}
                }
                items.append(
                    {
                        "uid": f"{writer}|{r['id']}|{i}",
                        "writer": writer,
                        "id": r["id"],
                        "claim_index": i,
                        "answer_correct": bool(r.get("answer_correct")),
                        "label_vtool": lv,
                        "label_v2a": c.get("label_v2a"),
                        "label_v2b": c.get("label_v2b"),
                        "claim_type": (c.get("claim_type") or "lookup").lower(),
                        "claim": claim,
                        "commentary": r.get("commentary") or "",
                        "claim_text": (c.get("claim_text") or "")[:400],
                    }
                )
    (OUT / "sample.json").write_text(json.dumps(items, ensure_ascii=False, indent=2))
    print(f"E2 finqa400 hard pool n={len(items)} labels={Counter(x['label_vtool'] for x in items)}", flush=True)
    return items


def adjudicate(item: dict) -> dict:
    ex = DATA.get(item["id"]) or {}
    table = ex.get("table") or ex.get("table_ori")
    table_md = table_to_markdown(table) if table is not None else ""
    claim = item["claim"]
    user = (
        PROMPT
        + "\n\n## Claim\n"
        + json.dumps(
            {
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
                    "source",
                )
            },
            ensure_ascii=False,
        )
        + "\n\n## Commentary excerpt\n"
        + (item.get("commentary") or "")[:3500]
        + "\n\n## Table\n"
        + table_md
        + "\n\n## pre_text\n"
        + (
            "\n".join(ex.get("pre_text") or [])
            if isinstance(ex.get("pre_text"), list)
            else str(ex.get("pre_text") or "")
        )[:3000]
        + "\n\n## post_text\n"
        + (
            "\n".join(ex.get("post_text") or [])
            if isinstance(ex.get("post_text"), list)
            else str(ex.get("post_text") or "")
        )[:3000]
    )
    raw = chat(
        [{"role": "user", "content": user}],
        channel="gpt",
        model=MODEL,
        temperature=0.0,
        max_tokens=900,
    )
    try:
        obj = _parse_json_obj(raw)
    except Exception:
        obj = {"who": "unverifiable", "parse_error": True}
    who = (obj.get("who") or "").strip()
    if who not in {"program_right", "claim_ok", "unverifiable"}:
        who = "unverifiable"
    return {
        "uid": item["uid"],
        "writer": item["writer"],
        "id": item["id"],
        "answer_correct": item["answer_correct"],
        "label_vtool": item["label_vtool"],
        "label_v2a": item["label_v2a"],
        "label_v2b": item["label_v2b"],
        "claim_type": item["claim_type"],
        "claim_text": item["claim_text"],
        "who": who,
        "error_type": obj.get("error_type"),
        "formula": obj.get("formula"),
        "rationale": obj.get("rationale"),
    }


def main() -> None:
    items = collect()
    path = OUT / "results.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                try:
                    done.add(json.loads(line)["uid"])
                except Exception:
                    pass
    pending = [x for x in items if x["uid"] not in done]
    print(f"pending={len(pending)}/{len(items)} workers={WORKERS}", flush=True)
    lock = threading.Lock()
    finished = {"n": 0}

    def _one(it: dict) -> dict:
        row = adjudicate(it)
        with lock:
            with path.open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            finished["n"] += 1
            n = finished["n"]
            if n % 15 == 0 or n == len(pending):
                print(f"  census {n}/{len(pending)} {it['uid']} who={row['who']}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(_one, it) for it in pending]
        for fut in as_completed(futs):
            fut.result()

    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    by = {r["uid"]: r for r in rows}
    rows = [by[it["uid"]] for it in items if it["uid"] in by]

    def stats(subset: list[dict]) -> dict:
        n = len(subset)
        tp = sum(1 for r in subset if r["who"] == "program_right")
        arith = [r for r in subset if r["label_vtool"] == "arith_error"]
        arith_tp = sum(1 for r in arith if r["who"] == "program_right")
        return {
            "n_flags": n,
            "confirmed": tp,
            "precision": tp / n if n else None,
            "arith_flags": len(arith),
            "arith_confirmed": arith_tp,
            "arith_precision": arith_tp / len(arith) if arith else None,
        }

    summary = {
        "n_pool": len(rows),
        "vtool": stats(rows),
        "v2a": stats([r for r in rows if r["label_v2a"] in ERROR]),
        "v2b_gated": stats([r for r in rows if r["label_v2b"] in ERROR]),
        "who_counts": dict(Counter(r["who"] for r in rows)),
        "by_writer_confirmed": dict(Counter(r["writer"] for r in rows if r["who"] == "program_right")),
        "rows": rows,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("SUMMARY", json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2), flush=True)


if __name__ == "__main__":
    main()

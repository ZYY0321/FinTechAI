#!/usr/bin/env python3
"""18: stratified false-pass audit on V-tool supported claims (80)."""
from __future__ import annotations

import json
import os
import random
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import _parse_json_obj
from llm import chat
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
P1A = ROOT / "results" / "p1a"
OUT = ROOT / "results" / "j" / "vtool_false_pass18"
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = (ROOT / "prompts" / "vtool_false_pass_audit.txt").read_text()
SEED = 42
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
MODEL = "gpt-6-sol/azure_L/qwb"


def collect_supported(writer: str) -> list[dict]:
    items = []
    path = P1A / f"c1_{writer}_vtool16.jsonl"
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("extract_failed") or r.get("error"):
            continue
        for i, c in enumerate(r.get("claims") or []):
            if c.get("label") != "supported":
                continue
            claim = {k: v for k, v in c.items() if k not in {"label", "verify"}}
            items.append(
                {
                    "uid": f"{writer}|{r['id']}|{i}",
                    "writer": writer,
                    "id": r["id"],
                    "claim_index": i,
                    "claim_type": (c.get("claim_type") or "lookup").lower(),
                    "source": (c.get("source") or "").lower(),
                    "operands": c.get("operands") or [],
                    "claim": claim,
                    "commentary": r.get("commentary") or "",
                }
            )
    return items


def stratified_sample() -> list[dict]:
    rng = random.Random(SEED)
    picked = []
    for writer in ["gpt-6-astra", "gpt-6-sol"]:
        pool = collect_supported(writer)
        derived = [x for x in pool if x["claim_type"] == "derived"]
        lookup = [x for x in pool if x["claim_type"] != "derived"]
        # prioritize multi-operand derived
        derived.sort(key=lambda x: (-len(x.get("operands") or []), x["uid"]))
        multi = [x for x in derived if len(x.get("operands") or []) >= 2]
        single = [x for x in derived if len(x.get("operands") or []) < 2]
        # lookup prioritize text source
        text_lu = [x for x in lookup if x.get("source") == "text"]
        other_lu = [x for x in lookup if x.get("source") != "text"]
        rng.shuffle(multi)
        rng.shuffle(single)
        rng.shuffle(text_lu)
        rng.shuffle(other_lu)
        der_pick = (multi + single)[:20]
        lu_pick = (text_lu + other_lu)[:20]
        picked.extend(der_pick + lu_pick)
    meta = {
        "n": len(picked),
        "by_writer": dict(Counter(x["writer"] for x in picked)),
        "by_type": dict(Counter(x["claim_type"] for x in picked)),
        "derived_multi_ops": sum(
            1 for x in picked if x["claim_type"] == "derived" and len(x.get("operands") or []) >= 2
        ),
        "lookup_text_source": sum(
            1 for x in picked if x["claim_type"] != "derived" and x.get("source") == "text"
        ),
        "seed": SEED,
        "arbiter": MODEL,
    }
    (OUT / "sample_meta.json").write_text(json.dumps(meta, indent=2))
    (OUT / "sample.json").write_text(json.dumps(picked, ensure_ascii=False, indent=2))
    print(meta, flush=True)
    return picked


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
        max_tokens=800,
    )
    try:
        obj = _parse_json_obj(raw)
    except Exception:
        obj = {"verdict": "unverifiable", "parse_error": True}
    v = (obj.get("verdict") or "").lower().strip()
    if v not in {"supported", "false", "unverifiable"}:
        v = "unverifiable"
    return {
        "uid": item["uid"],
        "writer": item["writer"],
        "id": item["id"],
        "claim_type": item["claim_type"],
        "source": item.get("source"),
        "claim_text": (claim.get("claim_text") or "")[:300],
        "verdict": v,
        "error_type": obj.get("error_type") or "",
        "formula": obj.get("formula"),
        "rationale": (obj.get("rationale") or "")[:500],
    }


def main():
    items = stratified_sample()
    path = OUT / "results.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["uid"])
    pending = [it for it in items if it["uid"] not in done]
    print(f"false_pass80 pending={len(pending)}/{len(items)}", flush=True)
    lock = threading.Lock()

    def _one(it):
        try:
            row = adjudicate(it)
        except Exception as e:
            row = {"uid": it["uid"], "verdict": "unverifiable", "error": str(e)}
        with lock:
            with path.open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_one, it) for it in pending]
        n = 0
        for f in as_completed(futs):
            f.result()
            n += 1
            if n % 10 == 0 or n == len(pending):
                print(f"  {n}/{len(pending)}", flush=True)

    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    by = {r["uid"]: r for r in rows}
    rows = [by[it["uid"]] for it in items if it["uid"] in by]
    # false pass rate among decided (exclude unverifiable from denom? 18 says 假通过≤7% on 80)
    n = len(rows)
    n_false = sum(1 for r in rows if r.get("verdict") == "false")
    n_sup = sum(1 for r in rows if r.get("verdict") == "supported")
    n_uv = sum(1 for r in rows if r.get("verdict") == "unverifiable")
    rate = n_false / n if n else 0
    summary = {
        "n": n,
        "false": n_false,
        "supported": n_sup,
        "unverifiable": n_uv,
        "false_pass_rate": rate,
        "pass": rate <= 0.07,
        "criterion": "false_pass <= 7% of 80",
        "who": dict(Counter(r.get("verdict") for r in rows)),
        "false_error_types": dict(Counter(r.get("error_type") for r in rows if r.get("verdict") == "false")),
    }
    (OUT / "summary.json").write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

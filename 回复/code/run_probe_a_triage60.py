#!/usr/bin/env python3
"""16: triage 60 Probe-A V-tool-supported claims into 3 categories (gpt-6-sol)."""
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
PROBE = ROOT / "results" / "j" / "probe_a"
OUT = ROOT / "results" / "j" / "probe_a_triage60"
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = (ROOT / "prompts" / "probe_a_triage.txt").read_text()
SEED = 42
N = 60
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
MODEL = "gpt-6-sol/azure_L/qwb"


def sample_items() -> list[dict]:
    sample = {x["uid"]: x for x in json.loads((PROBE / "sample.json").read_text())}
    supported = []
    for line in (PROBE / "results.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("vtool_label") != "supported":
            continue
        base = sample.get(r["uid"]) or {}
        supported.append({**base, **{k: r[k] for k in r if k not in base}})
    rng = random.Random(SEED)
    rng.shuffle(supported)
    items = supported[:N]
    meta = {
        "n_supported_pool": len(supported),
        "n_sampled": len(items),
        "seed": SEED,
        "arbiter": MODEL,
    }
    (OUT / "sample_meta.json").write_text(json.dumps(meta, indent=2))
    (OUT / "sample.json").write_text(json.dumps(items, ensure_ascii=False, indent=2))
    print(meta, flush=True)
    return items


def adjudicate(item: dict) -> dict:
    ex = DATA.get(item["id"]) or {}
    qa = ex.get("qa") or {}
    table = ex.get("table") or ex.get("table_ori")
    table_md = table_to_markdown(table) if table is not None else ""
    claim = item.get("claim") or {}
    user = (
        PROMPT
        + "\n\n## FinQA question\n"
        + str(qa.get("question") or "")
        + "\n\n## FinQA gold answer\n"
        + str(qa.get("answer") or "")
        + f"\nexe_ans={qa.get('exe_ans')}"
        + "\n\n## Model answer guess (wrong)\n"
        + str(item.get("guess"))
        + "\n\n## Claim JSON\n"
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
                )
            },
            ensure_ascii=False,
        )
        + "\n\n## Commentary excerpt\n"
        + (item.get("commentary") or "")[:4000]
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
        obj = {"category": 3, "label": "unverifiable", "parse_error": True}
    cat = obj.get("category")
    label = (obj.get("label") or "").strip()
    mapping = {
        1: "off_question_but_true",
        2: "claim_false",
        3: "unverifiable",
        "1": "off_question_but_true",
        "2": "claim_false",
        "3": "unverifiable",
    }
    if cat in mapping:
        label = mapping[cat]
        cat = int(cat) if str(cat).isdigit() else {"off_question_but_true": 1, "claim_false": 2, "unverifiable": 3}.get(label, 3)
    elif label in {"off_question_but_true", "claim_false", "unverifiable"}:
        cat = {"off_question_but_true": 1, "claim_false": 2, "unverifiable": 3}[label]
    else:
        cat, label = 3, "unverifiable"
    return {
        "uid": item["uid"],
        "writer": item.get("writer"),
        "id": item["id"],
        "claim_type": item.get("claim_type"),
        "guess": item.get("guess"),
        "gold": item.get("gold"),
        "claim_text": (claim.get("claim_text") or "")[:300],
        "category": cat,
        "label": label,
        "answered_quantity": (obj.get("answered_quantity") or "")[:300],
        "asked_quantity": (obj.get("asked_quantity") or "")[:300],
        "where_wrong": (obj.get("where_wrong") or "")[:400],
        "rationale": (obj.get("rationale") or "")[:500],
    }


def main():
    items = sample_items()
    path = OUT / "results.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["uid"])
    pending = [it for it in items if it["uid"] not in done]
    print(f"triage60 pending={len(pending)}/{len(items)}", flush=True)
    lock = threading.Lock()

    def _one(it):
        try:
            row = adjudicate(it)
        except Exception as e:
            row = {"uid": it["uid"], "category": 3, "label": "unverifiable", "error": str(e)}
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
    # keep only sampled uids
    want = {it["uid"] for it in items}
    rows = [by[u] for u in want if u in by]
    counts = Counter(r.get("label") for r in rows)
    n = len(rows)
    c1 = counts.get("off_question_but_true", 0)
    c2 = counts.get("claim_false", 0)
    c3 = counts.get("unverifiable", 0)
    r1, r2 = (c1 / n if n else 0), (c2 / n if n else 0)
    if r1 >= 0.70:
        verdict = "RESTORE_vtool_probeA_gt_invalid"
    elif r2 >= 0.30:
        verdict = "VTOOL_DISABLED_true_false_pass"
    else:
        verdict = "BORDERLINE_use_type2_as_lower_bound"
    summary = {
        "n": n,
        "counts": dict(counts),
        "type1_rate": r1,
        "type2_rate": r2,
        "type3_rate": c3 / n if n else 0,
        "verdict": verdict,
        "criterion": "type1>=70% restore; type2>=30% disabled; else borderline on type2",
    }
    (OUT / "summary.json").write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

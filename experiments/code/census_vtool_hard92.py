#!/usr/bin/env python3
"""20: census all 92 V-tool hard errors with gpt-6-sol (no V-tool rationale)."""
from __future__ import annotations

import json
import os
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import _parse_json_obj
from llm import chat
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
P1A = ROOT / "results" / "p1a"
OUT = ROOT / "results" / "j" / "vtool_hard_census20"
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = (ROOT / "prompts" / "vtool_hard_census.txt").read_text()
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
MODEL = "gpt-6-sol/azure_L/qwb"


def collect() -> list[dict]:
    items = []
    for writer in ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]:
        for line in (P1A / f"c1_{writer}_vtool16.jsonl").read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("extract_failed") or r.get("error"):
                continue
            for i, c in enumerate(r.get("claims") or []):
                lab = c.get("label")
                if lab not in ERROR:
                    continue
                claim = {k: v for k, v in c.items() if k not in {"label", "verify"}}
                items.append(
                    {
                        "uid": f"{writer}|{r['id']}|{i}",
                        "writer": writer,
                        "id": r["id"],
                        "claim_index": i,
                        "vtool_label": lab,
                        "claim_type": (c.get("claim_type") or "lookup").lower(),
                        "claim": claim,
                        "commentary": r.get("commentary") or "",
                        "claim_text": (c.get("claim_text") or "")[:400],
                    }
                )
    (OUT / "sample.json").write_text(json.dumps(items, ensure_ascii=False, indent=2))
    print(f"hard pool n={len(items)} labels={Counter(x['vtool_label'] for x in items)}", flush=True)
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
        # tolerate aliases
        low = who.lower()
        if "right" in low or low in {"error", "false", "hard_error"}:
            who = "program_right"
        elif "ok" in low or "supported" in low or "true" in low:
            who = "claim_ok"
        else:
            who = "unverifiable"
    return {
        "uid": item["uid"],
        "writer": item["writer"],
        "id": item["id"],
        "vtool_label": item["vtool_label"],
        "claim_type": item["claim_type"],
        "claim_text": item["claim_text"],
        "who": who,
        "error_type": obj.get("error_type") or "",
        "formula": obj.get("formula"),
        "rationale": (obj.get("rationale") or "")[:500],
    }


def main():
    items = collect()
    path = OUT / "results.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["uid"])
    pending = [it for it in items if it["uid"] not in done]
    print(f"census92 pending={len(pending)}/{len(items)}", flush=True)
    lock = threading.Lock()

    def _one(it):
        try:
            row = adjudicate(it)
        except Exception as e:
            row = {"uid": it["uid"], "who": "unverifiable", "error": str(e), "vtool_label": it["vtool_label"]}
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
    n = len(rows)
    pr = sum(1 for r in rows if r.get("who") == "program_right")
    ok = sum(1 for r in rows if r.get("who") == "claim_ok")
    uv = sum(1 for r in rows if r.get("who") == "unverifiable")
    # exclude unverifiable from program_right rate? 20 says program_right proportion of 92
    rate = pr / n if n else 0
    if rate >= 0.85:
        verdict = "GT_OK_use_92"
    elif rate >= 0.60:
        verdict = "FILTER_to_confirmed_only"
    else:
        verdict = "DROP_section_b"
    by_lab = defaultdict(lambda: Counter())
    for r in rows:
        by_lab[r.get("vtool_label")][r.get("who")] += 1
    false_alarms = [r for r in rows if r.get("who") == "claim_ok"]
    summary = {
        "n": n,
        "program_right": pr,
        "claim_ok": ok,
        "unverifiable": uv,
        "program_right_rate": rate,
        "verdict": verdict,
        "by_vtool_label": {k: dict(v) for k, v in by_lab.items()},
        "false_alarm_uids": [r["uid"] for r in false_alarms],
        "arbiter": MODEL,
    }
    (OUT / "summary.json").write_text(
        json.dumps({"summary": summary, "false_alarms": false_alarms, "rows": rows}, ensure_ascii=False, indent=2)
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

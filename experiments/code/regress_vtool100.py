#!/usr/bin/env python3
"""V-tool gate1: ≥90/100 agree with arb100 (14)."""
from __future__ import annotations

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
SAMPLE = ROOT / "results" / "j" / "arb100_sample.json"
ARB = ROOT / "results" / "j" / "arb100_results.jsonl"
OUT = ROOT / "results" / "j" / "vtool100_regress.jsonl"
SUMMARY = ROOT / "results" / "j" / "vtool100_summary.json"
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))


def expected_from_arb(who: str) -> set[str]:
    # judge_right => claim OK => supported (allow unverifiable_extract as soft miss)
    if who == "judge_right":
        return {"supported"}
    if who == "program_right":
        return {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}
    if who == "unverifiable":
        return {"unverifiable_extract", "unverifiable"}
    if who == "both_wrong":
        return {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}
    return {"unverifiable_extract"}


def main():
    items = json.loads(SAMPLE.read_text())["items"]
    who = {}
    for line in ARB.read_text().splitlines():
        if line.strip():
            o = json.loads(line)
            who[o["uid"]] = o.get("who")
    done = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                o = json.loads(line)
                done[o["uid"]] = o
    pending = [it for it in items if it["uid"] not in done]
    print(f"vtool100 pending={len(pending)}/{len(items)} workers={WORKERS}", flush=True)
    lock = threading.Lock()

    def _one(it):
        ex = DATA.get(it["id"]) or {}
        claim = {k: v for k, v in (it.get("claim") or {}).items() if k not in {"label", "verify"}}
        try:
            r = vtool_verify_claim(
                claim,
                ex.get("table") or ex.get("table_ori"),
                ex.get("pre_text"),
                ex.get("post_text"),
                it.get("commentary") or "",
                channel="gpt",
                model="gpt-6-astra/azure_L/qwb",
            )
            row = {
                "uid": it["uid"],
                "arb_who": who.get(it["uid"]),
                "vtool_label": r.get("label"),
                "mode": r.get("mode"),
                "verify": {k: v for k, v in r.items() if k != "model"},
            }
        except Exception as e:
            row = {"uid": it["uid"], "arb_who": who.get(it["uid"]), "vtool_label": "error", "error": str(e)}
        with lock:
            with OUT.open("a") as f:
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

    rows = []
    for line in OUT.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    # dedupe last
    by = {r["uid"]: r for r in rows}
    rows = list(by.values())
    agree = 0
    for r in rows:
        exp = expected_from_arb(r.get("arb_who") or "")
        if r.get("vtool_label") in exp:
            agree += 1
            r["agree"] = True
        else:
            r["agree"] = False
    summary = {
        "n": len(rows),
        "agree": agree,
        "agree_rate": agree / len(rows) if rows else 0,
        "pass": agree >= 90,
        "criterion": "agree >= 90/100 with arb100",
    }
    SUMMARY.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2))
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()

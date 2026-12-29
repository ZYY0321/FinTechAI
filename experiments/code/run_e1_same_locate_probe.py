"""29: same-locate inject-300 comparison for V-tool / v2a / v2b.

One locate per sample; v2a redecides on that verify; v2b runs in the same pass.
"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import gate_v2a as v2a
from gate_v2_interpret import GATE_RULES_ID as V2B_ID
from gate_v2_interpret import v2_verify_claim
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / "experiments/results/j/probe_b"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "experiments/data/sample200.json").read_text())}
OUT = ROOT / "experiments/results/e1"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "12"))
HARD = {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}


def recall(rows: list[dict], key: str) -> dict:
    by = defaultdict(lambda: {"n": 0, "hard": 0})
    for r in rows:
        by[r["error_type"]]["n"] += 1
        if r[key] in HARD:
            by[r["error_type"]]["hard"] += 1
    by_type = {t: {"n": v["n"], "hard": v["hard"], "recall": v["hard"] / v["n"]} for t, v in sorted(by.items())}
    h = sum(1 for r in rows if r[key] in HARD)
    return {"overall": h / len(rows) if rows else None, "hard": h, "n": len(rows), "by_type": by_type}


def main() -> None:
    samples = json.loads((PROBE / "sample.json").read_text())

    def _one(s: dict) -> dict:
        claim = s["claim"]
        ex = DATA[s["id"]]
        table = ex.get("table")
        commentary = s.get("commentary") or ""
        vt = vtool_verify_claim(claim, table, ex.get("pre_text"), ex.get("post_text"), commentary)
        a = v2a.redecide_from_stored_verify(claim, vt, table=table)
        b = v2_verify_claim(
            claim,
            table,
            ex.get("pre_text"),
            ex.get("post_text"),
            commentary=commentary,
            fallback_label=vt.get("label"),
        )
        return {
            "uid": s["uid"],
            "error_type": s["error_type"],
            "vtool": vt.get("label"),
            "v2a": a.get("label"),
            "v2b": b.get("label"),
            "v2a_mode": a.get("mode"),
            "v2b_mode": b.get("mode"),
        }

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(_one, s) for s in samples]
        for i, fut in enumerate(as_completed(futs), 1):
            rows.append(fut.result())
            if i % 20 == 0 or i == len(samples):
                print(f"same-locate probe {i}/{len(samples)}", flush=True)

    summary = {
        "note": "29: V-tool/v2a/v2b on ONE locate pass per inject sample",
        "v2a_id": v2a.GATE_RULES_ID,
        "v2b_id": V2B_ID,
        "vtool": recall(rows, "vtool"),
        "v2a": recall(rows, "v2a"),
        "v2b": recall(rows, "v2b"),
        "rows": rows,
    }
    path = OUT / "e1_same_locate_probe300.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("SAME_LOCATE", json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2), flush=True)
    print("wrote", path, flush=True)


if __name__ == "__main__":
    main()

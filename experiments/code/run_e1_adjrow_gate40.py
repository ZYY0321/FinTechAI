"""30: re-run entity-swap40 under v2a / v2b (same 40 samples as 18)."""
from __future__ import annotations

import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import gate_v2a as v2a
from gate_v2_interpret import v2_verify_claim
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "results" / "j" / "entity_swap40" / "sample.json"
PRIOR = json.loads((ROOT / "results" / "j" / "entity_swap40" / "summary.json").read_text())
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
OUT = ROOT / "results" / "e1"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "8"))
HARD = {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}
ENTITYISH = {"entity_error", "period_error"}  # line-item / wrong-row family


def main() -> None:
    items = json.loads(SAMPLE.read_text())
    prior = {r["uid"]: r for r in PRIOR.get("rows") or []}

    def _one(it: dict) -> dict:
        ex = DATA.get(it["id"]) or {}
        table = ex.get("table") or ex.get("table_ori")
        claim = it["claim"]
        commentary = it.get("commentary") or ""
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
        old = prior.get(it["uid"]) or {}
        return {
            "uid": it["uid"],
            "swapped_from": it.get("swapped_from"),
            "swapped_to": it.get("swapped_to"),
            "vtool_prior": old.get("vtool_label"),
            "vtool": vt.get("label"),
            "v2a": a.get("label"),
            "v2b": b.get("label"),
            "caught_vtool": vt.get("label") in HARD,
            "caught_v2a": a.get("label") in HARD,
            "caught_v2b": b.get("label") in HARD,
        }

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(_one, it) for it in items]
        for i, fut in enumerate(as_completed(futs), 1):
            rows.append(fut.result())
            if i % 10 == 0 or i == len(items):
                print(f"adjrow gate {i}/{len(items)}", flush=True)

    def pack(key: str, caught_key: str) -> dict:
        caught = [r for r in rows if r[caught_key]]
        return {
            "caught": len(caught),
            "n": len(rows),
            "recall": len(caught) / len(rows) if rows else None,
            "labels": dict(Counter(r[key] for r in rows)),
            "caught_labels": dict(Counter(r[key] for r in caught)),
            "entityish_among_caught": sum(1 for r in caught if r[key] in ENTITYISH),
        }

    summary = {
        "note": "30: same 40 adjacent-row swaps as 18; V-tool prior was 10/40",
        "vtool": pack("vtool", "caught_vtool"),
        "v2a": pack("v2a", "caught_v2a"),
        "v2b": pack("v2b", "caught_v2b"),
        "rows": rows,
    }
    path = OUT / "e1_adjrow_gate40.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("ADJROW", json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2), flush=True)
    print("wrote", path, flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Regression: arb100 claims must not stay hard-errors (>5) after verifier fix (13)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from verify import verify_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
SAMPLE = ROOT / "results" / "j" / "arb100_sample.json"
OUT = ROOT / "results" / "j" / "arb100_regress.json"

ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}


def main():
    items = json.loads(SAMPLE.read_text())["items"]
    rows = []
    for it in items:
        ex = DATA.get(it["id"]) or {}
        table = ex.get("table") or ex.get("table_ori")
        claim = it.get("claim") or {}
        # strip old labels
        c = {k: v for k, v in claim.items() if k not in {"label", "verify"}}
        r = verify_claim(c, table, ex.get("pre_text"), ex.get("post_text"))
        rows.append(
            {
                "uid": it["uid"],
                "claim_type": it.get("claim_type"),
                "old_program_label": it.get("program_label"),
                "arb_who": None,  # filled below if results exist
                "new_label": r.get("label"),
                "new_mode": r.get("mode"),
                "verify": r,
            }
        )
    # attach arb who
    arb_path = ROOT / "results" / "j" / "arb100_results.jsonl"
    who = {}
    if arb_path.exists():
        for line in arb_path.read_text().splitlines():
            if not line.strip():
                continue
            o = json.loads(line)
            who[o["uid"]] = o.get("who")
    for row in rows:
        row["arb_who"] = who.get(row["uid"])

    hard = [r for r in rows if r["new_label"] in ERROR]
    summary = {
        "n": len(rows),
        "new_label_counts": dict(Counter(r["new_label"] for r in rows)),
        "n_hard_error": len(hard),
        "pass_criterion": "n_hard_error <= 5",
        "passed": len(hard) <= 5,
        "hard_errors": hard,
    }
    OUT.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2))
    print(json.dumps(summary, indent=2, default=str)[:2000])
    print("PASS" if summary["passed"] else "FAIL", "hard", len(hard))


if __name__ == "__main__":
    main()

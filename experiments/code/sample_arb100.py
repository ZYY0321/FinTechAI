#!/usr/bin/env python3
"""Sample 100 program-error ∩ judge-supported cases (12), stratified."""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
J = ROOT / "results" / "j"
OUT = J / "arb100_sample.json"
SEED = 42
# use opus as the judge side of the disagreement (strong judge)
JUDGE = "opus-5-5"


def main():
    random.seed(SEED)
    opus = {
        json.loads(l)["uid"]: json.loads(l)
        for l in (J / f"J1_{JUDGE}.jsonl").read_text().splitlines()
        if l.strip()
    }
    pool_full = {
        json.loads(l)["uid"]: json.loads(l)
        for l in (J / "claim_pool_full.jsonl").read_text().splitlines()
        if l.strip()
    }
    buckets: dict[tuple[str, str], list] = defaultdict(list)
    for uid, r in opus.items():
        if not r.get("program_is_error"):
            continue
        if r.get("verdict") != "supported":
            continue
        if r.get("error"):
            continue
        ct = r.get("claim_type") or "lookup"
        lab = r.get("program_label") or "unsupported"
        if lab not in {"arith_error", "scale_unit_error", "unsupported", "entity_error"}:
            lab = "unsupported"
        if ct not in {"lookup", "derived"}:
            ct = "lookup"
        item = {**pool_full[uid], "j1_opus": {k: r.get(k) for k in ("verdict", "error_type")}}
        # strip judge rationale if any leaked
        buckets[(ct, lab)].append(item)

    # target: 50 lookup + 50 derived; within each, spread across 4 labels
    per_type = 50
    labels = ["arith_error", "scale_unit_error", "unsupported", "entity_error"]
    chosen = []
    for ct in ["lookup", "derived"]:
        # equal-ish across labels; leftover fill from largest buckets
        quota = {lab: per_type // 4 for lab in labels}
        rem = per_type - sum(quota.values())
        for lab in labels[:rem]:
            quota[lab] += 1
        got = []
        leftover_pool = []
        for lab in labels:
            bucket = buckets[(ct, lab)][:]
            random.shuffle(bucket)
            take = min(quota[lab], len(bucket))
            got.extend(bucket[:take])
            leftover_pool.extend(bucket[take:])
            if take < quota[lab]:
                # need fill later
                pass
        if len(got) < per_type:
            random.shuffle(leftover_pool)
            # also allow other labels under same ct
            extras = []
            for lab in labels:
                extras.extend(buckets[(ct, lab)])
            extras = [x for x in extras if x["uid"] not in {g["uid"] for g in got}]
            random.shuffle(extras)
            got.extend(extras[: per_type - len(got)])
        chosen.extend(got[:per_type])

    random.shuffle(chosen)
    assert len(chosen) == 100, len(chosen)
    meta = {
        "seed": SEED,
        "judge": JUDGE,
        "n": len(chosen),
        "by_type": {
            "lookup": sum(1 for x in chosen if x.get("claim_type") == "lookup"),
            "derived": sum(1 for x in chosen if x.get("claim_type") == "derived"),
        },
        "by_label": {},
    }
    from collections import Counter

    meta["by_label"] = dict(Counter(x.get("program_label") for x in chosen))
    meta["by_type_label"] = {
        f"{a}|{b}": n
        for (a, b), n in Counter(
            (x.get("claim_type"), x.get("program_label")) for x in chosen
        ).items()
    }
    OUT.write_text(json.dumps({"meta": meta, "items": chosen}, ensure_ascii=False, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()

"""E1 smoke (25): 20 arith_error claims from hard census 92; gate redecide; no new locate calls."""
from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

from gate_checkability import GATE_RULES_ID, classify_checkability, is_hard_error, redecide_from_stored_verify

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "experiments/results/j/vtool_hard_census20"
P1A = ROOT / "experiments/results/p1a"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "experiments/data/sample200.json").read_text())}
OUT = ROOT / "experiments/results/e1"
OUT.mkdir(parents=True, exist_ok=True)


def load_vtool_claim(uid: str) -> tuple[dict, dict]:
    writer, rest = uid.split("|", 1)
    doc_id, ci_s = rest.rsplit("|", 1)
    ci = int(ci_s)
    path = P1A / f"c1_{writer}_vtool16.jsonl"
    for line in path.open():
        o = json.loads(line)
        if o.get("id") == doc_id:
            c = (o.get("claims") or [])[ci]
            return c, o
    raise KeyError(uid)


def main() -> None:
    rows = json.loads((CENSUS / "summary.json").read_text())["rows"]
    arith = [r for r in rows if r["vtool_label"] == "arith_error"]
    rng = random.Random(42)
    # stratified: ~ mirror 53 ok / 9 pr → aim 15 claim_ok + 5 program_right
    ok = [r for r in arith if r["who"] == "claim_ok"]
    pr = [r for r in arith if r["who"] == "program_right"]
    rng.shuffle(ok)
    rng.shuffle(pr)
    sample = ok[:15] + pr[:5]
    rng.shuffle(sample)

    out_rows = []
    for r in sample:
        uid = r["uid"]
        claim, _para = load_vtool_claim(uid)
        doc_id = uid.split("|", 1)[1].rsplit("|", 1)[0]
        ex = DATA.get(doc_id) or {}
        table = ex.get("table")
        verify = claim.get("verify") or {"label": claim.get("label")}
        gate = classify_checkability(claim.get("claim_text") or "", claim)
        # 26: smoke MUST use full table (+ same inputs as full)
        decided = redecide_from_stored_verify(claim, verify, table=table)
        new_lab = decided.get("label")
        out_rows.append(
            {
                "uid": uid,
                "who": r["who"],  # census truth: program_right=true error, claim_ok=false alarm
                "vtool_label": r["vtool_label"],
                "gate_class": gate["gate_class"],
                "gate_reasons": gate["reasons"],
                "gated_label": new_lab,
                "still_hard": is_hard_error(new_lab),
                "mode": decided.get("mode"),
                "has_table": table is not None,
                "claim_text": (claim.get("claim_text") or "")[:240],
            }
        )

    # metrics on smoke
    still = [x for x in out_rows if x["still_hard"]]
    # among remaining hard flags, how many are true errors (who=program_right)
    tp = sum(1 for x in still if x["who"] == "program_right")
    fp = sum(1 for x in still if x["who"] == "claim_ok")
    # recall of true arith errors (pr in sample)
    n_true = sum(1 for x in out_rows if x["who"] == "program_right")
    recall = tp / n_true if n_true else None
    precision = tp / len(still) if still else None

    # confusion: gate class vs whether flip was correct
    flips = [x for x in out_rows if (not x["still_hard"]) and x["vtool_label"] == "arith_error"]
    flip_ok = sum(1 for x in flips if x["who"] == "claim_ok")  # correctly removed false alarm
    flip_bad = sum(1 for x in flips if x["who"] == "program_right")  # missed true error

    summary = {
        "rules_id": GATE_RULES_ID,
        "n": len(out_rows),
        "sample_who": dict(Counter(x["who"] for x in out_rows)),
        "gate_class_counts": dict(Counter(x["gate_class"] for x in out_rows)),
        "still_hard_n": len(still),
        "precision_among_remaining_hard": precision,
        "recall_true_errors_kept": recall,
        "true_errors_in_sample": n_true,
        "true_errors_kept": tp,
        "false_alarms_kept": fp,
        "flipped_to_supported_n": len(flips),
        "flip_correct_false_alarm": flip_ok,
        "flip_missed_true_error": flip_bad,
        "rows": out_rows,
    }
    (OUT / "e1_smoke20.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

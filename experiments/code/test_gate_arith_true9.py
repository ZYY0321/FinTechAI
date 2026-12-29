"""26: AES + all 9 census arith true-errors must stay hard after gate."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from gate_checkability import classify_checkability, is_hard_error, redecide_from_stored_verify

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "experiments/results/j/vtool_hard_census20"
P1A = ROOT / "experiments/results/p1a"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "experiments/data/sample200.json").read_text())}
AES = "opus-5-5|AES/2001/page_33.pdf-1|5"


def load_vtool_claim(uid: str) -> tuple[dict, dict]:
    writer, rest = uid.split("|", 1)
    doc_id, ci_s = rest.rsplit("|", 1)
    ci = int(ci_s)
    path = P1A / f"c1_{writer}_vtool16.jsonl"
    for line in path.open():
        o = json.loads(line)
        if o.get("id") == doc_id:
            return (o.get("claims") or [])[ci], o
    raise KeyError(uid)


def main() -> int:
    rows = json.loads((CENSUS / "summary.json").read_text())["rows"]
    arith_pr = [r for r in rows if r["vtool_label"] == "arith_error" and r["who"] == "program_right"]
    assert len(arith_pr) == 9, len(arith_pr)
    assert any(r["uid"] == AES for r in arith_pr), "AES missing"

    failed = []
    for r in arith_pr:
        uid = r["uid"]
        claim, _ = load_vtool_claim(uid)
        doc_id = uid.split("|", 1)[1].rsplit("|", 1)[0]
        ex = DATA.get(doc_id) or {}
        verify = claim.get("verify") or {"label": claim.get("label")}
        decided = redecide_from_stored_verify(claim, verify, table=ex.get("table"))
        lab = decided.get("label")
        ok = is_hard_error(lab)
        print(
            f"{'OK' if ok else 'FAIL'}\t{uid}\t{lab}\t{decided.get('mode')}\t"
            f"{(claim.get('claim_text') or '')[:70]}"
        )
        if not ok:
            failed.append(uid)
        # AES-specific: must not be supported via (hi-lo)/hi
        if uid == AES and not is_hard_error(lab):
            print("AES REGRESSION: direction-word base flip allowed false support", file=sys.stderr)

    if failed:
        print(f"FAILED {len(failed)}/{len(arith_pr)}: {failed}")
        return 1
    print(f"PASS {len(arith_pr)}/{len(arith_pr)} arith true-errors stay hard")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

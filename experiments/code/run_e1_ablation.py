"""27 ablation: V-tool | +v1i | +v2 interpret on census92 (+ optional probe_b/fp)."""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from gate_v1i import GATE_RULES_ID as V1I_ID
from gate_v1i import is_hard_error as hard
from gate_v1i import redecide_from_stored_verify as v1i_redecide
from gate_v2_interpret import GATE_RULES_ID as V2_ID
from gate_v2_interpret import v2_verify_claim

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "experiments/results/j/vtool_hard_census20"
P1A = ROOT / "experiments/results/p1a"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "experiments/data/sample200.json").read_text())}
OUT = ROOT / "experiments/results/e1"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "12"))
HARD = {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}


def load_vtool_claim(uid: str) -> tuple[dict, dict]:
    writer, rest = uid.split("|", 1)
    doc_id, ci_s = rest.rsplit("|", 1)
    path = P1A / f"c1_{writer}_vtool16.jsonl"
    for line in path.open():
        o = json.loads(line)
        if o.get("id") == doc_id:
            return (o.get("claims") or [])[int(ci_s)], o
    raise KeyError(uid)


def summarize(rows: list[dict], label_key: str) -> dict:
    still = [r for r in rows if r[label_key] in HARD]
    tp = sum(1 for r in still if r["who"] == "program_right")
    n_true = sum(1 for r in rows if r["who"] == "program_right")
    arith = [r for r in rows if r["vtool_label"] == "arith_error"]
    arith_still = [r for r in arith if r[label_key] in HARD]
    arith_tp = sum(1 for r in arith_still if r["who"] == "program_right")
    arith_true = sum(1 for r in arith if r["who"] == "program_right")
    return {
        "n": len(rows),
        "hard": len(still),
        "precision": tp / len(still) if still else None,
        "recall_true": tp / n_true if n_true else None,
        "true_kept": tp,
        "true_n": n_true,
        "arith_hard": len(arith_still),
        "arith_precision": arith_tp / len(arith_still) if arith_still else None,
        "arith_recall": arith_tp / arith_true if arith_true else None,
        "missed_true": [
            {"uid": r["uid"], "claim_text": r["claim_text"][:160]}
            for r in rows
            if r["who"] == "program_right" and r[label_key] not in HARD
        ],
    }


def run_census(do_v2: bool = True) -> dict:
    rows_in = json.loads((CENSUS / "summary.json").read_text())["rows"]
    out = []
    for r in rows_in:
        uid = r["uid"]
        claim, _ = load_vtool_claim(uid)
        doc_id = uid.split("|", 1)[1].rsplit("|", 1)[0]
        ex = DATA.get(doc_id) or {}
        table = ex.get("table")
        verify = claim.get("verify") or {"label": claim.get("label")}
        vtool_lab = r["vtool_label"]
        v1 = v1i_redecide(claim, verify, table=table)
        v1_lab = v1.get("label")
        row = {
            "uid": uid,
            "who": r["who"],
            "vtool_label": vtool_lab,
            "v1i_label": v1_lab,
            "claim_text": (claim.get("claim_text") or "")[:240],
            "v1i_mode": v1.get("mode"),
        }
        out.append({"_claim": claim, "_ex": ex, **row})

    if do_v2:
        def _v2(item):
            claim, ex = item["_claim"], item["_ex"]
            try:
                res = v2_verify_claim(
                    claim,
                    ex.get("table"),
                    ex.get("pre_text"),
                    ex.get("post_text"),
                    fallback_label=item["vtool_label"],
                )
                return item["uid"], res.get("label"), res
            except Exception as e:  # noqa: BLE001
                return item["uid"], "unverifiable_extract", {"error": str(e)}

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futs = [pool.submit(_v2, it) for it in out]
            by_uid = {}
            for i, fut in enumerate(as_completed(futs), 1):
                uid, lab, res = fut.result()
                by_uid[uid] = (lab, res)
                if i % 10 == 0 or i == len(out):
                    print(f"v2 census {i}/{len(out)}", flush=True)
        for it in out:
            lab, res = by_uid[it["uid"]]
            it["v2_label"] = lab
            it["v2_mode"] = (res or {}).get("mode")
            it["v2_spec_direction"] = ((res or {}).get("spec") or {}).get("direction")
    else:
        for it in out:
            it["v2_label"] = None

    clean = [{k: v for k, v in it.items() if not k.startswith("_")} for it in out]
    summary = {
        "v1i_id": V1I_ID,
        "v2_id": V2_ID,
        "vtool": summarize(
            [{"who": r["who"], "vtool_label": r["vtool_label"], "label": r["vtool_label"], "uid": r["uid"], "claim_text": r["claim_text"]} | {"vtool_label": r["vtool_label"]} for r in clean],
            "label",
        ),
    }
    # fix vtool summarize - simpler:
    def _sum(key):
        tmp = []
        for r in clean:
            tmp.append(
                {
                    "uid": r["uid"],
                    "who": r["who"],
                    "vtool_label": r["vtool_label"],
                    "lab": r[key],
                    "claim_text": r["claim_text"],
                }
            )
        still = [x for x in tmp if x["lab"] in HARD]
        tp = sum(1 for x in still if x["who"] == "program_right")
        n_true = sum(1 for x in tmp if x["who"] == "program_right")
        arith = [x for x in tmp if x["vtool_label"] == "arith_error"]
        arith_still = [x for x in arith if x["lab"] in HARD]
        arith_tp = sum(1 for x in arith_still if x["who"] == "program_right")
        arith_true = sum(1 for x in arith if x["who"] == "program_right")
        return {
            "hard": len(still),
            "precision": tp / len(still) if still else None,
            "recall_true": tp / n_true if n_true else None,
            "true_kept": tp,
            "true_n": n_true,
            "arith_hard": len(arith_still),
            "arith_precision": arith_tp / len(arith_still) if arith_still else None,
            "arith_true_kept": arith_tp,
            "arith_true_n": arith_true,
            "missed_true": [
                {"uid": x["uid"], "claim_text": x["claim_text"]}
                for x in tmp
                if x["who"] == "program_right" and x["lab"] not in HARD
            ],
        }

    summary = {
        "v1i_id": V1I_ID,
        "v2_id": V2_ID,
        "n": len(clean),
        "V-tool": _sum("vtool_label"),
        "+v1i": _sum("v1i_label"),
        "+v2_interpret": _sum("v2_label") if do_v2 else None,
        "rows": clean,
    }
    (OUT / "e1_ablation_census92.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    slim = {k: v for k, v in summary.items() if k != "rows"}
    print(json.dumps(slim, ensure_ascii=False, indent=2), flush=True)
    return summary


def test_aes() -> None:
    uid = "opus-5-5|AES/2001/page_33.pdf-1|5"
    claim, _ = load_vtool_claim(uid)
    ex = DATA["AES/2001/page_33.pdf-1"]
    res = v2_verify_claim(claim, ex.get("table"), ex.get("pre_text"), ex.get("post_text"))
    print("AES v2", res.get("label"), res.get("reading_results"), flush=True)
    assert res.get("label") in HARD, res


if __name__ == "__main__":
    if "aes" in sys.argv:
        test_aes()
    else:
        run_census(do_v2=True)

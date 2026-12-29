"""28: ablation row v2a − display-scale enumeration (does not replace frozen v2a)."""
from __future__ import annotations

import json
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import gate_v2a as v2a
import gate_v2a_noscale as noscale
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "experiments/results/j/vtool_hard_census20"
P1A = ROOT / "experiments/results/p1a"
PROBE = ROOT / "experiments/results/j/probe_b"
FP80 = ROOT / "experiments/results/j/vtool_census15/false_pass80.jsonl"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "experiments/data/sample200.json").read_text())}
OUT = ROOT / "experiments/results/e1"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "12"))
HARD = {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}


def load_claim(uid: str) -> dict:
    writer, rest = uid.split("|", 1)
    doc_id, ci = rest.rsplit("|", 1)
    for line in (P1A / f"c1_{writer}_vtool16.jsonl").open():
        o = json.loads(line)
        if o.get("id") == doc_id:
            return (o.get("claims") or [])[int(ci)]
    raise KeyError(uid)


def run_census() -> dict:
    rows_in = json.loads((CENSUS / "summary.json").read_text())["rows"]
    out = []
    for r in rows_in:
        claim = load_claim(r["uid"])
        doc = r["uid"].split("|", 1)[1].rsplit("|", 1)[0]
        table = (DATA.get(doc) or {}).get("table")
        verify = claim.get("verify") or {"label": claim.get("label")}
        a = v2a.redecide_from_stored_verify(claim, verify, table=table)
        n = noscale.redecide_from_stored_verify(claim, verify, table=table)
        out.append(
            {
                "uid": r["uid"],
                "who": r["who"],
                "vtool_label": r["vtool_label"],
                "v2a": a.get("label"),
                "v2a_noscale": n.get("label"),
                "claim_text": (claim.get("claim_text") or "")[:200],
            }
        )

    def stats(key):
        still = [x for x in out if x[key] in HARD]
        tp = sum(1 for x in still if x["who"] == "program_right")
        n_true = sum(1 for x in out if x["who"] == "program_right")
        arith = [x for x in out if x["vtool_label"] == "arith_error"]
        arith_still = [x for x in arith if x[key] in HARD]
        arith_tp = sum(1 for x in arith_still if x["who"] == "program_right")
        return {
            "hard": len(still),
            "precision": tp / len(still) if still else None,
            "true_kept": tp,
            "true_n": n_true,
            "arith_hard": len(arith_still),
            "arith_precision": arith_tp / len(arith_still) if arith_still else None,
        }

    summary = {
        "note": "ablation only; frozen E2 main remains v2a",
        "v2a": stats("v2a"),
        "v2a_noscale": stats("v2a_noscale"),
        "rows": out,
    }
    (OUT / "e1_ablation_v2a_noscale_census.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("CENSUS", json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2), flush=True)
    return summary


def run_fp() -> dict:
    rows = [json.loads(l) for l in FP80.read_text().splitlines() if l.strip()]
    out = []
    for r in rows:
        claim = load_claim(r["uid"])
        doc = r["uid"].split("|", 1)[1].rsplit("|", 1)[0]
        table = (DATA.get(doc) or {}).get("table")
        verify = claim.get("verify") or {"label": "supported"}
        a = v2a.redecide_from_stored_verify(claim, verify, table=table)
        n = noscale.redecide_from_stored_verify(claim, verify, table=table)
        out.append({"uid": r["uid"], "who": r.get("who"), "v2a": a.get("label"), "v2a_noscale": n.get("label")})

    def rate(key):
        still = [x for x in out if x[key] == "supported"]
        fp = sum(1 for x in still if x["who"] == "program_right")
        return {"still_supported": len(still), "false_pass": fp, "rate": fp / len(still) if still else None}

    summary = {"v2a": rate("v2a"), "v2a_noscale": rate("v2a_noscale"), "rows": out}
    (OUT / "e1_ablation_v2a_noscale_fp80.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("FP", json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2), flush=True)
    return summary


def run_probe() -> dict:
    samples = json.loads((PROBE / "sample.json").read_text())

    def _one(s):
        claim = s["claim"]
        ex = DATA[s["id"]]
        vt = vtool_verify_claim(claim, ex.get("table"), ex.get("pre_text"), ex.get("post_text"), s.get("commentary") or "")
        a = v2a.redecide_from_stored_verify(claim, vt, table=ex.get("table"))
        n = noscale.redecide_from_stored_verify(claim, vt, table=ex.get("table"))
        return {
            "uid": s["uid"],
            "error_type": s["error_type"],
            "vtool": vt.get("label"),
            "v2a": a.get("label"),
            "v2a_noscale": n.get("label"),
        }

    rows = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(_one, s) for s in samples]
        for i, fut in enumerate(as_completed(futs), 1):
            rows.append(fut.result())
            if i % 20 == 0 or i == len(samples):
                print(f"probe noscale {i}/{len(samples)}", flush=True)

    def recall(key):
        by = defaultdict(lambda: {"n": 0, "hard": 0})
        for r in rows:
            by[r["error_type"]]["n"] += 1
            if r[key] in HARD:
                by[r["error_type"]]["hard"] += 1
        out = {t: {"n": v["n"], "hard": v["hard"], "recall": v["hard"] / v["n"]} for t, v in by.items()}
        h = sum(1 for r in rows if r[key] in HARD)
        return {"overall": h / len(rows), "by_type": out}

    summary = {
        "vtool": recall("vtool"),
        "v2a": recall("v2a"),
        "v2a_noscale": recall("v2a_noscale"),
        "rows": rows,
    }
    (OUT / "e1_ablation_v2a_noscale_probe300.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("PROBE", json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    import sys
    args = sys.argv[1:] or ["census", "fp", "probe"]
    if "census" in args:
        run_census()
    if "fp" in args:
        run_fp()
    if "probe" in args:
        run_probe()

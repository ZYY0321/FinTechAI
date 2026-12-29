"""27: v2 interpret on probe_b 300 + false_pass 80."""
from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from gate_v1i import redecide_from_stored_verify as v1i_redecide
from gate_v1i import is_hard_error as hard
from gate_v2_interpret import GATE_RULES_ID, v2_verify_claim
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / "experiments/results/j/probe_b"
FP80 = ROOT / "experiments/results/j/vtool_census15/false_pass80.jsonl"
P1A = ROOT / "experiments/results/p1a"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "experiments/data/sample200.json").read_text())}
OUT = ROOT / "experiments/results/e1"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "12"))
HARD = {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}


def load_vtool_claim(uid: str) -> dict:
    writer, rest = uid.split("|", 1)
    doc_id, ci_s = rest.rsplit("|", 1)
    path = P1A / f"c1_{writer}_vtool16.jsonl"
    for line in path.open():
        o = json.loads(line)
        if o.get("id") == doc_id:
            return (o.get("claims") or [])[int(ci_s)]
    raise KeyError(uid)


def run_fp80() -> dict:
    rows = [json.loads(l) for l in FP80.read_text().splitlines() if l.strip()]
    out = []
    for r in rows:
        claim = load_vtool_claim(r["uid"])
        doc_id = r["uid"].split("|", 1)[1].rsplit("|", 1)[0]
        ex = DATA[doc_id]
        verify = claim.get("verify") or {"label": "supported"}
        v1 = v1i_redecide(claim, verify, table=ex.get("table"))
        v2 = v2_verify_claim(
            claim,
            ex.get("table"),
            ex.get("pre_text"),
            ex.get("post_text"),
            fallback_label=r.get("vtool_label") or "supported",
        )
        out.append(
            {
                "uid": r["uid"],
                "audit_who": r.get("who"),
                "vtool": r.get("vtool_label"),
                "v1i": v1.get("label"),
                "v2": v2.get("label"),
            }
        )

    def fp_rate(key):
        still = [x for x in out if x[key] == "supported"]
        n = sum(1 for x in still if x["audit_who"] == "program_right")
        return {"still_supported": len(still), "false_pass": n, "rate": n / len(still) if still else None}

    summary = {
        "rules_id": GATE_RULES_ID,
        "n": len(out),
        "vtool": fp_rate("vtool"),
        "v1i": fp_rate("v1i"),
        "v2": fp_rate("v2"),
        "rows": out,
    }
    (OUT / "e1_ablation_fp80.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("FP80", json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2), flush=True)
    return summary


def run_probe_b() -> dict:
    samples = json.loads((PROBE / "sample.json").read_text())
    prior = {
        json.loads(l)["uid"]: json.loads(l)
        for l in (PROBE / "results.jsonl").read_text().splitlines()
        if l.strip()
    }

    def _one(s: dict) -> dict:
        claim = s["claim"]
        ex = DATA[s["id"]]
        # fresh vtool locate then v1i + v2
        vt = vtool_verify_claim(claim, ex.get("table"), ex.get("pre_text"), ex.get("post_text"), s.get("commentary") or "")
        v1 = v1i_redecide(claim, vt, table=ex.get("table"))
        v2 = v2_verify_claim(
            claim,
            ex.get("table"),
            ex.get("pre_text"),
            ex.get("post_text"),
            commentary=s.get("commentary") or "",
            fallback_label=vt.get("label"),
        )
        return {
            "uid": s["uid"],
            "error_type": s["error_type"],
            "prior_vtool": (prior.get(s["uid"]) or {}).get("vtool_label"),
            "vtool": vt.get("label"),
            "v1i": v1.get("label"),
            "v2": v2.get("label"),
        }

    rows = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_one, s) for s in samples]
        for i, fut in enumerate(as_completed(futs), 1):
            rows.append(fut.result())
            if i % 20 == 0 or i == len(samples):
                print(f"probe ablation {i}/{len(samples)}", flush=True)

    def recall(key):
        by = defaultdict(lambda: {"n": 0, "hard": 0})
        for r in rows:
            by[r["error_type"]]["n"] += 1
            if r[key] in HARD:
                by[r["error_type"]]["hard"] += 1
        out = {
            t: {"n": v["n"], "hard": v["hard"], "recall": v["hard"] / v["n"] if v["n"] else None}
            for t, v in by.items()
        }
        n = len(rows)
        h = sum(1 for r in rows if r[key] in HARD)
        return {"overall": h / n if n else None, "by_type": out, "hard": h, "n": n}

    summary = {
        "rules_id": GATE_RULES_ID,
        "vtool": recall("vtool"),
        "v1i": recall("v1i"),
        "v2": recall("v2"),
        "prior_file": recall("prior_vtool"),
        "rows": rows,
    }
    (OUT / "e1_ablation_probe300.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    slim = {k: v for k, v in summary.items() if k != "rows"}
    print("PROBE", json.dumps(slim, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    import sys
    args = sys.argv[1:] or ["fp", "probe"]
    if "fp" in args:
        run_fp80()
    if "probe" in args:
        run_probe_b()

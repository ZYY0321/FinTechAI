"""E1 full (25): gated redecide on census92 + false_pass80; gated re-verify probe_b 300."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from gate_checkability import (
    GATE_RULES_ID,
    classify_checkability,
    gated_vtool_verify_claim,
    is_hard_error,
    redecide_from_stored_verify,
)

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "experiments/results/j/vtool_hard_census20"
P1A = ROOT / "experiments/results/p1a"
PROBE_B = ROOT / "experiments/results/j/probe_b"
FP80 = ROOT / "experiments/results/j/vtool_census15/false_pass80.jsonl"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "experiments/data/sample200.json").read_text())}
OUT = ROOT / "experiments/results/e1"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
HARD = {"arith_error", "scale_unit_error", "period_error", "entity_error", "unsupported"}


def git_head() -> str:
    try:
        return (
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
        )
    except Exception:
        return "unknown"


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


def run_census92() -> dict:
    rows = json.loads((CENSUS / "summary.json").read_text())["rows"]
    out = []
    for r in rows:
        uid = r["uid"]
        claim, _para = load_vtool_claim(uid)
        doc_id = uid.split("|", 1)[1].rsplit("|", 1)[0]
        table = (DATA.get(doc_id) or {}).get("table")
        verify = claim.get("verify") or {"label": claim.get("label")}
        gate = classify_checkability(claim.get("claim_text") or "", claim)
        decided = redecide_from_stored_verify(claim, verify, table=table)
        new_lab = decided.get("label")
        out.append(
            {
                "uid": uid,
                "who": r["who"],
                "vtool_label": r["vtool_label"],
                "vtool_hard": r["vtool_label"] in HARD,
                "gate_class": gate["gate_class"],
                "gated_label": new_lab,
                "still_hard": is_hard_error(new_lab),
                "mode": decided.get("mode"),
                "claim_text": (claim.get("claim_text") or "")[:240],
            }
        )

    still = [x for x in out if x["still_hard"]]
    tp = sum(1 for x in still if x["who"] == "program_right")
    fp = sum(1 for x in still if x["who"] == "claim_ok")
    n_true = sum(1 for x in out if x["who"] == "program_right")
    # by arith / non-arith original label
    def _split(pred):
        sub = [x for x in out if pred(x)]
        st = [x for x in sub if x["still_hard"]]
        n_t = sum(1 for x in sub if x["who"] == "program_right")
        tpk = sum(1 for x in st if x["who"] == "program_right")
        return {
            "n": len(sub),
            "still_hard": len(st),
            "precision": (tpk / len(st)) if st else None,
            "recall_true": (tpk / n_t) if n_t else None,
            "true_n": n_t,
            "true_kept": tpk,
            "false_alarm_kept": sum(1 for x in st if x["who"] == "claim_ok"),
            "flipped_fa": sum(1 for x in sub if (not x["still_hard"]) and x["who"] == "claim_ok"),
            "flipped_miss_true": sum(
                1 for x in sub if (not x["still_hard"]) and x["who"] == "program_right"
            ),
        }

    # gate confusion: among gate-classed no_op/approx/convention, arbiter agreement on flips
    gate_conf = []
    for x in out:
        if x["gate_class"] in {"no_op", "qualitative_approx", "convention_pct_ratio", "aggregation_identity"}:
            flipped = x["vtool_hard"] and (not x["still_hard"])
            if flipped:
                # arbiter says claim_ok → gate correct; program_right → gate wrong
                gate_conf.append(
                    {
                        "uid": x["uid"],
                        "gate_class": x["gate_class"],
                        "arbiter_agrees_flip": x["who"] == "claim_ok",
                        "who": x["who"],
                    }
                )

    summary = {
        "rules_id": GATE_RULES_ID,
        "rules_commit": git_head(),
        "n": len(out),
        "baseline_hard": sum(1 for x in out if x["vtool_hard"]),
        "baseline_precision": (
            sum(1 for x in out if x["who"] == "program_right")
            / sum(1 for x in out if x["vtool_hard"])
        ),
        "still_hard": len(still),
        "precision": (tp / len(still)) if still else None,
        "recall_true": (tp / n_true) if n_true else None,
        "true_n": n_true,
        "true_kept": tp,
        "false_alarm_kept": fp,
        "gate_class_counts": dict(Counter(x["gate_class"] for x in out)),
        "arith": _split(lambda x: x["vtool_label"] == "arith_error"),
        "non_arith": _split(lambda x: x["vtool_label"] != "arith_error"),
        "gate_flip_agreement": {
            "n_flips": len(gate_conf),
            "arbiter_agrees": sum(1 for g in gate_conf if g["arbiter_agrees_flip"]),
            "arbiter_disagrees": sum(1 for g in gate_conf if not g["arbiter_agrees_flip"]),
            "by_class": {
                k: {
                    "n": sum(1 for g in gate_conf if g["gate_class"] == k),
                    "agree": sum(
                        1 for g in gate_conf if g["gate_class"] == k and g["arbiter_agrees_flip"]
                    ),
                }
                for k in sorted({g["gate_class"] for g in gate_conf})
            },
        },
        "rows": out,
        "gate_flip_rows": gate_conf,
    }
    (OUT / "e1_census92.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def run_false_pass80() -> dict:
    rows = [json.loads(l) for l in FP80.read_text().splitlines() if l.strip()]
    out = []
    for r in rows:
        uid = r["uid"]
        claim, _para = load_vtool_claim(uid)
        doc_id = uid.split("|", 1)[1].rsplit("|", 1)[0]
        table = (DATA.get(doc_id) or {}).get("table")
        verify = claim.get("verify") or {"label": claim.get("label") or "supported"}
        # force prior label from audit file if claim blob missing verify
        if not claim.get("verify"):
            verify = {"label": r.get("vtool_label") or "supported", "model": {}}
        gate = classify_checkability(claim.get("claim_text") or "", claim)
        decided = redecide_from_stored_verify(claim, verify, table=table)
        new_lab = decided.get("label")
        out.append(
            {
                "uid": uid,
                "audit_who": r.get("who"),  # program_right = was false pass
                "prev_label": r.get("vtool_label"),
                "gated_label": new_lab,
                "still_supported": new_lab == "supported",
                "gate_class": gate["gate_class"],
                "mode": decided.get("mode"),
            }
        )
    # false pass among still-supported: audit_who == program_right
    still_sup = [x for x in out if x["still_supported"]]
    fp_n = sum(1 for x in still_sup if x["audit_who"] == "program_right")
    baseline_fp = sum(1 for x in out if x["audit_who"] == "program_right")
    summary = {
        "rules_id": GATE_RULES_ID,
        "n": len(out),
        "baseline_false_pass": baseline_fp,
        "baseline_false_pass_rate": baseline_fp / len(out) if out else None,
        "still_supported": len(still_sup),
        "gated_false_pass": fp_n,
        "gated_false_pass_rate": fp_n / len(still_sup) if still_sup else None,
        "worse": (fp_n / len(still_sup) if still_sup else 0)
        > (baseline_fp / len(out) if out else 0) + 1e-12,
        "rows": out,
    }
    (OUT / "e1_false_pass80.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def run_probe_b300() -> dict:
    samples = json.loads((PROBE_B / "sample.json").read_text())
    # prior labels
    prior = {json.loads(l)["uid"]: json.loads(l) for l in (PROBE_B / "results.jsonl").read_text().splitlines() if l.strip()}

    def _one(s: dict) -> dict:
        uid = s["uid"]
        claim = s["claim"]
        doc = DATA[s["id"]]
        decided = gated_vtool_verify_claim(
            claim,
            doc.get("table"),
            doc.get("pre_text") or [],
            doc.get("post_text") or [],
            commentary=s.get("commentary") or "",
        )
        lab = decided.get("label")
        return {
            "uid": uid,
            "error_type": s["error_type"],
            "prev_vtool_label": (prior.get(uid) or {}).get("vtool_label"),
            "gated_label": lab,
            "caught": is_hard_error(lab),
            "mode": decided.get("mode"),
            "gate": (decided.get("gate") or {}).get("gate_class"),
            "claim_text": (claim.get("claim_text") or "")[:200],
        }

    out_rows = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(_one, s): s["uid"] for s in samples}
        for i, fut in enumerate(as_completed(futs), 1):
            row = fut.result()
            out_rows.append(row)
            if i % 20 == 0 or i == len(samples):
                print(f"probe_b gated {i}/{len(samples)}", flush=True)

    by_type: dict[str, dict] = {}
    for t in sorted({r["error_type"] for r in out_rows}):
        sub = [r for r in out_rows if r["error_type"] == t]
        caught = sum(1 for r in sub if r["caught"])
        by_type[t] = {"n": len(sub), "hard": caught, "recall": caught / len(sub) if sub else None}
    overall_n = len(out_rows)
    overall_h = sum(1 for r in out_rows if r["caught"])
    # baseline from prior file
    base_by = defaultdict(lambda: {"n": 0, "hard": 0})
    for uid, pr in prior.items():
        et = pr["error_type"]
        base_by[et]["n"] += 1
        if pr.get("vtool_label") in HARD:
            base_by[et]["hard"] += 1
    baseline = {
        t: {
            "n": v["n"],
            "hard": v["hard"],
            "recall": v["hard"] / v["n"] if v["n"] else None,
        }
        for t, v in base_by.items()
    }
    summary = {
        "rules_id": GATE_RULES_ID,
        "rules_commit": git_head(),
        "n": overall_n,
        "hard": overall_h,
        "recall": overall_h / overall_n if overall_n else None,
        "by_type": by_type,
        "baseline_by_type": baseline,
        "baseline_overall_recall": (
            sum(v["hard"] for v in base_by.values()) / sum(v["n"] for v in base_by.values())
        ),
        "recall_drop_below_90": (overall_h / overall_n if overall_n else 0) < 0.90,
        "misses": [r for r in out_rows if not r["caught"]],
        "rows": out_rows,
    }
    (OUT / "e1_probe_b300.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main() -> None:
    stages = sys.argv[1:] or ["census", "fp", "probe_b"]
    if "census" in stages:
        s = run_census92()
        slim = {k: v for k, v in s.items() if k not in {"rows", "gate_flip_rows"}}
        print("CENSUS", json.dumps(slim, ensure_ascii=False, indent=2), flush=True)
    if "fp" in stages:
        s = run_false_pass80()
        slim = {k: v for k, v in s.items() if k != "rows"}
        print("FP80", json.dumps(slim, ensure_ascii=False, indent=2), flush=True)
    if "probe_b" in stages:
        s = run_probe_b300()
        slim = {k: v for k, v in s.items() if k not in {"rows", "misses"}}
        print("PROBE_B", json.dumps(slim, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

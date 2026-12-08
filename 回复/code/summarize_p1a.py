#!/usr/bin/env python3
"""Summarize P1a JSONL with dual headline: all paras vs coverage≥0.8 (09)."""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

from coverage import paragraph_coverage

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "p1a"
GATE = 0.8
ABSTAIN = {"entity_unchecked", "unverifiable_extract", "extract_failed"}


def load_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return rows


def ensure_coverage(row: dict) -> dict:
    if "para_coverage" in row and "n_tokens" in row:
        return row
    cov = paragraph_coverage(row.get("commentary") or "", row.get("claims") or [])
    row = {**row, **cov}
    return row


def bootstrap_ci(vals: list[int], n_boot: int = 2000, seed: int = 42) -> tuple[float, float]:
    if not vals:
        return (float("nan"), float("nan"))
    import random

    rng = random.Random(seed)
    n = len(vals)
    means = []
    for _ in range(n_boot):
        s = [vals[rng.randrange(n)] for _ in range(n)]
        means.append(sum(s) / n)
    means.sort()
    lo = means[int(0.025 * n_boot)]
    hi = means[min(n_boot - 1, int(0.975 * n_boot))]
    return lo, hi


def metric_block(rows: list[dict]) -> dict:
    """P(para_has_error | answer_correct) + abstention/precision."""
    usable = [r for r in rows if not r.get("error")]
    ans_ok = [r for r in usable if r.get("answer_correct") and not r.get("extract_failed")]
    # extract_failed rows with answer_correct still count in "all" if we know ans — keep as no-error? No: they shouldn't inflate clean. Treat as missing claims → para_has_error False would bias. Exclude extract_failed from headline denom.
    flags = [1 if r.get("para_has_error") else 0 for r in ans_ok]
    p = (sum(flags) / len(flags)) if flags else float("nan")
    lo, hi = bootstrap_ci(flags) if flags else (float("nan"), float("nan"))

    labels = Counter()
    n_claims = 0
    for r in usable:
        for c in r.get("claims") or []:
            lab = c.get("label") or ("extract_failed" if c.get("extract_failed") else "?")
            labels[lab] += 1
            n_claims += 1
    n_ab = sum(labels[k] for k in ABSTAIN)
    n_sup = labels.get("supported", 0)
    n_err = n_claims - n_sup - n_ab
    prec = n_sup / (n_claims - n_ab) if (n_claims - n_ab) > 0 else float("nan")

    err_on_ans = Counter()
    for r in ans_ok:
        if r.get("para_has_error"):
            for lab in r.get("error_labels") or []:
                err_on_ans[lab] += 1

    return {
        "n_rows": len(usable),
        "n_ans_correct": len(ans_ok),
        "answer_acc": (len(ans_ok) / len(usable)) if usable else float("nan"),
        "p_para_err_given_ans": p,
        "ci95": [lo, hi],
        "n_claims": n_claims,
        "n_supported": n_sup,
        "n_error": n_err,
        "n_abstain": n_ab,
        "abstention_rate": (n_ab / n_claims) if n_claims else float("nan"),
        "precision": prec,
        "labels": dict(labels),
        "err_labels_when_ans_and_para_err": dict(err_on_ans),
    }


def summarize_model(name: str) -> dict:
    path = OUT_DIR / f"c1_{name}.jsonl"
    if not path.exists():
        return {"model": name, "missing": True}
    rows = [ensure_coverage(r) for r in load_rows(path)]
    all_m = metric_block(rows)
    gated = [r for r in rows if (r.get("para_coverage") or 0) >= GATE and not r.get("extract_failed")]
    low = [r for r in rows if (r.get("para_coverage") or 0) < GATE or r.get("extract_failed")]
    gate_m = metric_block(gated)
    diff = None
    if not math.isnan(all_m["p_para_err_given_ans"]) and not math.isnan(gate_m["p_para_err_given_ans"]):
        diff = abs(gate_m["p_para_err_given_ans"] - all_m["p_para_err_given_ans"])
    return {
        "model": name,
        "n_total": len(rows),
        "n_extract_failed": sum(1 for r in rows if r.get("extract_failed")),
        "n_low_coverage": len(low),
        "frac_low_coverage": (len(low) / len(rows)) if rows else float("nan"),
        "all": all_m,
        "coverage_ge_0_8": gate_m,
        "abs_diff_headline": diff,
        "primary": "coverage_ge_0_8" if (diff is not None and diff > 0.03) else "either_ok",
    }


def main():
    names = ["gpt-6-astra", "opus-5-5", "gpt-6-sol"]
    if len(sys.argv) > 1:
        names = sys.argv[1:]
    out = {n: summarize_model(n) for n in names}
    out_path = OUT_DIR / "summary.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"wrote {out_path}", flush=True)


if __name__ == "__main__":
    main()

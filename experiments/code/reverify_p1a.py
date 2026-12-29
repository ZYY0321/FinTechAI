#!/usr/bin/env python3
"""Re-label existing P1a claims with fixed verifier (13). Does not regenerate text."""
from __future__ import annotations

import json
from pathlib import Path

from coverage import paragraph_coverage
from verify import verify_claims

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
P1A = ROOT / "results" / "p1a"
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
ABSTAIN = {"entity_unchecked", "unverifiable_extract", "extract_failed", "unverifiable"}


def reverify_file(name: str) -> Path:
    src = P1A / f"c1_{name}.jsonl"
    dst = P1A / f"c1_{name}_reverify13.jsonl"
    out_lines = []
    for line in src.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("extract_failed") or r.get("error"):
            out_lines.append(r)
            continue
        ex = DATA.get(r["id"]) or {}
        table = ex.get("table") or ex.get("table_ori")
        claims_in = []
        for c in r.get("claims") or []:
            if c.get("extract_failed") or c.get("label") == "extract_failed":
                claims_in.append(c)
                continue
            claims_in.append({k: v for k, v in c.items() if k not in {"label", "verify"}})
        verified = verify_claims(
            [c for c in claims_in if not c.get("extract_failed")],
            table,
            ex.get("pre_text"),
            ex.get("post_text"),
        )
        # stitch back extract_failed shells
        ef = [c for c in claims_in if c.get("extract_failed")]
        verified = verified + ef
        err_labels = [c.get("label") for c in verified if c.get("label") in ERROR]
        n = len(verified)
        n_excl = sum(1 for c in verified if c.get("label") in ABSTAIN)
        n_sup = sum(1 for c in verified if c.get("label") == "supported")
        denom = max(1, n - n_excl)
        cov = paragraph_coverage(r.get("commentary") or "", verified)
        r = {
            **r,
            "claims": verified,
            "n_claims": n,
            "claim_precision": n_sup / denom,
            "para_has_error": len(err_labels) > 0,
            "error_labels": err_labels,
            "reverify": "13",
            **cov,
        }
        out_lines.append(r)
    dst.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out_lines))
    print(f"wrote {dst} n={len(out_lines)}", flush=True)
    return dst


def main():
    for name in ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]:
        reverify_file(name)


if __name__ == "__main__":
    main()

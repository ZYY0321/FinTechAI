#!/usr/bin/env python3
"""16: full P1a re-label with V-tool (no text regen)."""
from __future__ import annotations

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from coverage import paragraph_coverage
from vtool import vtool_verify_claim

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
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
MODEL = "gpt-6-astra/azure_L/qwb"
WRITERS = ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]


def reverify_writer(name: str) -> Path:
    src = P1A / f"c1_{name}.jsonl"
    dst = P1A / f"c1_{name}_vtool16.jsonl"
    rows = [json.loads(l) for l in src.read_text().splitlines() if l.strip()]
    # resume: load done ids
    done = {}
    if dst.exists():
        for line in dst.read_text().splitlines():
            if line.strip():
                o = json.loads(line)
                done[o["id"]] = o
    pending = [r for r in rows if r["id"] not in done]
    print(f"=== {name} pending paras={len(pending)}/{len(rows)} workers={WORKERS} ===", flush=True)
    lock = threading.Lock()
    # rewrite file from done+new progressively via append of completed paras
    if not dst.exists():
        dst.write_text("")

    def _para(r):
        if r.get("extract_failed") or r.get("error"):
            out = {**r, "reverify": "vtool16"}
            return out
        ex = DATA.get(r["id"]) or {}
        table = ex.get("table") or ex.get("table_ori")
        pre, post = ex.get("pre_text"), ex.get("post_text")
        commentary = r.get("commentary") or ""
        verified = []
        for c in r.get("claims") or []:
            if c.get("extract_failed") or c.get("label") == "extract_failed":
                verified.append(c)
                continue
            claim = {k: v for k, v in c.items() if k not in {"label", "verify"}}
            try:
                vr = vtool_verify_claim(
                    claim,
                    table,
                    pre,
                    post,
                    commentary,
                    channel="gpt",
                    model=MODEL,
                )
            except Exception as e:
                vr = {"label": "unverifiable", "mode": "vtool_exception", "error": str(e)}
            verified.append({**claim, "label": vr.get("label"), "verify": vr})
        err_labels = [c.get("label") for c in verified if c.get("label") in ERROR]
        n = len(verified)
        n_excl = sum(1 for c in verified if c.get("label") in ABSTAIN)
        n_sup = sum(1 for c in verified if c.get("label") == "supported")
        denom = max(1, n - n_excl)
        cov = paragraph_coverage(commentary, verified)
        out = {
            **r,
            "claims": verified,
            "n_claims": n,
            "claim_precision": n_sup / denom,
            "para_has_error": len(err_labels) > 0,
            "error_labels": err_labels,
            "reverify": "vtool16",
            **cov,
        }
        with lock:
            with dst.open("a") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
        return out

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_para, r) for r in pending]
        n = 0
        for f in as_completed(futs):
            f.result()
            n += 1
            if n % 10 == 0 or n == len(pending):
                print(f"  [{name}] {n}/{len(pending)}", flush=True)
    print(f"wrote {dst}", flush=True)
    return dst


def main():
    # three writers concurrently (each with thread pool — cap outer to avoid overload)
    # run sequentially per writer but high inner workers, as nested pools explode
    for name in WRITERS:
        reverify_writer(name)


if __name__ == "__main__":
    main()

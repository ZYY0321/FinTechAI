#!/usr/bin/env python3
"""15 Probe A: recall on answer-wrong claims (ground-truth errors)."""
from __future__ import annotations

import json
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from verify import verify_claim
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
P1A = ROOT / "results" / "p1a"
OUT = ROOT / "results" / "j" / "probe_a"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
VTOOL_MODEL = "gpt-6-astra/azure_L/qwb"
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
SOFT_UNVER = {"unverifiable", "unverifiable_extract", "entity_unchecked"}


def _close(a, b, rel=0.01) -> bool:
    if a is None or b is None:
        return False
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    if abs(a - b) <= max(rel * abs(b), 1e-4):
        return True
    # percent / fraction
    if abs(a - b * 100) <= max(rel * abs(b * 100), 1e-4):
        return True
    if abs(a * 100 - b) <= max(rel * abs(b), 1e-4):
        return True
    return False


def collect_items() -> tuple[list[dict], dict]:
    items = []
    n_wrong = 0
    n_skip = 0
    for writer in ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]:
        path = P1A / f"c1_{writer}.jsonl"
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("answer_correct") is not False:
                continue
            n_wrong += 1
            guess = r.get("guess")
            hits = []
            for i, c in enumerate(r.get("claims") or []):
                if _close(c.get("value"), guess):
                    hits.append((i, c))
            if not hits:
                n_skip += 1
                continue
            # prefer derived if any
            hits.sort(key=lambda x: 0 if (x[1].get("claim_type") or "") == "derived" else 1)
            i, c = hits[0]
            items.append(
                {
                    "uid": f"{writer}|{r['id']}|{i}",
                    "writer": writer,
                    "id": r["id"],
                    "claim_index": i,
                    "guess": guess,
                    "gold": r.get("gold"),
                    "claim_type": c.get("claim_type") or "lookup",
                    "old_label": c.get("label"),
                    "claim": {k: v for k, v in c.items() if k not in {"label", "verify"}},
                    "commentary": r.get("commentary") or "",
                }
            )
    meta = {
        "n_wrong_paras": n_wrong,
        "n_located": len(items),
        "n_skipped_no_matching_claim": n_skip,
    }
    (OUT / "sample_meta.json").write_text(json.dumps(meta, indent=2))
    (OUT / "sample.json").write_text(json.dumps(items, ensure_ascii=False, indent=2))
    print(meta, flush=True)
    return items, meta


def run_pool(items: list[dict]) -> Path:
    path = OUT / "results.jsonl"
    done = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                o = json.loads(line)
                done[o["uid"]] = o
    pending = [it for it in items if it["uid"] not in done]
    print(f"probeA pending={len(pending)}/{len(items)} workers={WORKERS}", flush=True)
    lock = threading.Lock()

    def _one(it):
        ex = DATA.get(it["id"]) or {}
        table = ex.get("table") or ex.get("table_ori")
        pre, post = ex.get("pre_text"), ex.get("post_text")
        claim = it["claim"]
        try:
            rule = verify_claim(claim, table, pre, post)
        except Exception as e:
            rule = {"label": "error", "error": str(e)}
        try:
            vt = vtool_verify_claim(
                claim,
                table,
                pre,
                post,
                it.get("commentary") or "",
                channel="gpt",
                model=VTOOL_MODEL,
            )
        except Exception as e:
            vt = {"label": "error", "error": str(e)}
        row = {
            "uid": it["uid"],
            "writer": it["writer"],
            "id": it["id"],
            "claim_type": it["claim_type"],
            "guess": it["guess"],
            "gold": it["gold"],
            "old_label": it["old_label"],
            "claim_text": (claim.get("claim_text") or "")[:300],
            "rule_label": rule.get("label"),
            "vtool_label": vt.get("label"),
            "vtool_mode": vt.get("mode"),
            "rule": {k: v for k, v in rule.items() if k != "model"},
            "vtool": {k: v for k, v in vt.items() if k != "model"},
        }
        with lock:
            with path.open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_one, it) for it in pending]
        n = 0
        for f in as_completed(futs):
            f.result()
            n += 1
            if n % 20 == 0 or n == len(pending):
                print(f"  {n}/{len(pending)}", flush=True)
    return path


def _bucket(lab: str) -> str:
    if lab in ERROR:
        return "hard_error"
    if lab == "supported":
        return "supported"
    if lab in SOFT_UNVER or lab in {"error", None}:
        return "unverifiable"
    return "other"


def summarize(meta: dict) -> dict:
    rows = []
    for line in (OUT / "results.jsonl").read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    by = {r["uid"]: r for r in rows}
    rows = list(by.values())

    def stats(key: str, subset=None):
        rs = rows if subset is None else [r for r in rows if r.get("claim_type") == subset]
        n = len(rs)
        buckets = Counter(_bucket(r.get(key)) for r in rs)
        hard = buckets.get("hard_error", 0)
        return {
            "n": n,
            "hard_error": hard,
            "recall": hard / n if n else 0.0,
            "supported": buckets.get("supported", 0),
            "supported_rate": buckets.get("supported", 0) / n if n else 0.0,
            "unverifiable": buckets.get("unverifiable", 0),
            "unverifiable_rate": buckets.get("unverifiable", 0) / n if n else 0.0,
            "buckets": dict(buckets),
            "labels": dict(Counter(r.get(key) for r in rs)),
        }

    summary = {
        "meta": meta,
        "vtool_overall": stats("vtool_label"),
        "rule_overall": stats("rule_label"),
        "vtool_lookup": stats("vtool_label", "lookup"),
        "vtool_derived": stats("vtool_label", "derived"),
        "rule_lookup": stats("rule_label", "lookup"),
        "rule_derived": stats("rule_label", "derived"),
        "gate": {},
    }
    rec = summary["vtool_overall"]["recall"]
    if rec >= 0.70:
        verdict = "PASS_usable"
    elif rec >= 0.40:
        verdict = "BORDERLINE_lower_bound"
    else:
        verdict = "FAIL_disabled"
    summary["gate"] = {
        "vtool_recall": rec,
        "verdict": verdict,
        "criterion": ">=0.70 usable; 0.40-0.70 lower-bound; <0.40 report",
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def main():
    items, meta = collect_items()
    run_pool(items)
    summarize(meta)


if __name__ == "__main__":
    main()

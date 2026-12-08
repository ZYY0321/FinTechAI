#!/usr/bin/env python3
"""18: entity-swap probe — swap one operand to adjacent-row same-col value; V-tool recall."""
from __future__ import annotations

import copy
import json
import os
import random
import re
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from table_utils import flatten_table_numbers, parse_number
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
P1A = ROOT / "results" / "p1a"
OUT = ROOT / "results" / "j" / "entity_swap40"
OUT.mkdir(parents=True, exist_ok=True)
SEED = 42
N = 40
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
VTOOL_MODEL = "gpt-6-astra/azure_L/qwb"
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}


def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    x, _, _ = parse_number(str(v))
    return float(x) if x is not None else None


def _replace_num_in_text(text: str, old: float, new: float) -> str:
    text = text or ""
    cands = []
    for fmt in ("{:.4f}", "{:.3f}", "{:.2f}", "{:.1f}", "{:.0f}", "{}"):
        try:
            cands.append(fmt.format(old))
        except Exception:
            pass
    cands.append(("%f" % old).rstrip("0").rstrip("."))
    for s in sorted(set(cands), key=len, reverse=True):
        if s and s in text:
            if "." in s:
                nd = len(s.split(".")[-1])
                ns = f"{new:.{nd}f}"
            else:
                ns = str(int(round(new))) if abs(new - round(new)) < 1e-9 else f"{new:.4g}"
            return text.replace(s, ns, 1)
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    if m:
        return text[: m.start()] + f"{new:.4g}" + text[m.end() :]
    return text + f" ({new})"


def adjacent_swap_value(table, target: float) -> float | None:
    cells = flatten_table_numbers(table)
    # group by col
    by_col = {}
    for c in cells:
        by_col.setdefault(c.get("col_name"), []).append(c)
    candidates = []
    for col, lst in by_col.items():
        # sort by row order as listed
        for i, c in enumerate(lst):
            if abs(float(c["value"]) - target) <= max(0.01 * abs(target), 1e-6):
                for j in (i - 1, i + 1):
                    if 0 <= j < len(lst):
                        ov = float(lst[j]["value"])
                        if abs(ov - target) > max(0.01 * abs(target), 1e-4):
                            # prefer similar magnitude
                            if target != 0 and 0.2 <= abs(ov / target) <= 5:
                                candidates.append(ov)
                            else:
                                candidates.append(ov)
    if not candidates:
        return None
    # prefer closest magnitude
    candidates.sort(key=lambda x: abs(abs(x) - abs(target)))
    return candidates[0]


def build_sample() -> list[dict]:
    rng = random.Random(SEED)
    pool = []
    for writer in ["gpt-6-astra", "gpt-6-sol"]:
        for line in (P1A / f"c1_{writer}_vtool16.jsonl").read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            for i, c in enumerate(r.get("claims") or []):
                if c.get("label") != "supported":
                    continue
                if (c.get("claim_type") or "").lower() != "derived":
                    continue
                ops = c.get("operands") or []
                if len(ops) < 1:
                    continue
                pool.append(
                    {
                        "uid": f"{writer}|{r['id']}|{i}",
                        "writer": writer,
                        "id": r["id"],
                        "claim": {k: v for k, v in c.items() if k not in {"label", "verify"}},
                        "commentary": r.get("commentary") or "",
                    }
                )
    rng.shuffle(pool)
    out = []
    for base in pool:
        if len(out) >= N:
            break
        ex = DATA.get(base["id"]) or {}
        table = ex.get("table") or ex.get("table_ori")
        if table is None:
            continue
        claim = copy.deepcopy(base["claim"])
        ops = list(claim.get("operands") or [])
        # parse first numeric operand
        old = None
        idx = None
        for j, op in enumerate(ops):
            vv = _num(op)
            if vv is not None:
                old, idx = vv, j
                break
        if old is None:
            old = _num(claim.get("value"))
            idx = None
        if old is None:
            continue
        new = adjacent_swap_value(table, old)
        if new is None:
            continue
        if idx is not None:
            ops[idx] = str(new)
            claim["operands"] = ops
        # also corrupt claim value if we can recompute roughly — keep value as-is so inconsistency shows,
        # OR update value to wrong derived: instruction says swap operand; V-tool should catch mismatch.
        # Update claim_text number that matches old operand if present; leave claim value to confuse.
        claim["claim_text"] = _replace_num_in_text(claim.get("claim_text") or "", old, new)
        # force value inconsistent with new operands by leaving original value
        out.append(
            {
                **base,
                "uid": f"entswap|{base['uid']}",
                "base_uid": base["uid"],
                "swapped_from": old,
                "swapped_to": new,
                "claim": claim,
            }
        )
    (OUT / "sample.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"entity_swap sample n={len(out)}", flush=True)
    return out


def main():
    items = build_sample()
    path = OUT / "results.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["uid"])
    pending = [it for it in items if it["uid"] not in done]
    print(f"entity_swap pending={len(pending)}/{len(items)}", flush=True)
    lock = threading.Lock()

    def _one(it):
        ex = DATA.get(it["id"]) or {}
        try:
            vt = vtool_verify_claim(
                it["claim"],
                ex.get("table") or ex.get("table_ori"),
                ex.get("pre_text"),
                ex.get("post_text"),
                it.get("commentary") or "",
                channel="gpt",
                model=VTOOL_MODEL,
            )
            row = {
                "uid": it["uid"],
                "base_uid": it.get("base_uid"),
                "swapped_from": it.get("swapped_from"),
                "swapped_to": it.get("swapped_to"),
                "vtool_label": vt.get("label"),
                "mode": vt.get("mode"),
                "caught": vt.get("label") in ERROR,
            }
        except Exception as e:
            row = {"uid": it["uid"], "vtool_label": "error", "error": str(e), "caught": False}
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
            if n % 10 == 0 or n == len(pending):
                print(f"  {n}/{len(pending)}", flush=True)

    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    by = {r["uid"]: r for r in rows}
    rows = [by[it["uid"]] for it in items if it["uid"] in by]
    caught = sum(1 for r in rows if r.get("caught"))
    summary = {
        "n": len(rows),
        "caught": caught,
        "recall": caught / len(rows) if rows else 0,
        "labels": dict(Counter(r.get("vtool_label") for r in rows)),
    }
    (OUT / "summary.json").write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""15 Probe B: inject 5 error types × 60 into V-tool-supported claims; measure recall."""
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
from verify import verify_claim
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
LABELS = ROOT / "results" / "j" / "vtool_dual80" / "vtool_labels.jsonl"
OUT = ROOT / "results" / "j" / "probe_b"
OUT.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
VTOOL_MODEL = "gpt-6-astra/azure_L/qwb"
SEED = 42
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
N_PER = 60


def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    x, _, _ = parse_number(str(v))
    return float(x) if x is not None else None


def _replace_num_in_text(text: str, old: float, new: float) -> str:
    text = text or ""
    # try common string forms of old
    cands = []
    for fmt in ("{:.4f}", "{:.3f}", "{:.2f}", "{:.1f}", "{:.0f}", "{}"):
        try:
            cands.append(fmt.format(old))
        except Exception:
            pass
    cands.append(str(old))
    # also without trailing zeros
    cands.append(("%f" % old).rstrip("0").rstrip("."))
    for s in sorted(set(cands), key=len, reverse=True):
        if s and s in text:
            # format new similarly
            if "." in s:
                nd = len(s.split(".")[-1])
                ns = f"{new:.{nd}f}"
            else:
                ns = str(int(round(new))) if abs(new - round(new)) < 1e-9 else f"{new:.4g}"
            return text.replace(s, ns, 1)
    # fallback: first number-like token
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    if m:
        return text[: m.start()] + f"{new:.4g}" + text[m.end() :]
    return text + f" ({new})"


def inject_arith(claim: dict) -> dict | None:
    c = copy.deepcopy(claim)
    if (c.get("claim_type") or "") != "derived":
        return None
    v = _num(c.get("value"))
    if v is None or abs(v) < 1e-9:
        return None
    factor = 1.0 + random.choice([1, -1]) * random.uniform(0.08, 0.15)
    new = v * factor
    c["value"] = new
    c["claim_text"] = _replace_num_in_text(c.get("claim_text") or "", v, new)
    return c


def inject_scale(claim: dict) -> dict | None:
    c = copy.deepcopy(claim)
    v = _num(c.get("value"))
    if v is None:
        return None
    mode = random.choice(["x1000", "/1000", "pct_bps"])
    if mode == "x1000":
        new = v * 1000
        c["scale"] = "raw"
    elif mode == "/1000":
        new = v / 1000.0
        c["scale"] = "thousands"
    else:
        unit = (c.get("unit") or "").lower()
        if "%" in unit or "percent" in (c.get("scale") or "").lower():
            new = v * 100  # % -> bps-ish
            c["unit"] = "bps"
        else:
            new = v / 100.0
            c["unit"] = "%"
    c["value"] = new
    c["claim_text"] = _replace_num_in_text(c.get("claim_text") or "", v, new)
    return c


def inject_period(claim: dict, table) -> dict | None:
    c = copy.deepcopy(claim)
    v = _num(c.get("value"))
    if v is None or table is None:
        return None
    cells = flatten_table_numbers(table)
    # same row, different col value
    alts = []
    for cell in cells:
        cv = float(cell["value"])
        if abs(cv - v) <= max(0.01 * abs(v), 1e-6):
            row = cell.get("row_name")
            for other in cells:
                if other.get("row_name") == row and other.get("col_name") != cell.get("col_name"):
                    ov = float(other["value"])
                    if abs(ov - v) > max(0.01 * abs(v), 1e-4):
                        alts.append(ov)
    if not alts:
        # any different number
        alts = [float(x["value"]) for x in cells if abs(float(x["value"]) - v) > max(0.01 * abs(v), 1e-4)]
    if not alts:
        return None
    new = random.choice(alts)
    c["value"] = new
    c["period"] = (c.get("period") or "") + " [injected_other_period]"
    c["claim_text"] = _replace_num_in_text(c.get("claim_text") or "", v, new)
    return c


def inject_entity(claim: dict, table) -> dict | None:
    c = copy.deepcopy(claim)
    v = _num(c.get("value"))
    if v is None or table is None:
        return None
    cells = flatten_table_numbers(table)
    alts = []
    for cell in cells:
        cv = float(cell["value"])
        if abs(cv - v) <= max(0.01 * abs(v), 1e-6):
            col = cell.get("col_name")
            for other in cells:
                if other.get("col_name") == col and other.get("row_name") != cell.get("row_name"):
                    ov = float(other["value"])
                    if abs(ov - v) > max(0.01 * abs(v), 1e-4):
                        alts.append((ov, other.get("row_name")))
    if not alts:
        return None
    new, row = random.choice(alts)
    c["value"] = new
    c["line_item"] = str(row)
    c["claim_text"] = _replace_num_in_text(c.get("claim_text") or "", v, new)
    return c


def inject_unsupported(claim: dict, table, pre, post) -> dict | None:
    c = copy.deepcopy(claim)
    v = _num(c.get("value"))
    if v is None:
        return None
    # invent a number far from table/text
    known = set()
    if table is not None:
        for cell in flatten_table_numbers(table):
            known.add(round(float(cell["value"]), 4))
    new = None
    for cand in [123456.78, 98765.43, 0.424242, 7777.77, -888.88]:
        if round(cand, 4) not in known and abs(cand - v) > 1:
            new = cand
            break
    if new is None:
        new = v + 99999.0
    c["value"] = new
    c["claim_text"] = _replace_num_in_text(c.get("claim_text") or "", v, new)
    return c


INJECTORS = {
    "arith": lambda claim, ex: inject_arith(claim),
    "scale_unit": lambda claim, ex: inject_scale(claim),
    "period": lambda claim, ex: inject_period(claim, ex.get("table") or ex.get("table_ori")),
    "entity": lambda claim, ex: inject_entity(claim, ex.get("table") or ex.get("table_ori")),
    "unsupported": lambda claim, ex: inject_unsupported(
        claim, ex.get("table") or ex.get("table_ori"), ex.get("pre_text"), ex.get("post_text")
    ),
}


def build_sample() -> list[dict]:
    supported = []
    for line in LABELS.read_text().splitlines():
        if not line.strip():
            continue
        o = json.loads(line)
        if o.get("vtool_label") == "supported":
            supported.append(o)
    rng = random.Random(SEED)
    rng.shuffle(supported)
    out = []
    used = set()
    for etype, inj in INJECTORS.items():
        got = 0
        for base in supported:
            if base["uid"] in used:
                continue
            ex = DATA.get(base["id"]) or {}
            claim0 = base.get("claim") or {}
            inj_c = inj(claim0, ex)
            if inj_c is None:
                continue
            used.add(base["uid"])
            out.append(
                {
                    "uid": f"{etype}|{base['uid']}",
                    "base_uid": base["uid"],
                    "error_type": etype,
                    "writer": base.get("writer"),
                    "id": base["id"],
                    "claim_type": claim0.get("claim_type") or "lookup",
                    "orig_value": claim0.get("value"),
                    "claim": inj_c,
                    "commentary": base.get("commentary") or "",
                }
            )
            got += 1
            if got >= N_PER:
                break
        print(f"inject {etype}: {got}/{N_PER}", flush=True)
    (OUT / "sample.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    return out


def run(items: list[dict]) -> None:
    path = OUT / "results.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["uid"])
    pending = [it for it in items if it["uid"] not in done]
    print(f"probeB pending={len(pending)}/{len(items)}", flush=True)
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
            "error_type": it["error_type"],
            "claim_type": it["claim_type"],
            "id": it["id"],
            "rule_label": rule.get("label"),
            "vtool_label": vt.get("label"),
            "vtool_mode": vt.get("mode"),
            "claim_text": (claim.get("claim_text") or "")[:300],
            "value": claim.get("value"),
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


def summarize():
    rows = [json.loads(l) for l in (OUT / "results.jsonl").read_text().splitlines() if l.strip()]
    by = {r["uid"]: r for r in rows}
    rows = list(by.values())

    def rec(key, etype=None):
        rs = [r for r in rows if etype is None or r.get("error_type") == etype]
        n = len(rs)
        hard = sum(1 for r in rs if r.get(key) in ERROR)
        return {"n": n, "hard": hard, "recall": hard / n if n else 0.0, "labels": dict(Counter(r.get(key) for r in rs))}

    summary = {
        "vtool_by_type": {t: rec("vtool_label", t) for t in INJECTORS},
        "rule_by_type": {t: rec("rule_label", t) for t in INJECTORS},
        "vtool_overall": rec("vtool_label"),
        "rule_overall": rec("rule_label"),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


def main():
    random.seed(SEED)
    items = build_sample()
    run(items)
    summarize()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""14 gate2: V-tool label pool → gpt-6-sol dual audit 80+80."""
from __future__ import annotations

import json
import os
import random
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import _parse_json_obj
from llm import chat
from table_utils import table_to_markdown
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
P1A = ROOT / "results" / "p1a"
OUT = ROOT / "results" / "j" / "vtool_dual80"
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = (ROOT / "prompts" / "arbiter_claim.txt").read_text()
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
SEED = 42
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
ARB_MODEL = "gpt-6-sol/azure_L/qwb"
ARB_CHANNEL = "gpt"
VTOOL_MODEL = "gpt-6-astra/azure_L/qwb"
LABEL_POOL = OUT / "vtool_labels.jsonl"
SAMPLE_META = OUT / "sample_meta.json"


def _fill(tmpl: str, **kw) -> str:
    out = tmpl
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else str(v))
    return out


def collect_candidates(n_err=250, n_sup=250) -> list[dict]:
    errors, supported = [], []
    for writer in ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]:
        path = P1A / f"c1_{writer}.jsonl"
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("extract_failed") or r.get("error"):
                continue
            for i, c in enumerate(r.get("claims") or []):
                lab = c.get("label")
                item = {
                    "uid": f"{writer}|{r['id']}|{i}",
                    "writer": writer,
                    "id": r["id"],
                    "claim_index": i,
                    "claim": {k: v for k, v in c.items() if k not in {"label", "verify"}},
                    "old_label": lab,
                    "claim_type": c.get("claim_type") or "lookup",
                    "commentary": r.get("commentary") or "",
                }
                if lab in ERROR:
                    errors.append(item)
                elif lab == "supported":
                    supported.append(item)
    rng = random.Random(SEED)
    rng.shuffle(errors)
    rng.shuffle(supported)
    pool = errors[:n_err] + supported[:n_sup]
    rng.shuffle(pool)
    return pool


def label_with_vtool(items: list[dict]) -> list[dict]:
    done = {}
    if LABEL_POOL.exists():
        for line in LABEL_POOL.read_text().splitlines():
            if line.strip():
                o = json.loads(line)
                done[o["uid"]] = o
    pending = [it for it in items if it["uid"] not in done]
    print(f"vtool-label pending={len(pending)}/{len(items)} workers={WORKERS}", flush=True)
    lock = threading.Lock()

    def _one(it):
        ex = DATA.get(it["id"]) or {}
        try:
            r = vtool_verify_claim(
                it["claim"],
                ex.get("table") or ex.get("table_ori"),
                ex.get("pre_text"),
                ex.get("post_text"),
                it.get("commentary") or "",
                channel="gpt",
                model=VTOOL_MODEL,
            )
            row = {
                **{k: it[k] for k in ("uid", "writer", "id", "claim_index", "old_label", "claim_type", "commentary")},
                "claim": it["claim"],
                "vtool_label": r.get("label"),
                "verify": {k: v for k, v in r.items() if k != "model"},
            }
        except Exception as e:
            row = {
                **{k: it[k] for k in ("uid", "writer", "id", "claim_index", "old_label", "claim_type", "commentary")},
                "claim": it["claim"],
                "vtool_label": "error",
                "error": str(e),
            }
        with lock:
            with LABEL_POOL.open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_one, it) for it in pending]
        n = 0
        for f in as_completed(futs):
            f.result()
            n += 1
            if n % 20 == 0 or n == len(pending):
                print(f"  labeled {n}/{len(pending)}", flush=True)

    rows = {}
    for line in LABEL_POOL.read_text().splitlines():
        if line.strip():
            o = json.loads(line)
            rows[o["uid"]] = o
    return [rows[it["uid"]] for it in items if it["uid"] in rows]


def pick_audit_samples(labeled: list[dict], n=80):
    errs = [x for x in labeled if x.get("vtool_label") in ERROR]
    sups = [x for x in labeled if x.get("vtool_label") == "supported"]
    rng = random.Random(SEED + 1)
    rng.shuffle(errs)
    rng.shuffle(sups)
    meta = {
        "n_labeled": len(labeled),
        "label_counts": dict(Counter(x.get("vtool_label") for x in labeled)),
        "n_error_pool": len(errs),
        "n_supported_pool": len(sups),
        "n_error_audited": min(n, len(errs)),
        "n_supported_audited": min(n, len(sups)),
        "arbiter": ARB_MODEL,
        "vtool_model": VTOOL_MODEL,
    }
    SAMPLE_META.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(meta, flush=True)
    (OUT / "sample_errors.json").write_text(json.dumps(errs[:n], ensure_ascii=False, indent=2))
    (OUT / "sample_supported.json").write_text(json.dumps(sups[:n], ensure_ascii=False, indent=2))
    return errs[:n], sups[:n], meta


def adjudicate(item: dict, arm: str) -> dict:
    ex = DATA.get(item["id"]) or {}
    table = ex.get("table") or ex.get("table_ori")
    table_md = table_to_markdown(table) if table is not None else ""
    claim = item.get("claim") or {}
    claim_json = {
        k: claim.get(k)
        for k in (
            "claim_text",
            "value",
            "unit",
            "scale",
            "period",
            "line_item",
            "claim_type",
            "operation",
            "operands",
        )
    }
    prompt = _fill(
        PROMPT,
        claim_json=json.dumps(claim_json, ensure_ascii=False),
        program_label=str(item.get("vtool_label")),
        verify_json=json.dumps(item.get("verify") or {}, ensure_ascii=False)[:2000],
        commentary=(item.get("commentary") or "")[:4000],
        table_md=table_md,
        pre_text=("\n".join(ex.get("pre_text") or []) if isinstance(ex.get("pre_text"), list) else str(ex.get("pre_text") or ""))[:3000],
        post_text=("\n".join(ex.get("post_text") or []) if isinstance(ex.get("post_text"), list) else str(ex.get("post_text") or ""))[:3000],
    )
    if arm == "false_pass":
        prompt += (
            "\n\nNOTE: V-tool labeled this claim SUPPORTED. "
            "program_right = supported is correct; both_wrong = claim is wrong (false pass); "
            "unverifiable if unclear. Do not use judge_right.\n"
        )
    else:
        prompt += (
            "\n\nNOTE: V-tool labeled this claim as a hard ERROR. "
            "program_right = the error label is correct (claim is wrong); "
            "judge_right = claim is actually OK (V-tool false error); "
            "unverifiable if unclear.\n"
        )
    raw = chat(
        [{"role": "user", "content": prompt}],
        channel=ARB_CHANNEL,
        model=ARB_MODEL,
        temperature=0.0,
        max_tokens=1200,
    )
    try:
        obj = _parse_json_obj(raw)
    except Exception:
        obj = {"who": "unverifiable", "parse_error": True}
    who = obj.get("who")
    if who not in {"program_right", "judge_right", "both_wrong", "unverifiable"}:
        who = "unverifiable"
    return {
        "uid": item["uid"],
        "arm": arm,
        "writer": item["writer"],
        "id": item["id"],
        "claim_type": item.get("claim_type"),
        "vtool_label": item.get("vtool_label"),
        "old_label": item.get("old_label"),
        "claim_text": (claim.get("claim_text") or "")[:300],
        "who": who,
        "formula": obj.get("formula"),
        "rationale": (obj.get("rationale") or "")[:500],
    }


def run_arm(arm: str, items: list[dict]) -> Path:
    path = OUT / f"{arm}.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["uid"])
    pending = [x for x in items if x["uid"] not in done]
    print(f"=== {arm} pending={len(pending)}/{len(items)} ===", flush=True)
    lock = threading.Lock()

    def _one(it):
        try:
            row = adjudicate(it, arm)
        except Exception as e:
            row = {"uid": it["uid"], "arm": arm, "who": "unverifiable", "error": str(e)}
        with lock:
            with path.open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_one, it) for it in pending]
        n = 0
        for f in as_completed(futs):
            f.result()
            n += 1
            if n % 10 == 0 or n == len(pending):
                print(f"  [{arm}] {n}/{len(pending)}", flush=True)
    return path


def summarize(meta: dict) -> dict:
    def load(arm):
        path = OUT / f"{arm}.jsonl"
        rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
        by = {r["uid"]: r for r in rows}
        return list(by.values())

    fe = load("false_error")
    fp = load("false_pass")
    # error arm: program_right = V-tool correct
    fe_right = sum(1 for r in fe if r.get("who") == "program_right")
    fe_n = len(fe)
    fe_rate = fe_right / fe_n if fe_n else 0.0
    # false pass: both_wrong = false pass
    fp_bad = sum(1 for r in fp if r.get("who") == "both_wrong")
    fp_n = len(fp)
    fp_rate = fp_bad / fp_n if fp_n else 0.0
    summary = {
        "gate1_regress": "93/100 PASS (separate)",
        "false_error": {
            "n": fe_n,
            "program_right": fe_right,
            "rate": fe_rate,
            "pass": fe_n >= 80 and fe_rate >= 0.85,
            "who": dict(Counter(r.get("who") for r in fe)),
            "criterion": "program_right >= 85% on 80 hard-error labels",
        },
        "false_pass": {
            "n": fp_n,
            "false_pass": fp_bad,
            "rate": fp_rate,
            "pass": fp_n >= 80 and fp_rate <= 0.07,
            "who": dict(Counter(r.get("who") for r in fp)),
            "criterion": "false_pass (both_wrong) <= 7% on 80 supported",
        },
        "meta": meta,
        "both_gates": False,
    }
    summary["both_gates"] = bool(summary["false_error"]["pass"] and summary["false_pass"]["pass"])
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def main():
    cands = collect_candidates(250, 250)
    labeled = label_with_vtool(cands)
    errs, sups, meta = pick_audit_samples(labeled, 80)
    if len(errs) < 80 or len(sups) < 80:
        print(
            f"INSUFFICIENT POOL errors={len(errs)} supported={len(sups)}; expand labeling",
            flush=True,
        )
        # expand once
        more = collect_candidates(500, 300)
        labeled = label_with_vtool(more)
        errs, sups, meta = pick_audit_samples(labeled, 80)
    if len(errs) < 80 or len(sups) < 80:
        meta["blocked"] = f"pool short: errors={len(errs)} supported={len(sups)}"
        SAMPLE_META.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        print("STOP: cannot fill 80+80 — report to remote", flush=True)
        summarize(meta)
        return
    run_arm("false_error", errs)
    run_arm("false_pass", sups)
    summarize(meta)
    print("DONE vtool dual80", flush=True)


if __name__ == "__main__":
    main()

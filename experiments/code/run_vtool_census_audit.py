#!/usr/bin/env python3
"""15: census all 12 V-tool hard errors + audit 80 supported with gpt-6-sol."""
from __future__ import annotations

import json
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import _parse_json_obj
from llm import chat
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
DUAL = ROOT / "results" / "j" / "vtool_dual80"
OUT = ROOT / "results" / "j" / "vtool_census15"
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = (ROOT / "prompts" / "arbiter_claim.txt").read_text()
WORKERS = int(os.environ.get("VTOOL_WORKERS", "16"))
ARB_MODEL = "gpt-6-sol/azure_L/qwb"


def _fill(tmpl: str, **kw) -> str:
    out = tmpl
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else str(v))
    return out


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
            "\n\nNOTE: V-tool labeled SUPPORTED. "
            "program_right=supported correct; both_wrong=false pass; unverifiable if unclear.\n"
        )
    else:
        prompt += (
            "\n\nNOTE: V-tool labeled HARD ERROR. "
            "program_right=error correct; judge_right=false error (claim OK); unverifiable if unclear.\n"
        )
    raw = chat(
        [{"role": "user", "content": prompt}],
        channel="gpt",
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
        "writer": item.get("writer"),
        "id": item["id"],
        "claim_type": item.get("claim_type"),
        "vtool_label": item.get("vtool_label"),
        "who": who,
        "formula": obj.get("formula"),
        "rationale": (obj.get("rationale") or "")[:500],
        "claim_text": (claim.get("claim_text") or "")[:300],
    }


def run_arm(arm: str, items: list[dict]) -> list[dict]:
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
        return row

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_one, it) for it in pending]
        for i, f in enumerate(as_completed(futs), 1):
            f.result()
            if i % 10 == 0 or i == len(pending):
                print(f"  [{arm}] {i}/{len(pending)}", flush=True)
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return list({r["uid"]: r for r in rows}.values())


def main():
    errs = json.loads((DUAL / "sample_errors.json").read_text())
    sups = json.loads((DUAL / "sample_supported.json").read_text())
    fe = run_arm("hard_error_census", errs)
    fp = run_arm("false_pass80", sups)
    fe_right = sum(1 for r in fe if r.get("who") == "program_right")
    fp_bad = sum(1 for r in fp if r.get("who") == "both_wrong")
    summary = {
        "hard_error_census": {
            "n": len(fe),
            "program_right": fe_right,
            "rate": fe_right / len(fe) if fe else 0,
            "who": dict(Counter(r.get("who") for r in fe)),
        },
        "false_pass80": {
            "n": len(fp),
            "false_pass": fp_bad,
            "rate": fp_bad / len(fp) if fp else 0,
            "pass_leq_7pct": (fp_bad / len(fp) if fp else 1) <= 0.07,
            "who": dict(Counter(r.get("who") for r in fp)),
        },
        "arbiter": ARB_MODEL,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

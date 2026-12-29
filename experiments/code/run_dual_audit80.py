#!/usr/bin/env python3
"""13 dual audit: all hard-errors (≤80) + 80 supported, gpt-6-astra arbiter."""
from __future__ import annotations

import json
import os
import random
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import _parse_json_obj
from llm import chat
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
P1A = ROOT / "results" / "p1a"
OUT = ROOT / "results" / "p1a" / "dual_audit13"
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = (ROOT / "prompts" / "arbiter_claim.txt").read_text()
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
CHANNEL = "gpt"
MODEL = "gpt-6-astra/azure_L/qwb"
WORKERS = int(os.environ.get("ARB_WORKERS", "8"))
SEED = 42


def _fill(tmpl: str, **kw) -> str:
    out = tmpl
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else str(v))
    return out


def collect_pool():
    errors, supported = [], []
    for writer in ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]:
        path = P1A / f"c1_{writer}_reverify13.jsonl"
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
                    "claim": c,
                    "program_label": lab,
                    "claim_type": c.get("claim_type") or "lookup",
                    "commentary": r.get("commentary") or "",
                }
                if lab in ERROR:
                    errors.append(item)
                elif lab == "supported":
                    supported.append(item)
    random.seed(SEED)
    random.shuffle(supported)
    supported = supported[:80]
    # take ALL errors (may be <80)
    meta = {
        "n_error_pool": len(errors),
        "n_error_audited": len(errors),
        "n_supported_audited": len(supported),
        "note": "error pool <80 after fix13; audit all hard-errors",
    }
    (OUT / "sample_meta.json").write_text(json.dumps(meta, indent=2))
    (OUT / "sample_errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2))
    (OUT / "sample_supported.json").write_text(json.dumps(supported, ensure_ascii=False, indent=2))
    print(meta, flush=True)
    return errors, supported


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
    # For false-pass arm, program says supported — still ask who is right
    # Map: program_right means program label correct
    prompt = _fill(
        PROMPT,
        claim_json=json.dumps(claim_json, ensure_ascii=False),
        program_label=str(item.get("program_label")),
        verify_json=json.dumps(claim.get("verify") or {}, ensure_ascii=False)[:2000],
        commentary=(item.get("commentary") or "")[:4000],
        table_md=table_md,
        pre_text=("\n".join(ex.get("pre_text") or []) if isinstance(ex.get("pre_text"), list) else str(ex.get("pre_text") or ""))[:3000],
        post_text=("\n".join(ex.get("post_text") or []) if isinstance(ex.get("post_text"), list) else str(ex.get("post_text") or ""))[:3000],
    )
    if arm == "false_pass":
        prompt += (
            "\n\nNOTE: The program labeled this claim SUPPORTED. "
            "If the number is actually wrong, answer who=judge_right is inappropriate; "
            "use who=program_right only if supported is correct; "
            "use who=both_wrong if the claim is wrong (false pass).\n"
            "Clarify: program_right=supported is correct; both_wrong=claim is erroneous (false pass); "
            "judge_right unused here; unverifiable if unclear.\n"
        )
    raw = chat(
        [{"role": "user", "content": prompt}],
        channel=CHANNEL,
        model=MODEL,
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
    # normalize false_pass vocabulary
    if arm == "false_pass":
        # both_wrong => false pass (claim bad, program said supported)
        # program_right => true support
        pass
    return {
        "uid": item["uid"],
        "arm": arm,
        "writer": item["writer"],
        "id": item["id"],
        "claim_type": item.get("claim_type"),
        "program_label": item.get("program_label"),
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


def main():
    errors, supported = collect_pool()
    run_arm("false_error", errors)  # program said error — is program right?
    run_arm("false_pass", supported)  # program said supported — false pass?
    print("DONE dual audit", flush=True)


if __name__ == "__main__":
    main()

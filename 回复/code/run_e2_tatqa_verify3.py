"""E2: re-verify TAT-QA200 with V-tool / v2a / v2b. Resume-safe per writer."""
from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import gate_v2a as v2a
from coverage import paragraph_coverage
from gate_v2_interpret import v2_verify_claim
from vtool import vtool_verify_claim

ROOT = Path(__file__).resolve().parents[1]
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample_tatqa200_seed42.json").read_text())}
SRC_DIR = ROOT / "results" / "e2" / "tatqa200"
OUT_DIR = SRC_DIR
OUT_DIR.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("VTOOL_WORKERS", "8"))
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}


def out_path(name: str) -> Path:
    return OUT_DIR / f"c1_{name}_verify3.jsonl"


def load_done(path: Path) -> set[str]:
    done = set()
    if not path.exists():
        return done
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                done.add(json.loads(line)["id"])
            except Exception:
                pass
    return done


def process_para(r: dict) -> dict:
    if r.get("extract_failed") or r.get("error"):
        return {**r, "verify3": "skipped"}
    ex = DATA.get(r["id"]) or {}
    table = ex.get("table") or ex.get("table_ori")
    if isinstance(table, dict):
        table = table.get("table") or table
    pre, post = ex.get("pre_text"), ex.get("post_text")
    commentary = r.get("commentary") or ""
    verified = []
    for c in r.get("claims") or []:
        if c.get("extract_failed") or c.get("label") == "extract_failed":
            verified.append(
                {**c, "label_vtool": c.get("label"), "label_v2a": c.get("label"), "label_v2b": c.get("label")}
            )
            continue
        try:
            vt = vtool_verify_claim(c, table, pre, post, commentary)
            v2a_r = v2a.redecide_from_stored_verify(c, vt, table=table)
            v2b_r = v2_verify_claim(
                c, table, pre, post, commentary=commentary, fallback_label=vt.get("label")
            )
        except Exception as e:  # noqa: BLE001
            lab = c.get("label") or "unverifiable_extract"
            verified.append(
                {
                    **c,
                    "label_vtool": lab,
                    "label_v2a": lab,
                    "label_v2b": lab,
                    "verify3_error": str(e),
                    "label": lab,
                }
            )
            continue
        verified.append(
            {
                **c,
                "verify_vtool": vt,
                "label_vtool": vt.get("label"),
                "label_v2a": v2a_r.get("label"),
                "label_v2b": v2b_r.get("label"),
                "verify_v2b": {"mode": v2b_r.get("mode"), "rules_id": v2b_r.get("rules_id")},
                "label": vt.get("label"),
            }
        )

    def para_err(key: str) -> bool:
        return any(c.get(key) in ERROR for c in verified)

    cov = paragraph_coverage(commentary, verified)
    return {
        **r,
        "claims": verified,
        "para_has_error_vtool": para_err("label_vtool"),
        "para_has_error_v2a": para_err("label_v2a"),
        "para_has_error_v2b": para_err("label_v2b"),
        "para_has_error": para_err("label_vtool"),
        **cov,
        "verify3": "done",
        "n_claims": len(verified),
        "dataset": "tatqa",
    }


def run_writer(name: str) -> None:
    src = SRC_DIR / f"c1_{name}.jsonl"
    dst = out_path(name)
    rows = [json.loads(l) for l in src.read_text().splitlines() if l.strip()]
    done = load_done(dst)
    pending = [r for r in rows if r["id"] not in done]
    print(f"=== tatqa verify3 {name} pending={len(pending)}/{len(rows)} workers={WORKERS} ===", flush=True)
    if not pending:
        return
    if not dst.exists():
        dst.write_text("")
    lock = threading.Lock()
    finished = {"n": 0}

    def _one(r):
        out = process_para(r)
        with lock:
            with dst.open("a") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            finished["n"] += 1
            n = finished["n"]
        print(
            f"  [tatqa {name}] {n}/{len(pending)} {str(r['id'])[:12]} "
            f"vtool_err={out.get('para_has_error_vtool')} v2a={out.get('para_has_error_v2a')} "
            f"v2b={out.get('para_has_error_v2b')}",
            flush=True,
        )

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(_one, r) for r in pending]
        for fut in as_completed(futs):
            fut.result()


def main() -> None:
    names = sys.argv[1:] or ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]
    for name in names:
        src = SRC_DIR / f"c1_{name}.jsonl"
        if not src.exists():
            print(f"skip missing {src}", flush=True)
            continue
        run_writer(name)


if __name__ == "__main__":
    main()

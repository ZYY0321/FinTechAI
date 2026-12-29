"""E2 FinQA-400 (seed43): C1 × 3 writers. Verify later after E1 freeze (26)."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# reuse p1a helpers
import run_p1a as p1a

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sample400_seed43.json"
OUT_DIR = ROOT / "results" / "e2" / "finqa400"
OUT_DIR.mkdir(parents=True, exist_ok=True)
WORKERS = int(os.environ.get("P1A_WORKERS", "12"))


def out_path(model_name: str) -> Path:
    return OUT_DIR / f"c1_{model_name}.jsonl"


def fail_path(model_name: str) -> Path:
    return OUT_DIR / f"c1_{model_name}_failures.jsonl"


def run_model(m: dict, samples: list[dict], workers: int) -> None:
    path = out_path(m["name"])
    fpath = fail_path(m["name"])
    done = p1a.load_done(path)
    pending = [ex for ex in samples if ex["id"] not in done]
    print(
        f"=== E2 {m['name']} done={len(done)}/{len(samples)} pending={len(pending)} "
        f"workers={workers} ===",
        flush=True,
    )
    if not pending:
        return
    write_lock = threading.Lock()
    finished = {"n": 0}

    def _one(ex: dict) -> None:
        sid = ex["id"]
        try:
            row = p1a.process_one(ex, m)
            tag = (
                "extract_failed"
                if row.get("extract_failed")
                else f"ans={row.get('answer_correct')} para_err={row.get('para_has_error')} "
                f"cov={row.get('para_coverage', 0):.2f} claims={row.get('n_claims')}"
            )
        except Exception as e:  # noqa: BLE001
            row = {
                "id": sid,
                "index": ex.get("index"),
                "model": m["name"],
                "error": str(e),
                "traceback": traceback.format_exc(),
            }
            tag = f"FAIL {e}"
            with write_lock:
                with fpath.open("a") as ff:
                    ff.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"  [{m['name']}] {sid} {tag}", flush=True)
            return
        with write_lock:
            with path.open("a") as fo:
                fo.write(json.dumps(row, ensure_ascii=False) + "\n")
            finished["n"] += 1
            n = finished["n"]
        print(f"  [{m['name']}] {n}/{len(pending)} {sid} {tag}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex_pool:
        futs = [ex_pool.submit(_one, ex) for ex in pending]
        for fut in as_completed(futs):
            fut.result()


def main() -> None:
    samples = json.loads(DATA.read_text())
    assert len(samples) == 400, len(samples)
    names = sys.argv[1:] or [m["name"] for m in p1a.MODELS]
    models = [m for m in p1a.MODELS if m["name"] in names]
    t0 = time.time()
    # run models sequentially to avoid channel stampede; each model is internally threaded
    for m in models:
        run_model(m, samples, WORKERS)
    print(f"E2 finqa400 wall={time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()

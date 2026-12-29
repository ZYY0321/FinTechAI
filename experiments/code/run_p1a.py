#!/usr/bin/env python3
"""P1a: C1 × 3 models × 200 samples — parallel models + threaded samples (09)."""
from __future__ import annotations

import json
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents import extract_claims, generate_c1
from answer import answer_correct
from coverage import paragraph_coverage
from table_utils import table_to_markdown
from verify import verify_claims

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sample200.json"
OUT_DIR = ROOT / "results" / "p1a"
OUT_DIR.mkdir(parents=True, exist_ok=True)

MODELS = [
    {"name": "gpt-6-astra", "channel": "gpt", "model": "gpt-6-astra/azure_L/qwb"},
    {"name": "opus-5-5", "channel": "fableo", "model": "claude-opus-5-5/anthropic_L/sfo"},
    {"name": "gpt-6-sol", "channel": "gpt", "model": "gpt-6-sol/azure_L/qwb"},
]

# Extractor: prefer fableo; fableg is backup (fablen chat → 500 不可用)
EXTRACT_POOL = [
    {"channel": "fableo", "model": "claude-fable-5-2/anthropic_L/sfo"},
    {"channel": "fableg", "model": "claude-fable-5-2/anthropic_L/sfg"},
]
_EXTRACTOR_FILE = ROOT / "results" / "p1a" / "EXTRACTOR.json"
if _EXTRACTOR_FILE.exists():
    base = json.loads(_EXTRACTOR_FILE.read_text())
    # keep prompt meta; pool overrides channel/model at call time
    EXTRACT_META = base
else:
    EXTRACT_META = {"name": "fable-5-2", "extract_prompt": "extract_v2.txt", **EXTRACT_POOL[0]}

WORKERS = int(os.environ.get("P1A_WORKERS", "12"))  # 8–16 per 09; default 12
_extract_lock = threading.Lock()
_extract_i = 0


def next_extract(prefer_primary: bool = False) -> dict:
    """Round-robin, but bias toward fableo (index 0) under load."""
    global _extract_i
    with _extract_lock:
        if prefer_primary:
            return EXTRACT_POOL[0]
        # 2/3 primary, 1/3 backup
        cfg = EXTRACT_POOL[0] if (_extract_i % 3) != 2 else EXTRACT_POOL[min(1, len(EXTRACT_POOL) - 1)]
        _extract_i += 1
        return cfg


def out_path(model_name: str) -> Path:
    return OUT_DIR / f"c1_{model_name}.jsonl"


def fail_path(model_name: str) -> Path:
    return OUT_DIR / f"c1_{model_name}_failures.jsonl"


def load_done(path: Path) -> set[str]:
    done = set()
    if not path.exists():
        return done
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            done.add(json.loads(line)["id"])
        except Exception:  # noqa: BLE001
            pass
    return done


def process_one(ex: dict, m: dict) -> dict:
    sid = ex["id"]
    row: dict = {"id": sid, "index": ex.get("index"), "model": m["name"]}
    g = generate_c1(ex, channel=m["channel"], model=m["model"])
    table = ex.get("table") or ex.get("table_ori")
    table_md = table_to_markdown(table)
    last_err: Exception | None = None
    claims = None
    ext = EXTRACT_POOL[0]
    # up to 4 attempts: primary → backup → primary+sleep → primary
    attempts = [
        {"prefer": True, "sleep": 0},
        {"prefer": False, "sleep": 0},
        {"prefer": True, "sleep": 2},
        {"prefer": True, "sleep": 5},
    ]
    for att in attempts:
        if att["sleep"]:
            time.sleep(att["sleep"])
        ext = next_extract(prefer_primary=att["prefer"])
        try:
            claims = extract_claims(
                g["commentary"],
                table_md,
                channel=ext["channel"],
                model=ext["model"],
            )
            last_err = None
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
            continue
    if last_err is not None or claims is None:
        raise last_err or RuntimeError("extract failed all channels")
    verified = verify_claims(claims, table, ex.get("pre_text"), ex.get("post_text"))
    ans = answer_correct(g["commentary"], ex.get("qa") or {})
    cov = paragraph_coverage(g["commentary"], verified)
    row["extract_channel"] = ext["channel"]
    row["extract_model"] = ext["model"]

    if any(c.get("extract_failed") or c.get("label") == "extract_failed" for c in verified):
        row.update(
            {
                "commentary": g["commentary"],
                "extract_failed": True,
                "claims": verified,
                **cov,
                **ans,
            }
        )
        return row

    exclude = {
        "supported",
        "unverifiable_extract",
        "entity_unchecked",
        "extract_failed",
    }
    n = len(verified)
    n_excl = sum(
        1 for c in verified if c.get("label") in exclude and c.get("label") != "supported"
    )
    n_sup = sum(1 for c in verified if c.get("label") == "supported")
    err_labels = [c.get("label") for c in verified if c.get("label") not in exclude]
    para_has_error = len(err_labels) > 0
    words = len(g["commentary"].split())
    denom = max(1, n - n_excl)
    row.update(
        {
            "commentary": g["commentary"],
            "words": words,
            "claims": verified,
            "claim_precision": n_sup / denom,
            "para_has_error": para_has_error,
            "error_labels": err_labels,
            "extract_failed": False,
            **cov,
            **ans,
        }
    )
    return row


def run_model(m: dict, samples: list[dict], workers: int) -> None:
    path = out_path(m["name"])
    fpath = fail_path(m["name"])
    done = load_done(path)
    pending = [ex for ex in samples if ex["id"] not in done]
    print(
        f"=== {m['name']} done={len(done)}/{len(samples)} pending={len(pending)} "
        f"workers={workers} ===",
        flush=True,
    )
    if not pending:
        return

    write_lock = threading.Lock()
    finished = {"n": 0}

    def _one(ex: dict) -> None:
        sid = ex["id"]
        idx = ex.get("index", "?")
        try:
            row = process_one(ex, m)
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
        with write_lock:
            with path.open("a") as fout:
                fout.write(json.dumps(row, ensure_ascii=False) + "\n")
            finished["n"] += 1
            n = finished["n"]
        print(f"[{m['name']}] +{n}/{len(pending)} (idx={idx}) {sid}  {tag}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_one, ex) for ex in pending]
        for f in as_completed(futs):
            f.result()  # surface unexpected

    print(f"=== {m['name']} COMPLETE {len(load_done(path))}/{len(samples)} ===", flush=True)


def main():
    samples = json.loads(DATA.read_text())
    workers = max(8, min(16, WORKERS))
    meta = {
        "models": MODELS,
        "extract_pool": EXTRACT_POOL,
        "extract_meta": EXTRACT_META,
        "n": len(samples),
        "workers_per_model": workers,
        "parallel_models": True,
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        "roles": {
            "writers": [m["model"] for m in MODELS],
            "extractor": "fable-5-2 (rotated fableo/fableg/fablen)",
            "note": "extractor is not one of the three writers (03); 09 parallel",
        },
        "coverage_gate": 0.8,
    }
    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=2))

    # Three models at once (09)
    with ThreadPoolExecutor(max_workers=len(MODELS)) as pool:
        futs = {pool.submit(run_model, m, samples, workers): m["name"] for m in MODELS}
        for f in as_completed(futs):
            name = futs[f]
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                print(f"MODEL FAIL {name}: {e}", flush=True)
                traceback.print_exc()

    meta["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=2))
    print("DONE P1a generation", flush=True)


if __name__ == "__main__":
    main()

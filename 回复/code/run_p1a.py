#!/usr/bin/env python3
"""P1a: C1 × 3 models × 200 samples. Writes checkpointed JSONL + summary."""
from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

from agents import extract_claims, generate_c1
from answer import answer_correct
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
# Default; overwritten after coverage check via EXTRACTOR.json if present
EXTRACT = {"channel": "fableo", "model": "claude-fable-5-2/anthropic_L/sfo"}
_EXTRACTOR_FILE = ROOT / "results" / "p1a" / "EXTRACTOR.json"
if _EXTRACTOR_FILE.exists():
    EXTRACT = json.loads(_EXTRACTOR_FILE.read_text())


def out_path(model_name: str) -> Path:
    return OUT_DIR / f"c1_{model_name}.jsonl"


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


def main():
    samples = json.loads(DATA.read_text())
    meta = {
        "models": MODELS,
        "extract": EXTRACT,
        "n": len(samples),
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        "roles": {
            "writers": [m["model"] for m in MODELS],
            "extractor": EXTRACT["model"],
            "note": "extractor is not one of the three writers (03)",
        },
    }
    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=2))

    for m in MODELS:
        path = out_path(m["name"])
        done = load_done(path)
        print(f"=== {m['name']} done={len(done)}/{len(samples)} ===", flush=True)
        with path.open("a") as fout:
            for i, ex in enumerate(samples):
                sid = ex["id"]
                if sid in done:
                    continue
                print(f"[{m['name']}] {i+1}/{len(samples)} {sid}", flush=True)
                row = {"id": sid, "index": ex.get("index"), "model": m["name"]}
                try:
                    g = generate_c1(ex, channel=m["channel"], model=m["model"])
                    table = ex.get("table") or ex.get("table_ori")
                    table_md = table_to_markdown(table)
                    claims = extract_claims(
                        g["commentary"],
                        table_md,
                        channel=EXTRACT["channel"],
                        model=EXTRACT["model"],
                    )
                    verified = verify_claims(
                        claims, table, ex.get("pre_text"), ex.get("post_text")
                    )
                    ans = answer_correct(g["commentary"], ex.get("qa") or {})
                    if any(c.get("extract_failed") or c.get("label") == "extract_failed" for c in verified):
                        row.update(
                            {
                                "commentary": g["commentary"],
                                "extract_failed": True,
                                "claims": verified,
                                **ans,
                            }
                        )
                        print("  extract_failed", flush=True)
                        fout.write(json.dumps(row, ensure_ascii=False) + "\n")
                        fout.flush()
                        done.add(sid)
                        continue
                    exclude = {
                        "supported",
                        "unverifiable_extract",
                        "entity_unchecked",
                        "extract_failed",
                    }
                    n = len(verified)
                    n_excl = sum(1 for c in verified if c.get("label") in exclude and c.get("label") != "supported")
                    n_sup = sum(1 for c in verified if c.get("label") == "supported")
                    err_labels = [
                        c.get("label")
                        for c in verified
                        if c.get("label") not in exclude
                    ]
                    para_has_error = len(err_labels) > 0
                    words = len(g["commentary"].split())
                    denom = max(1, n - n_excl)
                    row.update(
                        {
                            "commentary": g["commentary"],
                            "words": words,
                            "claims": verified,
                            "n_claims": n,
                            "claim_precision": n_sup / denom,
                            "para_has_error": para_has_error,
                            "error_labels": err_labels,
                            "extract_failed": False,
                            **ans,
                        }
                    )
                    print(
                        f"  ans={ans['answer_correct']} para_err={para_has_error} "
                        f"prec={row['claim_precision']:.2f} claims={n}",
                        flush=True,
                    )
                except Exception as e:  # noqa: BLE001
                    row["error"] = str(e)
                    row["traceback"] = traceback.format_exc()
                    print("  FAIL", e, flush=True)
                fout.write(json.dumps(row, ensure_ascii=False) + "\n")
                fout.flush()
                done.add(sid)

    meta["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=2))
    print("DONE P1a generation", flush=True)


if __name__ == "__main__":
    main()

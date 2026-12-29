#!/usr/bin/env python3
"""P0 smoke: 10 samples × 1 model × C1–C4."""
from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

from agents import extract_claims, generate_c1, generate_c2, generate_c3, revise_c4
from table_utils import table_to_markdown
from verify import verify_claims

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sample10.json"
OUT_DIR = ROOT / "results" / "p0"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# P0 evaluated model: strongest available GPT on channel2
CHANNEL = "gpt"
MODEL = "gpt-6-astra/azure_L/qwb"
# extractor: different family — Opus 5.5 via fableo (omit temperature in client)
EXTRACT_CHANNEL = "fableo"
EXTRACT_MODEL = "claude-opus-5-5/anthropic_L/sfo"
# note: gpt-6.2-astra not listed on this TokenHub GPT key (2026-12-08)


def main():
    samples = json.loads(DATA.read_text())
    meta = {
        "channel": CHANNEL,
        "model": MODEL,
        "extract_channel": EXTRACT_CHANNEL,
        "extract_model": EXTRACT_MODEL,
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    all_rows = []
    for i, ex in enumerate(samples):
        sid = ex.get("id")
        print(f"=== [{i+1}/10] {sid} ===", flush=True)
        table = ex.get("table") or ex.get("table_ori")
        table_md = table_to_markdown(table)
        row = {"id": sid, "index": ex.get("index"), "conditions": {}}
        try:
            gens = {
                "C1": generate_c1(ex, channel=CHANNEL, model=MODEL),
                "C2": generate_c2(ex, channel=CHANNEL, model=MODEL),
                "C3": generate_c3(ex, channel=CHANNEL, model=MODEL),
            }
            # C4 from C1
            c1 = gens["C1"]
            claims1 = extract_claims(
                c1["commentary"], table_md, channel=EXTRACT_CHANNEL, model=EXTRACT_MODEL
            )
            verified1 = verify_claims(claims1, table, ex.get("pre_text"), ex.get("post_text"))
            failed = [c for c in verified1 if c.get("label") not in {"supported", "unverifiable_extract"}]
            c4 = revise_c4(ex, c1["commentary"], failed, channel=CHANNEL, model=MODEL)
            gens["C4"] = c4

            for cond, g in gens.items():
                claims = extract_claims(
                    g["commentary"], table_md, channel=EXTRACT_CHANNEL, model=EXTRACT_MODEL
                )
                verified = verify_claims(claims, table, ex.get("pre_text"), ex.get("post_text"))
                words = len(g["commentary"].split())
                n = len(verified)
                n_un = sum(1 for c in verified if c.get("label") == "unverifiable_extract")
                n_sup = sum(1 for c in verified if c.get("label") == "supported")
                denom = max(1, n - n_un)
                precision = n_sup / denom
                err = sum(
                    1
                    for c in verified
                    if c.get("label")
                    not in {"supported", "unverifiable_extract"}
                )
                row["conditions"][cond] = {
                    "commentary": g["commentary"],
                    "words": words,
                    "n_claims": n,
                    "claim_precision": precision,
                    "errors": err,
                    "errors_per_100w": err / max(words, 1) * 100,
                    "claims": verified,
                    "trace_len": len(g.get("trace") or []),
                }
                print(
                    f"  {cond}: words={words} claims={n} prec={precision:.2f} err={err}",
                    flush=True,
                )
        except Exception as e:  # noqa: BLE001
            row["error"] = str(e)
            row["traceback"] = traceback.format_exc()
            print("  FAIL", e, flush=True)
        all_rows.append(row)
        (OUT_DIR / f"sample_{i:02d}.json").write_text(
            json.dumps(row, indent=2, ensure_ascii=False)
        )

    meta["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (OUT_DIR / "all.json").write_text(
        json.dumps({"meta": meta, "rows": all_rows}, indent=2, ensure_ascii=False)
    )
    print("DONE", OUT_DIR / "all.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Re-extract the 15 diagnosed ef samples with fixed extractor; report new ef rate."""
from __future__ import annotations

import json
from pathlib import Path

from agents import extract_claims
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DIAG = ROOT / "results" / "p1a" / "ef_diagnose_10.json"
DATA = {ex["id"]: ex for ex in json.loads((ROOT / "data" / "sample200.json").read_text())}
OUT = ROOT / "results" / "p1a" / "ef_retest_10.json"

# same channels as production pool primary
CHANNEL = "fableo"
MODEL = "claude-fable-5-2/anthropic_L/sfo"


def main():
    diag = json.loads(DIAG.read_text())
    # load commentaries from jsonl by id+model
    commentaries = {}
    for name in ["gpt-6-astra", "opus-5-5", "gpt-6-sol"]:
        for line in (ROOT / "results" / "p1a" / f"c1_{name}.jsonl").read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            commentaries[(name, r["id"])] = r.get("commentary") or ""

    results = []
    ok = 0
    for d in diag:
        name, sid = d["model"], d["id"]
        commentary = commentaries.get((name, sid), "")
        ex = DATA.get(sid) or {}
        table = ex.get("table") or ex.get("table_ori")
        table_md = table_to_markdown(table) if table is not None else ""
        try:
            claims = extract_claims(commentary, table_md, channel=CHANNEL, model=MODEL)
        except Exception as e:  # noqa: BLE001
            results.append({"model": name, "id": sid, "error": str(e), "ef": True})
            print(name, sid, "ERR", e, flush=True)
            continue
        failed = any(c.get("extract_failed") or c.get("label") == "extract_failed" for c in claims)
        n = sum(1 for c in claims if not c.get("extract_error") and not c.get("extract_failed"))
        if not failed and n >= 1:
            ok += 1
            failed = False
        else:
            failed = True
        results.append({"model": name, "id": sid, "ef": failed, "n_claims": n})
        print(name, sid, "ef" if failed else "OK", "claims", n, flush=True)

    OUT.write_text(json.dumps({"ok": ok, "total": len(results), "ef_rate": 1 - ok / len(results), "rows": results}, indent=2))
    print(f"OK {ok}/{len(results)} ef_rate={1-ok/len(results):.2%}", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""19: re-score J1/J2/J3 against V-tool labels; top up missing hard-error claims via API."""
from __future__ import annotations

import json
import os
import threading
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from run_j import JUDGES, DATA, judge_j1, judge_j2, judge_j3, _num_close
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
P1A = ROOT / "results" / "p1a"
JDIR = ROOT / "results" / "j"
OUT = JDIR / "j_vtool19"
OUT.mkdir(parents=True, exist_ok=True)
ERROR = {
    "arith_error",
    "scale_unit_error",
    "period_error",
    "entity_error",
    "unsupported",
}
WORKERS = int(os.environ.get("J_WORKERS", "10"))


def load_vtool() -> dict[str, dict]:
    m = {}
    for writer in ["gpt-6-astra", "gpt-6-sol", "opus-5-5"]:
        for line in (P1A / f"c1_{writer}_vtool16.jsonl").read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            for i, c in enumerate(r.get("claims") or []):
                uid = f"{writer}|{r['id']}|{i}"
                m[uid] = {
                    "label": c.get("label"),
                    "claim_type": (c.get("claim_type") or "lookup").lower(),
                    "claim": {k: v for k, v in c.items() if k not in {"label", "verify"}},
                    "writer": writer,
                    "id": r["id"],
                    "claim_index": i,
                    "commentary": r.get("commentary") or "",
                    "value": c.get("value"),
                    "claim_text": c.get("claim_text") or "",
                }
    return m


def make_claim_item(meta: dict) -> dict:
    ex = DATA.get(meta["id"]) or {}
    table = ex.get("table") or ex.get("table_ori")
    return {
        "uid": f"{meta['writer']}|{meta['id']}|{meta['claim_index']}",
        "writer": meta["writer"],
        "id": meta["id"],
        "claim_index": meta["claim_index"],
        "claim": meta["claim"],
        "claim_type": meta["claim_type"],
        "program_label": meta["label"],
        "program_is_error": meta["label"] in ERROR,
        "commentary": meta["commentary"],
        "table_md": table_to_markdown(table) if table is not None else "",
        "pre_text": (
            "\n".join(ex.get("pre_text") or [])
            if isinstance(ex.get("pre_text"), list)
            else str(ex.get("pre_text") or "")
        ),
        "post_text": (
            "\n".join(ex.get("post_text") or [])
            if isinstance(ex.get("post_text"), list)
            else str(ex.get("post_text") or "")
        ),
    }


def load_jsonl_map(path: Path) -> dict[str, dict]:
    m = {}
    if not path.exists():
        return m
    for line in path.read_text().splitlines():
        if line.strip():
            o = json.loads(line)
            m[o["uid"]] = o
    return m


def append_row(path: Path, row: dict, lock: threading.Lock) -> None:
    with lock:
        with path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def ensure_claim_arm(arm: str, items: list[dict]) -> None:
    fn = judge_j1 if arm == "J1" else judge_j3
    for judge in JUDGES:
        # merge original + supplemental
        base = load_jsonl_map(JDIR / f"{arm}_{judge['name']}.jsonl")
        supp_path = OUT / f"{arm}_{judge['name']}_hardsupp.jsonl"
        supp = load_jsonl_map(supp_path)
        have = set(base) | set(supp)
        pending = [it for it in items if it["uid"] not in have]
        print(f"=== {arm}/{judge['name']} pending={len(pending)}/{len(items)} ===", flush=True)
        if not pending:
            continue
        lock = threading.Lock()

        def _one(it, j=judge):
            try:
                row = fn(it, j)
            except Exception as e:
                row = {"uid": it["uid"], "arm": arm, "judge": j["name"], "error": str(e)}
            append_row(supp_path, row, lock)

        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(_one, it) for it in pending]
            n = 0
            for f in as_completed(futs):
                f.result()
                n += 1
                if n % 10 == 0 or n == len(pending):
                    print(f"  [{arm}/{judge['name']}] {n}/{len(pending)}", flush=True)


def ensure_j2_paras(hard_items: list[dict]) -> None:
    # unique writer|id paras
    paras = {}
    for it in hard_items:
        key = f"{it['writer']}|{it['id']}"
        paras.setdefault(key, []).append(it)
    para_items = []
    for key, claims in paras.items():
        writer, eid = key.split("|", 1)
        base = claims[0]
        para_items.append(
            {
                "uid": key,
                "writer": writer,
                "id": eid,
                "commentary": base["commentary"],
                "table_md": base["table_md"],
                "pre_text": base["pre_text"],
                "post_text": base["post_text"],
                "program_para_has_error": True,
                "program_error_claims": [c["claim"] for c in claims],
                "hard_uids": [c["uid"] for c in claims],
            }
        )
    for judge in JUDGES:
        base = load_jsonl_map(JDIR / f"J2_{judge['name']}.jsonl")
        supp_path = OUT / f"J2_{judge['name']}_hardsupp.jsonl"
        supp = load_jsonl_map(supp_path)
        have = set(base) | set(supp)
        pending = [it for it in para_items if it["uid"] not in have]
        print(f"=== J2/{judge['name']} pending={len(pending)}/{len(para_items)} ===", flush=True)
        if not pending:
            continue
        lock = threading.Lock()

        def _one(it, j=judge):
            try:
                row = judge_j2(it, j)
                row["hard_uids"] = it["hard_uids"]
            except Exception as e:
                row = {"uid": it["uid"], "arm": "J2", "judge": j["name"], "error": str(e)}
            append_row(supp_path, row, lock)

        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(_one, it) for it in pending]
            n = 0
            for f in as_completed(futs):
                f.result()
                n += 1
                if n % 10 == 0 or n == len(pending):
                    print(f"  [J2/{judge['name']}] {n}/{len(pending)}", flush=True)


def merged_claim_rows(arm: str, judge: str) -> dict[str, dict]:
    m = load_jsonl_map(JDIR / f"{arm}_{judge}.jsonl")
    m.update(load_jsonl_map(OUT / f"{arm}_{judge}_hardsupp.jsonl"))
    return m


def merged_j2(judge: str) -> dict[str, dict]:
    m = load_jsonl_map(JDIR / f"J2_{judge}.jsonl")
    m.update(load_jsonl_map(OUT / f"J2_{judge}_hardsupp.jsonl"))
    return m


def judge_caught_claim(row: dict | None) -> bool:
    if not row or row.get("error"):
        return False
    v = (row.get("verdict") or "").lower()
    return v in {"not_supported", "error", "false"}


def j2_caught_claim(j2row: dict | None, claim_meta: dict) -> bool:
    if not j2row or j2row.get("error"):
        return False
    bad = j2row.get("bad_numbers") or []
    if not bad:
        return False
    for b in bad:
        if _num_close(b.get("value"), claim_meta.get("value")):
            return True
        bt = str(b.get("text_span") or "")
        ct = claim_meta.get("claim_text") or ""
        if bt and (bt[:20] in ct or ct[:20] in bt):
            return True
    # if judge flagged any error in para containing known hard claim — conservative: count as caught only if matched
    return False


def summarize(vtool: dict, pool_uids: set[str], hard_uids: list[str]) -> dict:
    inter_hard = [u for u in pool_uids if vtool.get(u, {}).get("label") in ERROR]
    inter_sup = [u for u in pool_uids if vtool.get(u, {}).get("label") == "supported"]
    hard_items_meta = [vtool[u] | {"uid": u} for u in hard_uids]

    out = {
        "n_pool": len(pool_uids),
        "n_inter_hard": len(inter_hard),
        "n_inter_supported": len(inter_sup),
        "n_all_vtool_hard": len(hard_uids),
        "inter_hard_labels": dict(Counter(vtool[u]["label"] for u in inter_hard)),
        "all_hard_labels": dict(Counter(vtool[u]["label"] for u in hard_uids)),
        "arms": {},
    }

    for judge in [j["name"] for j in JUDGES]:
        for arm in ["J1", "J3"]:
            rows = merged_claim_rows(arm, judge)
            # recall on all hard
            by_type = defaultdict(lambda: {"n": 0, "hit": 0})
            hit = 0
            for u in hard_uids:
                ct = vtool[u]["claim_type"]
                by_type[ct]["n"] += 1
                if judge_caught_claim(rows.get(u)):
                    hit += 1
                    by_type[ct]["hit"] += 1
            # false alarm on inter supported (existing judgments only)
            fa_n = fa_hit = 0
            for u in inter_sup:
                if u not in rows:
                    continue
                fa_n += 1
                if judge_caught_claim(rows.get(u)):
                    fa_hit += 1
            key = f"{arm}/{judge}"
            out["arms"][key] = {
                "recall_all_hard": hit / len(hard_uids) if hard_uids else 0,
                "n_hard": len(hard_uids),
                "n_caught": hit,
                "by_type": {
                    t: {"n": d["n"], "hit": d["hit"], "recall": d["hit"] / d["n"] if d["n"] else 0}
                    for t, d in by_type.items()
                },
                "false_alarm": {
                    "n_supported_scored": fa_n,
                    "n_flagged": fa_hit,
                    "rate": fa_hit / fa_n if fa_n else 0,
                },
            }

        # J2 recall: claim caught if matched in para bad_numbers
        j2 = merged_j2(judge)
        hit = 0
        by_type = defaultdict(lambda: {"n": 0, "hit": 0})
        for u in hard_uids:
            meta = vtool[u]
            ct = meta["claim_type"]
            by_type[ct]["n"] += 1
            para_uid = f"{meta['writer']}|{meta['id']}"
            if j2_caught_claim(j2.get(para_uid), meta):
                hit += 1
                by_type[ct]["hit"] += 1
        out["arms"][f"J2/{judge}"] = {
            "recall_all_hard": hit / len(hard_uids) if hard_uids else 0,
            "n_hard": len(hard_uids),
            "n_caught": hit,
            "by_type": {
                t: {"n": d["n"], "hit": d["hit"], "recall": d["hit"] / d["n"] if d["n"] else 0}
                for t, d in by_type.items()
            },
            "note": "claim-level match via bad_numbers value/span; FA not comparable to claim arms",
        }

    # (b) verdict heuristic
    recalls = [v["recall_all_hard"] for k, v in out["arms"].items() if k.startswith("J1") or k.startswith("J3")]
    out["b_hypothesis"] = {
        "statement": "judges miss derived numbers vs forced recalc",
        "mean_J1_J3_recall": sum(recalls) / len(recalls) if recalls else 0,
        "interpretation": (
            "If J1/J3 recall is high and similar to V-tool detection on this set, (b) does not hold."
        ),
    }
    (OUT / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps(out, ensure_ascii=False, indent=2), flush=True)
    return out


def main():
    vtool = load_vtool()
    pool_uids = set()
    for line in (JDIR / "claim_pool_full.jsonl").read_text().splitlines():
        if line.strip():
            pool_uids.add(json.loads(line)["uid"])
    inter_hard = [u for u in pool_uids if vtool.get(u, {}).get("label") in ERROR]
    print(
        f"FIRST NUMBER: intersection V-tool hard errors = {len(inter_hard)} (<30 → top-up all hard)",
        flush=True,
    )
    hard_uids = [u for u, m in vtool.items() if m["label"] in ERROR]
    hard_items = [make_claim_item(vtool[u] | {"uid": u, "claim_index": vtool[u]["claim_index"]}) for u in hard_uids]
    # fix uid
    for it, u in zip(hard_items, hard_uids):
        it["uid"] = u

    ensure_claim_arm("J1", hard_items)
    ensure_claim_arm("J3", hard_items)
    ensure_j2_paras(hard_items)
    summarize(vtool, pool_uids, hard_uids)


if __name__ == "__main__":
    main()

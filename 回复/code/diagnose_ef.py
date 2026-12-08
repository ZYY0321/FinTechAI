#!/usr/bin/env python3
"""Diagnose extract_failed: re-call extractor, classify raw returns (10)."""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

from agents import PROMPT_EXT, _fill, _parse_json_obj, number_tokens
from llm import chat
from table_utils import table_to_markdown

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sample200.json"
OUT = ROOT / "results" / "p1a" / "ef_diagnose_10.json"
REPORT = ROOT / "ef_诊断.md"
CHANNEL = "fableo"
MODEL = "claude-fable-5-2/anthropic_L/sfo"
MAX_TOKENS = 2500  # current production setting


def classify(raw: str, err: str | None) -> str:
    if err:
        if re.search(r"HTTP (500|503|429)", err):
            return "渠道错误"
        return "渠道错误"
    text = (raw or "").strip()
    if not text:
        return "拒答或跑题"
    # try parse
    try:
        obj = _parse_json_obj(text)
        claims = obj.get("claims")
        if isinstance(claims, list):
            return "格式OK可解析"  # shouldn't be ef then — or empty claims
        return "格式错"
    except Exception:
        pass
    # truncation heuristics
    if text.count("{") > text.count("}"):
        return "输出被截断"
    if re.search(r'"claims"\s*:\s*\[\s*$', text) or text.rstrip().endswith((",", ":", "[", '"')):
        return "输出被截断"
    if "```" in text and "claims" not in text.lower():
        return "拒答或跑题"
    if re.search(r"^(sorry|i cannot|无法|抱歉)", text, re.I):
        return "拒答或跑题"
    # incomplete JSON-looking
    if "{" in text and "claims" in text and not text.rstrip().endswith("}"):
        return "输出被截断"
    if "{" in text or "[" in text:
        return "格式错"
    return "拒答或跑题"


def main():
    random.seed(42)
    samples = {ex["id"]: ex for ex in json.loads(DATA.read_text())}
    picked = []
    for name in ["gpt-6-astra", "opus-5-5", "gpt-6-sol"]:
        path = ROOT / "results" / "p1a" / f"c1_{name}.jsonl"
        rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
        ef = [r for r in rows if r.get("extract_failed") and r.get("commentary")]
        random.shuffle(ef)
        for r in ef[:5]:
            picked.append((name, r))

    results = []
    for name, r in picked:
        sid = r["id"]
        ex = samples.get(sid) or {}
        table = ex.get("table") or ex.get("table_ori")
        table_md = table_to_markdown(table) if table is not None else ""
        commentary = r["commentary"]
        prompt = _fill(PROMPT_EXT, commentary=commentary, table_md=table_md)
        raw = ""
        err = None
        try:
            raw = chat(
                [{"role": "user", "content": prompt}],
                channel=CHANNEL,
                model=MODEL,
                temperature=0.0,
                max_tokens=MAX_TOKENS,
            )
        except Exception as e:  # noqa: BLE001
            err = str(e)
        cat = classify(raw, err)
        n_claims = None
        parse_ok = False
        try:
            if raw:
                obj = _parse_json_obj(raw)
                claims = obj.get("claims") if isinstance(obj, dict) else None
                if isinstance(claims, list):
                    n_claims = len(claims)
                    parse_ok = True
        except Exception:
            pass
        results.append(
            {
                "model": name,
                "id": sid,
                "words": len(commentary.split()),
                "n_number_tokens": len(number_tokens(commentary)),
                "category": cat,
                "parse_ok": parse_ok,
                "n_claims_parsed": n_claims,
                "raw_len": len(raw or ""),
                "raw_head": (raw or "")[:400],
                "raw_tail": (raw or "")[-400:],
                "error": err,
                "max_tokens_used": MAX_TOKENS,
            }
        )
        print(f"{name} {sid} → {cat} parse_ok={parse_ok} n_claims={n_claims} raw_len={len(raw or '')}", flush=True)

    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2))

    from collections import Counter

    counts = Counter(x["category"] for x in results)
    lines = [
        "# extract_failed 诊断（10）",
        "",
        f"- 样本：三模型各 5 条 ef，seed=42 重抽；抽取 `{MODEL}` via `{CHANNEL}`，`max_tokens={MAX_TOKENS}`（与当前生产一致）。",
        f"- 归类计数：{dict(counts)}",
        "",
        "## 逐条",
        "",
    ]
    for x in results:
        lines.append(f"### {x['model']} · `{x['id']}`")
        lines.append(
            f"- 归类：**{x['category']}**；words={x['words']}；num_tokens={x['n_number_tokens']}；"
            f"raw_len={x['raw_len']}；parse_ok={x['parse_ok']}；n_claims={x['n_claims_parsed']}"
        )
        if x.get("error"):
            lines.append(f"- 渠道错误：`{x['error'][:240]}`")
        lines.append("- raw 头：")
        lines.append("```")
        lines.append(x["raw_head"] or "(empty)")
        lines.append("```")
        lines.append("- raw 尾：")
        lines.append("```")
        lines.append(x["raw_tail"] or "(empty)")
        lines.append("```")
        lines.append("")

    # one exemplar per category
    lines.append("## 每类一条代表性片段")
    lines.append("")
    seen = set()
    for x in results:
        if x["category"] in seen:
            continue
        seen.add(x["category"])
        lines.append(f"### {x['category']}（{x['model']} / {x['id']}）")
        frag = x["raw_tail"] or x["raw_head"] or x.get("error") or ""
        lines.append("```")
        lines.append(frag[:500])
        lines.append("```")
        lines.append("")

    lines.append("## 初步结论")
    lines.append("")
    if counts.get("输出被截断", 0) >= max(counts.values(), default=0):
        lines.append("- **主因倾向于截断**（见上计数）。下一步：`max_tokens`→8000+，数字多的段落前后半段分两次抽再合并；同批重测 ef。")
    else:
        lines.append(f"- 主因暂看 **{counts.most_common(1)[0][0] if counts else '未知'}**；按 10 指令对应修补。")
    lines.append("")
    lines.append(f"明细 JSON：`/Users/zhangyingying/FinTechAI/回复/results/p1a/ef_diagnose_10.json`")
    REPORT.write_text("\n".join(lines))
    print("wrote", OUT, REPORT, flush=True)


if __name__ == "__main__":
    main()

from __future__ import annotations

import json
import re
import traceback
from pathlib import Path
from typing import Any

from llm import chat
from table_utils import parse_number, table_to_markdown, texts_join

ROOT = Path(__file__).resolve().parents[1]
PROMPT_GEN = (ROOT / "prompts" / "gen_v1.txt").read_text()
_EXT_PATH = ROOT / "prompts" / "extract_v2.txt"
if not _EXT_PATH.exists():
    _EXT_PATH = ROOT / "prompts" / "extract_v1.txt"
PROMPT_EXT = _EXT_PATH.read_text()


def _fill(tmpl: str, **kw) -> str:
    out = tmpl
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else str(v))
    return out


def _as_text(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, list):
        return "\n".join(str(i) for i in x)
    return str(x)


def build_gen_prompt(ex: dict, *, cite_cells: bool = False) -> str:
    table = ex.get("table") or ex.get("table_ori")
    q = (ex.get("qa") or {}).get("question") or ""
    extra = ""
    if cite_cells:
        extra = (
            "\n\nAdditional instruction: When you use a table cell, temporarily mark it as "
            "[row_name, col_name] inline. These markers will be stripped later."
        )
    return _fill(
        PROMPT_GEN,
        question=q,
        pre_text=_as_text(ex.get("pre_text")),
        table_md=table_to_markdown(table),
        post_text=_as_text(ex.get("post_text")),
    ) + extra


def strip_citations(text: str) -> str:
    return re.sub(r"\[[^\]]+,[^\]]+\]", "", text)


def run_calculator(expr: str) -> str:
    """Safe-ish arithmetic eval for agent tool."""
    expr = expr.strip()
    if not re.fullmatch(r"[0-9+\-*/().% eE]+", expr.replace(",", "")):
        return "ERROR: only arithmetic allowed"
    try:
        expr2 = expr.replace(",", "").replace("%", "/100")
        return str(eval(expr2, {"__builtins__": {}}, {}))  # noqa: S307
    except Exception as e:  # noqa: BLE001
        return f"ERROR: {e}"


def lookup_cell(table: list, row_name: str, col_name: str) -> str:
    if not table:
        return "ERROR: empty table"
    headers = [str(c).strip() for c in table[0]]
    # fuzzy col
    col_idx = None
    for i, h in enumerate(headers):
        if col_name.lower() in h.lower() or h.lower() in col_name.lower():
            col_idx = i
            break
    if col_idx is None:
        return f"ERROR: col not found among {headers}"
    for row in table[1:]:
        r0 = str(row[0]).strip() if row else ""
        if row_name.lower() in r0.lower() or r0.lower() in row_name.lower():
            cell = row[col_idx] if col_idx < len(row) else None
            return str(cell)
    return "ERROR: row not found"


def _parse_json_obj(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", text)
        if m:
            return json.loads(m.group(0))
        raise


def generate_c1(ex: dict, *, channel: str, model: str) -> dict:
    prompt = build_gen_prompt(ex)
    out = chat(
        [{"role": "user", "content": prompt}],
        channel=channel,
        model=model,
        temperature=0.0,
    )
    return {"condition": "C1", "commentary": out.strip(), "trace": [], "prompt": prompt}


def _agent_loop(ex: dict, *, channel: str, model: str, with_lookup: bool, max_steps: int = 6) -> dict:
    table = ex.get("table") or ex.get("table_ori")
    tools_desc = (
        "You may call tools by emitting a single line:\n"
        "TOOL calculator EXPR\n"
    )
    if with_lookup:
        tools_desc += 'TOOL lookup ROW_NAME | COL_NAME\n'
    tools_desc += (
        "After tools, when ready, emit FINAL then the commentary on following lines.\n"
        "Max tool steps is 6."
    )
    prompt = build_gen_prompt(ex, cite_cells=with_lookup) + "\n\n" + tools_desc
    messages = [{"role": "user", "content": prompt}]
    trace = []
    commentary = None
    for step in range(max_steps + 1):
        resp = chat(messages, channel=channel, model=model, temperature=0.0, max_tokens=1500)
        trace.append({"role": "assistant", "content": resp})
        if "FINAL" in resp:
            after = resp.split("FINAL", 1)[1].strip()
            # drop leading punctuation/newlines
            commentary = after.lstrip(": \n")
            break
        lines = [ln.strip() for ln in resp.splitlines() if ln.strip()]
        tool_line = next((ln for ln in lines if ln.startswith("TOOL ")), None)
        if not tool_line:
            # treat whole as final if no tool
            commentary = resp.strip()
            break
        if tool_line.startswith("TOOL calculator "):
            expr = tool_line[len("TOOL calculator ") :]
            result = run_calculator(expr)
            obs = f"OBSERVATION calculator => {result}"
        elif tool_line.startswith("TOOL lookup "):
            rest = tool_line[len("TOOL lookup ") :]
            if "|" not in rest:
                obs = "OBSERVATION lookup => ERROR: use ROW | COL"
            else:
                row, col = [x.strip() for x in rest.split("|", 1)]
                obs = f"OBSERVATION lookup => {lookup_cell(table, row, col)}"
        else:
            obs = "OBSERVATION => ERROR unknown tool"
        trace.append({"role": "tool", "content": obs})
        messages.append({"role": "assistant", "content": resp})
        messages.append({"role": "user", "content": obs + "\nContinue. Emit FINAL when done."})
    if commentary is None:
        commentary = resp.strip()
    if with_lookup:
        commentary = strip_citations(commentary)
    return {
        "condition": "C3" if with_lookup else "C2",
        "commentary": commentary,
        "trace": trace,
        "prompt": prompt,
    }


def generate_c2(ex, **kw):
    return _agent_loop(ex, with_lookup=False, **kw)


def generate_c3(ex, **kw):
    return _agent_loop(ex, with_lookup=True, **kw)


_NUM_TOKEN_RE = re.compile(
    r"(?:"
    r"\$?\s*-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|"
    r"\$?\s*-?\d+(?:\.\d+)?|"
    r"-?\d+(?:\.\d+)?\s*%|"
    r"-?\d+(?:\.\d+)?\s*x"
    r")",
    re.I,
)


def number_tokens(text: str) -> list[str]:
    return [m.group(0).strip() for m in _NUM_TOKEN_RE.finditer(text or "")]


EXTRACT_MAX_TOKENS = 8192


def _salvage_claims_from_raw(raw: str) -> list[dict]:
    """Pull complete {...} claim objects out of truncated JSON."""
    if not raw:
        return []
    out: list[dict] = []
    for m in re.finditer(r"\{[^{}]*\}", raw, flags=re.S):
        frag = m.group(0)
        if "claim_text" not in frag:
            continue
        try:
            obj = json.loads(frag)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(obj, dict) and obj.get("claim_text"):
            out.append(obj)
    return out


def _parse_claims_raw(raw: str) -> list[dict]:
    if not (raw or "").strip():
        return []
    try:
        obj = _parse_json_obj(raw)
        claims = obj.get("claims", [])
        if isinstance(claims, list) and claims:
            return claims
    except Exception:  # noqa: BLE001
        pass
    salvaged = _salvage_claims_from_raw(raw)
    if salvaged:
        return salvaged
    return [
        {
            "claim_text": (raw or "")[:200],
            "value": None,
            "claim_type": "lookup",
            "extract_error": True,
            "label": "extract_failed",
        }
    ]


def _split_commentary(commentary: str) -> tuple[str, str]:
    """Split on sentence boundary near midpoint for two-pass extract (10)."""
    text = commentary or ""
    mid = len(text) // 2
    # prefer break after period/newline near mid
    window = text[max(0, mid - 120) : mid + 120]
    br = None
    for sep in [". ", ".\n", "; ", "\n\n"]:
        i = window.find(sep)
        if i >= 0:
            br = max(0, mid - 120) + i + len(sep)
            break
    if br is None:
        br = mid
    return text[:br].strip(), text[br:].strip()


def _extract_once(commentary: str, table_md: str, *, channel: str, model: str) -> list[dict]:
    prompt = _fill(PROMPT_EXT, commentary=commentary, table_md=table_md)
    raw = ""
    for _ in range(2):  # empty-content retry
        raw = chat(
            [{"role": "user", "content": prompt}],
            channel=channel,
            model=model,
            temperature=0.0,
            max_tokens=EXTRACT_MAX_TOKENS,
        )
        if (raw or "").strip():
            break
    return _parse_claims_raw(raw)


def _merge_claims(parts: list[list[dict]]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for claims in parts:
        for c in claims:
            if c.get("extract_error"):
                continue
            key = (c.get("claim_text") or "").strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(c)
    return out


def extract_claims(commentary: str, table_md: str, *, channel: str, model: str) -> list[dict]:
    """Extract with retry; soft-fail keeps ≥1 claim (08b). Truncation fix (10): 8k + split."""
    tokens = number_tokens(commentary)
    words = len((commentary or "").split())
    use_split = len(tokens) >= 12 or words >= 120

    def _run(text: str) -> list[dict]:
        return _extract_once(text, table_md, channel=channel, model=model)

    if use_split:
        a, b = _split_commentary(commentary)
        claims = _merge_claims([_run(a), _run(b)] if b else [_run(a)])
    else:
        claims = _run(commentary)

    n = sum(1 for c in claims if not c.get("extract_error"))
    if n < 3 and len(tokens) >= 6:
        best = claims
        best_n = n
        for _ in range(2):
            if use_split:
                a, b = _split_commentary(commentary)
                claims = _merge_claims([_run(a), _run(b)] if b else [_run(a)])
            else:
                claims = _run(commentary)
            n = sum(1 for c in claims if not c.get("extract_error"))
            if n > best_n:
                best, best_n = claims, n
            if n >= 3:
                return claims
        if best_n >= 1:
            return best
        return [
            {
                "claim_text": "(extract_failed)",
                "value": None,
                "claim_type": "lookup",
                "extract_failed": True,
                "label": "extract_failed",
                "n_number_tokens": len(tokens),
            }
        ]
    return claims


def revise_c4(
    ex: dict,
    commentary: str,
    failed_claims: list[dict],
    *,
    channel: str,
    model: str,
) -> dict:
    table = ex.get("table") or ex.get("table_ori")
    feedback_lines = []
    for fc in failed_claims:
        v = fc.get("verify") or {}
        # correct cell value if we can guess from expected / nearest — task says give correct cell value
        correct = v.get("expected")
        feedback_lines.append(
            {
                "claim_text": fc.get("claim_text"),
                "error_type": fc.get("label"),
                "stated_value": fc.get("value"),
                "correct_cell_or_value": correct,
                "hint": "Fix only the failing claims; keep other content if still supported.",
            }
        )
    user = (
        "Revise the commentary. Feedback lists failing numerical claims with error type "
        "and the correct source value when known. Do NOT be given a rewritten sentence to copy; "
        "rewrite yourself. Keep 120–180 words.\n\n"
        f"Original commentary:\n{commentary}\n\n"
        f"Failing claims JSON:\n{json.dumps(feedback_lines, ensure_ascii=False, indent=2)}\n\n"
        f"Table:\n{table_to_markdown(table)}\n"
    )
    out = chat([{"role": "user", "content": user}], channel=channel, model=model, temperature=0.0)
    return {"condition": "C4", "commentary": out.strip(), "trace": [{"feedback": feedback_lines}], "prompt": user}

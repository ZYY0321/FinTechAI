"""FinQA answer correctness (1% relative / rounding)."""
from __future__ import annotations

import re
from table_utils import parse_number


def gold_answer(qa: dict) -> float | str | None:
    if not qa:
        return None
    if qa.get("exe_ans") is not None:
        try:
            return float(qa["exe_ans"])
        except (TypeError, ValueError):
            pass
    ans = qa.get("answer")
    if ans is None:
        return None
    v, _, _ = parse_number(str(ans))
    return v if v is not None else str(ans).strip()


def extract_answer_guess(commentary: str, question: str) -> float | None:
    """Heuristic: first percentage or number near the lead of the commentary."""
    if not commentary:
        return None
    # Prefer percentages then plain numbers
    for pat in [
        r"(-?\d+(?:\.\d+)?)\s*%",
        r"\$?\s*(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)",
    ]:
        m = re.search(pat, commentary)
        if m:
            v, _, _ = parse_number(m.group(0))
            if v is not None:
                return float(v)
    return None


def answer_correct(commentary: str, qa: dict, rel: float = 0.01) -> dict:
    gold = gold_answer(qa)
    guess = extract_answer_guess(commentary, (qa or {}).get("question") or "")
    if gold is None or guess is None:
        return {"answer_correct": False, "gold": gold, "guess": guess, "reason": "missing"}
    if isinstance(gold, str):
        ok = str(gold).strip().lower() in commentary.lower()
        return {"answer_correct": ok, "gold": gold, "guess": guess, "reason": "string"}
    g = float(gold)
    # FinQA exe_ans often 0.3254 for 32.54%
    cands = [guess, guess / 100.0, guess * 100.0]
    ok = any(abs(c - g) <= max(rel * abs(g), 1e-4) for c in cands)
    return {"answer_correct": ok, "gold": g, "guess": guess, "reason": "numeric"}

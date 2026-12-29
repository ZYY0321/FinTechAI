"""Paragraph-level claim coverage vs refined number tokens (06口径)."""
from __future__ import annotations

import re
from typing import Any

from agents import number_tokens

_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")
_QUARTER_RE = re.compile(r"^Q[1-4]$", re.I)
# bare list/ordinal markers like "1" / "2." when tiny integers appear as section nums — keep % and $
_ORDINAL_DOT_RE = re.compile(r"^\d{1,2}\.$")


def _strip_token(tok: str) -> str:
    t = (tok or "").strip().replace(",", "").replace("$", "").replace("%", "").replace("x", "").strip()
    return t


def is_year_token(tok: str) -> bool:
    return bool(_YEAR_RE.match(_strip_token(tok)))


def is_quarter_token(tok: str) -> bool:
    return bool(_QUARTER_RE.match((tok or "").strip()))


def is_ordinal_token(tok: str) -> bool:
    """Only dotted list markers like '1.' / '12.' — not bare amounts."""
    return bool(_ORDINAL_DOT_RE.match((tok or "").strip()))


def refined_number_tokens(text: str) -> list[str]:
    """Exclude bare years / quarters / ordinals; dedupe by normalized value."""
    text = text or ""
    out: list[str] = []
    seen: set[str] = set()
    for tok in number_tokens(text):
        if is_year_token(tok) or is_quarter_token(tok) or is_ordinal_token(tok):
            continue
        key = _strip_token(tok)
        # "1." / "2." list markers: regex often captures bare "1" before the dot
        if re.fullmatch(r"\d{1,2}", key) and re.search(rf"(?<![\d.,]){re.escape(key)}\.(?!\d)", text):
            continue
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(tok)
    return out


def _parse_num(x: Any) -> float | None:
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "").replace("$", "").replace("%", "")
    s = re.sub(r"[xX]\s*$", "", s).strip()
    try:
        return float(s)
    except ValueError:
        return None


def _nums_close(a: float, b: float) -> bool:
    if a == b:
        return True
    scale = max(abs(a), abs(b), 1.0)
    return abs(a - b) / scale <= 1e-6 or abs(a - b) < 1e-9


def claim_covers_token(claim: dict, tok: str) -> bool:
    if claim.get("extract_failed") or claim.get("extract_error"):
        return False
    if claim.get("label") == "extract_failed":
        return False
    tv = _parse_num(tok)
    cv = _parse_num(claim.get("value"))
    if tv is not None and cv is not None and _nums_close(tv, cv):
        return True
    # also match operands for derived claims
    for op in claim.get("operands") or []:
        ov = _parse_num(op if not isinstance(op, dict) else op.get("value"))
        if tv is not None and ov is not None and _nums_close(tv, ov):
            return True
    # substring only for distinctive tokens (avoid '1' matching inside '1,234')
    ct = claim.get("claim_text") or ""
    if tok and len(_strip_token(tok)) >= 3 and tok in ct:
        return True
    return False


def paragraph_coverage(commentary: str, claims: list[dict] | None) -> dict:
    """n_claims, n_tokens (refined), n_covered, para_coverage."""
    claims = claims or []
    usable = [
        c
        for c in claims
        if not c.get("extract_failed")
        and not c.get("extract_error")
        and c.get("label") != "extract_failed"
        and (c.get("claim_text") or "") != "(extract_failed)"
    ]
    tokens = refined_number_tokens(commentary or "")
    n_tokens = len(tokens)
    if n_tokens == 0:
        return {
            "n_claims": len(usable),
            "n_tokens": 0,
            "n_covered": 0,
            "para_coverage": 1.0 if usable else 0.0,
        }
    covered_idx: set[int] = set()
    for i, tok in enumerate(tokens):
        if any(claim_covers_token(c, tok) for c in usable):
            covered_idx.add(i)
    n_covered = len(covered_idx)
    return {
        "n_claims": len(usable),
        "n_tokens": n_tokens,
        "n_covered": n_covered,
        "para_coverage": n_covered / n_tokens,
    }

from __future__ import annotations

import re
from typing import Any


def table_to_markdown(table: list[list[Any]] | None) -> str:
    if not table:
        return "(empty table)"
    rows = [[("" if c is None else str(c)).strip() for c in r] for r in table]
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    header = rows[0]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * width) + " |",
    ]
    for r in rows[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


# Prefer full digit runs; only use thousand-comma groups when commas are present.
_NUM_RE = re.compile(
    r"(?P<sign>[-−–]?)\s*"
    r"(?P<body>\(?\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\)?"
    r"(?:\s*(?P<unit>%|bps|pp))?",
    re.I,
)


def parse_number(raw: Any) -> tuple[float | None, str | None, str | None]:
    """Return (value, unit, scale_hint). scale_hint from surrounding words not handled here."""
    if raw is None:
        return None, None, None
    if isinstance(raw, (int, float)):
        return float(raw), None, None
    s = str(raw).strip()
    if not s or s in {"—", "-", "n/a", "N/A", "NA"}:
        return None, None, None
    s_l = s.lower()
    scale = None
    for word, sc in [
        ("billion", "billion"),
        ("million", "million"),
        ("thousand", "thousand"),
        ("bn", "billion"),
        ("mm", "million"),
        ("mn", "million"),
    ]:
        if word in s_l:
            scale = sc
            break
    # Match on original (comma groups), then parse body with commas removed.
    m = _NUM_RE.search(s)
    if not m:
        return None, None, scale
    body = m.group("body").replace("(", "").replace(")", "").replace(",", "")
    try:
        val = float(body)
    except ValueError:
        return None, None, scale
    if m.group("sign") in {"-", "−", "–"} or "(" in str(raw):
        val = -abs(val)
    unit = m.group("unit")
    if unit:
        unit = unit.lower()
    if "%" in s and not unit:
        unit = "%"
    return val, unit, scale


SCALE_TO_MULT = {
    "thousand": 1e3,
    "million": 1e6,
    "billion": 1e9,
    None: 1.0,
    "none": 1.0,
    "percent": 1.0,
    "%": 1.0,
    "bps": 1.0,
}


def normalize_value(val: float, unit: str | None, scale: str | None) -> tuple[float, str]:
    """Normalize to a comparable magnitude; returns (norm_val, family)."""
    u = (unit or "").lower() if unit else ""
    sc = (scale or "").lower() if scale else None
    if u in {"%", "percent", "pct"} or sc in {"percent", "%"}:
        return val, "percent"
    if u == "bps" or sc == "bps":
        return val, "bps"
    mult = SCALE_TO_MULT.get(sc, 1.0)
    return val * mult, "absolute"


def flatten_table_numbers(table: list[list[Any]] | None) -> list[dict]:
    out = []
    if not table:
        return out
    headers = [str(c).strip() if c is not None else "" for c in table[0]]
    for r_i, row in enumerate(table[1:], start=1):
        row = list(row) + [""] * (len(headers) - len(row))
        row_name = str(row[0]).strip() if row else ""
        for c_i, cell in enumerate(row):
            val, unit, scale = parse_number(cell)
            if val is None:
                continue
            out.append(
                {
                    "r": r_i,
                    "c": c_i,
                    "row_name": row_name,
                    "col_name": headers[c_i] if c_i < len(headers) else "",
                    "raw": cell,
                    "value": val,
                    "unit": unit,
                    "scale": scale,
                }
            )
    return out


def texts_join(pre, post) -> str:
    def _as_text(x):
        if x is None:
            return ""
        if isinstance(x, list):
            return "\n".join(str(i) for i in x)
        return str(x)

    return (_as_text(pre) + "\n" + _as_text(post)).strip()

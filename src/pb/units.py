from __future__ import annotations

import re

KATHA_SQFT = 720.0
DECIMAL_SQFT = 435.6
SQM_SQFT = 10.7639

_NUM = r"(\d+(?:\.\d+)?)"
_MULT = [
    (r"(cr|crs|crore|crores)\b", 10_000_000),
    (r"(l|lac|lacs|lakh|lakhs)\b", 100_000),
    (r"(k|thousand)\b", 1_000),
]


def _clean(s: str) -> str:
    s = s.lower().replace("₹", " ").replace(",", "")
    s = re.sub(r"\brs\.?", " ", s)
    s = re.sub(r"(\d)([a-z])", r"\1 \2", s)  # "45L" -> "45 l"
    return " ".join(s.split())


def parse_price(s: str | int | float | None) -> int | None:
    """Rupees from forms like '45 L', '₹45,00,000', '1.2 Cr', '18.5K'. None if unparseable."""
    if s is None or s == "":
        return None
    if isinstance(s, (int, float)):
        return int(round(s))
    text = _clean(str(s))
    hits = [(m.start(), float(m.group(1)) * mult) for pat, mult in _MULT
            for m in [re.search(_NUM + r"\s*" + pat, text)] if m]
    if hits:  # a range like "85.5 L - 1.1 Cr": the first figure is the price
        return int(round(min(hits)[1]))
    m = re.search(_NUM, text)
    if m and re.fullmatch(r"[\d.\s]*(/?\s*(per )?month|pm|onwards)?\s*", text):
        return int(round(float(m.group(1))))
    return None


def _unit_factor(unit: str | None) -> float | None:
    if not unit:
        return None
    u = unit.lower().replace(".", "").replace(" ", "")
    if u.startswith(("katha", "kattha", "kotha", "khata", "cottah", "kottah")):
        return KATHA_SQFT
    if u.startswith("bigha"):
        return 20 * KATHA_SQFT
    if u.startswith(("sqyd", "sqyard", "squareyard", "yd", "yard")):
        return 9.0
    if u.startswith("acre"):
        return 43_560.0
    if u.startswith("cent"):
        return DECIMAL_SQFT
    if u.startswith("decimal") or u == "dec":
        return DECIMAL_SQFT
    if u in ("sqm", "sqmt", "sqmtr", "sqmeter", "sqmetre", "sqmeters", "sqmetres", "m2"):
        return SQM_SQFT
    if u.startswith("sqft") or u in ("sft", "ft2", "sqfeet"):
        return 1.0
    return None


def parse_area(value: str | float | int | None, unit: str | None) -> float | None:
    """Square feet from a number or text plus an optional unit (sqft, katha, decimal, sqm)."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        num, text_unit = float(value), None
    else:
        text = str(value).lower().replace(",", "")
        m = re.search(_NUM, text)
        if not m:
            return None
        num = float(m.group(1))
        text_unit = text[m.end():].strip()
        text_unit = text_unit if re.search(r"[a-z]", text_unit) else None
    factor = _unit_factor(unit) or _unit_factor(text_unit)
    if factor is None:
        if (unit or text_unit) and not re.fullmatch(r"(sq\.?\s*)?(ft|feet)?\.?", (text_unit or "").strip()):
            return None  # a unit we don't know: better "missing area" than a wrong size
        factor = 1.0
    return round(num * factor, 2)

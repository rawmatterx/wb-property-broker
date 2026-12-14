from __future__ import annotations

from statistics import median


def lin(x: float | None, x0: float, x1: float) -> float:
    """0–100 linear: x0 -> 0, x1 -> 100, clamped. Works for descending ranges. None -> 0."""
    if x is None:
        return 0.0
    t = (x - x0) / (x1 - x0)
    return round(max(0.0, min(1.0, t)) * 100, 4)


def grade_for(total: float) -> str:
    if total >= 80:
        return "A"
    if total >= 65:
        return "B"
    if total >= 50:
        return "C"
    return "D"


def safe_median(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    return median(values) if values else None

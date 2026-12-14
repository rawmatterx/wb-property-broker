"""Budget bands: contiguous price ranges, each reported separately."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Band:
    key: str
    label: str
    min: int   # exclusive (0 for the first band)
    max: int   # inclusive


def bands(settings: dict) -> list[Band]:
    raw = settings.get("budget_bands")
    if not raw:
        b = settings.get("budget")
        return [Band("all", "All budgets", 0, int(b))] if b else []
    out, lo = [], 0
    for r in sorted(raw, key=lambda r: r["max"]):
        out.append(Band(r["key"], r["label"], lo, int(r["max"])))
        lo = int(r["max"])
    return out


def max_budget(settings: dict) -> int | None:
    b = bands(settings)
    return b[-1].max if b else None


def band_for(price: float | None, settings: dict) -> str | None:
    if price is None:
        return None
    for b in bands(settings):
        if b.min < price <= b.max:
            return b.key
    return None

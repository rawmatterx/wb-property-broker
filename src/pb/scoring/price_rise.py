from __future__ import annotations

from dataclasses import dataclass

from pb.scoring.util import lin

NEUTRAL = 50.0


@dataclass
class PriceRiseCtx:
    growth_pct: float               # built-up growth percentile, 0–100 (50 if unknown)
    uc_metro_km: float | None       # straight-line km to nearest under-construction metro station
    road_project_km: float | None   # km to nearest listed road/flyover project
    rent_change_pct: float | None   # annual % change in locality rents (None until 3 months of data)
    price_to_market_value: float | None  # listing psf / government market value psf
    psf_vs_median_pct: float | None      # % above (+) or below (-) locality median psf


def infra_score(uc_metro_km, road_project_km) -> float:
    s = 0.0
    if uc_metro_km is not None:
        s = 100.0 if uc_metro_km <= 1.5 else 50.0 if uc_metro_km <= 3.0 else 0.0
    if road_project_km is not None and road_project_km <= 2.0:
        s += 25.0
    return min(s, 100.0)


def price_rise_score(c: PriceRiseCtx) -> float:
    rent = NEUTRAL if c.rent_change_pct is None else lin(c.rent_change_pct, -5, 15)
    mv = NEUTRAL if c.price_to_market_value is None else lin(c.price_to_market_value, 2.0, 1.0)
    disc = NEUTRAL if c.psf_vs_median_pct is None else lin(c.psf_vs_median_pct, 20, -20)
    return round(0.30 * c.growth_pct + 0.25 * infra_score(c.uc_metro_km, c.road_project_km)
                 + 0.15 * rent + 0.15 * mv + 0.15 * disc, 2)

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from pb.config import Config
from pb.geo import haversine_km
from pb.models import Listing
from pb.scoring.util import lin, safe_median

MIN_LOCAL_COMPS = 5
NEIGHBOUR_MAX_KM = 8.0


@dataclass
class RentEstimate:
    rent: int | None
    comps: int
    confidence: str  # "ok" | "low" | "none"


def _neighbours(cfg: Config, locality: str, n: int = 3) -> list[str]:
    """Nearby areas on the same side of the river, nearest first."""
    a = cfg.area(locality)
    if not a:
        return []
    near = [(haversine_km(a.lat, a.lng, o.lat, o.lng), o.name) for o in cfg.areas
            if o.name != a.name and o.bank == a.bank]
    return [name for d, name in sorted(near) if d <= NEIGHBOUR_MAX_KM][:n]


def shrink_by_confidence(score: float, comps: int) -> float:
    """With 1–2 comparables, pull the yield score part of the way to a neutral 50."""
    if comps <= 0 or comps >= 3:
        return score
    return 50 + (score - 50) * comps / 3


def _comps(conn, lst: Listing, localities: list[str], since: str, comp_type: str) -> list[float]:
    q = ("select price, area_sqft, bhk, subtype from listings where kind='rent' and type=? "
         f"and locality in ({','.join('?' * len(localities))}) and invalid_reason is null "
         "and last_seen>=? and area_sqft between ? and ?")
    band = 0.1 if lst.type in ("flat", "house") and lst.bhk is None else 0.2  # no BHK: match size tighter
    rows = conn.execute(q, (comp_type, *localities, since, lst.area_sqft * (1 - band),
                            lst.area_sqft * (1 + band))).fetchall()
    out = []
    for r in rows:
        if lst.type in ("flat", "house") and lst.bhk is not None and r["bhk"] != lst.bhk:
            continue
        if lst.type == "commercial" and lst.subtype and r["subtype"] and r["subtype"] != lst.subtype:
            continue
        out.append(r["price"] / r["area_sqft"])
    return out


def estimate_rent(conn: sqlite3.Connection, cfg: Config, lst: Listing, today: date) -> RentEstimate:
    if lst.type == "plot" or not lst.area_sqft:
        return RentEstimate(None, 0, "none")
    since = (today - timedelta(days=int(cfg.settings.get("rent_comp_days", 120)))).isoformat()
    types = [lst.type] + (["flat"] if lst.type == "house" else [])  # houses fall back to flat rents
    psf: list[float] = []
    for t in types:
        psf = _comps(conn, lst, [lst.locality], since, t)
        if len(psf) < MIN_LOCAL_COMPS:
            psf = _comps(conn, lst, [lst.locality, *_neighbours(cfg, lst.locality)], since, t)
        if psf:
            break
    n = len(psf)
    if n == 0:
        return RentEstimate(None, 0, "none")
    return RentEstimate(round(safe_median(psf) * lst.area_sqft), n, "ok" if n >= 3 else "low")


def yield_score(lst: Listing, rent: int | None, total_cost: int, cfg) -> tuple[float, float | None]:
    """(score 0–100, net yield as a fraction). Pre-leased commercial uses its actual rent."""
    if lst.pre_leased_rent:
        rent = lst.pre_leased_rent
    if not rent or not total_cost:
        return 0.0, None
    tax = cfg.settings.get("property_tax_pct_of_annual_rent", 0.05) * rent * 12
    net = (rent * 11 - (lst.maintenance or 0) * 12 - tax) / total_cost
    lo, hi = (3.0, 9.0) if lst.type == "commercial" else (1.5, 5.5)
    return lin(net * 100, lo, hi), round(net, 5)

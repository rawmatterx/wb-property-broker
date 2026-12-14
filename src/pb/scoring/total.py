from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta

from pb.config import Config
from pb.costs import cash_flow, emi, total_cost
from pb.geo import haversine_km
from pb.bands import max_budget
from pb.models import Listing, Result
from pb.satellite import flood_shares, growth_percentiles
from pb.scoring.commercial import commercial_location_score
from pb.scoring.land import land_score
from pb.scoring.price_rise import PriceRiseCtx, price_rise_score
from pb.scoring.transport import transport_score
from pb.scoring.util import grade_for, safe_median
from pb.scoring.weights import LABELS, WEIGHTS
from pb.scoring.yield_ import estimate_rent, shrink_by_confidence, yield_score

FLOOD_SHARE_LIMIT = 0.15
CHEAP_LIMIT_PCT = -30.0
PLOT_NOTE = "Capital gain only, no rental income"


def _enrichment(conn, lid) -> dict:
    row = conn.execute("select json from enrichment where listing_id=?", (lid,)).fetchone()
    return json.loads(row[0]) if row else {}


def _median_psf(conn, lst: Listing, today: date) -> tuple[float | None, int]:
    since = (today - timedelta(days=120)).isoformat()
    rows = conn.execute("select price, area_sqft from listings where kind='sale' and type=? and locality=? "
                        "and invalid_reason is null and last_seen>=?", (lst.type, lst.locality, since)).fetchall()
    vals = [r["price"] / r["area_sqft"] for r in rows if r["area_sqft"]]
    return safe_median(vals), len(vals)


def rent_change_pct(conn, locality: str) -> float | None:
    """Annualised % change in median rent/sq ft; None until rent data spans 90 days."""
    rows = conn.execute("select first_seen, price, area_sqft from listings where kind='rent' and locality=? "
                        "and invalid_reason is null and area_sqft>0", (locality,)).fetchall()
    if not rows:
        return None
    days = [date.fromisoformat(r["first_seen"]) for r in rows]
    lo, hi = min(days), max(days)
    span = (hi - lo).days
    if span < 90:
        return None
    old = [r["price"] / r["area_sqft"] for r, d in zip(rows, days) if (d - lo).days <= 90]
    new = [r["price"] / r["area_sqft"] for r, d in zip(rows, days) if (hi - d).days <= 90]
    mo, mn = safe_median(old), safe_median(new)
    if not mo or not mn:
        return None
    return round((mn / mo - 1) * 100 * 365 / span, 2)


def _market_value_psf(cfg: Config, lst: Listing) -> float | None:
    v = (cfg.market_value.get(lst.locality) or {}).get(lst.type)
    if isinstance(v, dict):
        v = v.get("psf")
    return float(v) if v else None


def _nearest_project_km(cfg: Config, here) -> float | None:
    projects = (cfg.infra or {}).get("projects", [])
    if not here or not projects:
        return None
    return round(min(haversine_km(*here, p["lat"], p["lng"]) for p in projects), 2)


def _flagged_builder(cfg: Config, builder: str | None) -> str | None:
    if not builder:
        return None
    b = builder.lower()
    for f in (cfg.builders or {}).get("flagged", []):
        if f["name"].lower() in b:
            return f.get("reason", "delayed or lapsed WBRERA project")
    return None


def _flood_prone(cfg: Config, locality: str, flood: dict[str, float]) -> bool:
    listed = {x.lower() for x in (cfg.waterlogging or {}).get("localities", [])}
    return locality.lower() in listed or flood.get(locality, 0.0) > FLOOD_SHARE_LIMIT


def score_listing(conn: sqlite3.Connection, cfg: Config, lst: Listing, today: date,
                  growth: dict[str, float] | None = None, flood: dict[str, float] | None = None) -> Result:
    risks: list[str] = []
    extras: dict = {}
    if not lst.price or not lst.area_sqft:
        return Result(total=0.0, grade="D", rejected_reason="missing price/area",
                      risks=["Listing has no price or no area"])
    growth = growth if growth is not None else growth_percentiles(conn, [lst.locality])
    flood = flood if flood is not None else flood_shares(conn)
    enr = _enrichment(conn, lst.id) if lst.id else {}
    here = (enr["lat"], enr["lng"]) if "lat" in enr else ((lst.lat, lst.lng) if lst.lat else None)
    cost = total_cost(lst, cfg)
    extras["cost"] = vars(cost)
    weights = WEIGHTS[lst.type]
    comp: dict[str, float] = {}

    rent = None
    if "yield" in weights:
        est = estimate_rent(conn, cfg, lst, today)
        rent = lst.pre_leased_rent or est.rent
        comp["yield"], net = yield_score(lst, rent, cost.total, cfg)
        if not lst.pre_leased_rent:
            comp["yield"] = shrink_by_confidence(comp["yield"], est.comps)
        extras.update(rent=rent, rent_comps=est.comps, rent_confidence=est.confidence,
                      net_yield=net, gross_yield=round(rent * 12 / lst.price, 5) if rent else None)
        if lst.pre_leased_rent:
            extras["rent_confidence"] = "pre-leased"
        elif est.confidence == "none":
            risks.append("No rent comparables found")
        elif est.confidence == "low":
            risks.append(f"Rent estimate based on only {est.comps} comparable listing(s)")
    else:
        risks.append(PLOT_NOTE)

    if "transport" in weights:
        if "metro_km" in enr:
            comp["transport"] = transport_score(enr)
        else:
            comp["transport"] = 50.0
            risks.append("Transit data missing (Google Maps lookup not run) — neutral score used")
    if enr.get("approx_location"):
        risks.append("Exact location unknown — area centre used for distances")

    med, n_med = _median_psf(conn, lst, today)
    psf = lst.price / lst.area_sqft
    vs_median = round((psf / med - 1) * 100, 1) if med and n_med >= 3 else None
    mv = _market_value_psf(cfg, lst)
    ctx = PriceRiseCtx(growth_pct=growth.get(lst.locality, 50.0), uc_metro_km=enr.get("metro_uc_km"),
                       road_project_km=_nearest_project_km(cfg, here),
                       rent_change_pct=rent_change_pct(conn, lst.locality),
                       price_to_market_value=round(psf / mv, 3) if mv else None,
                       psf_vs_median_pct=vs_median)
    comp["price_rise"] = price_rise_score(ctx)
    extras.update(psf=round(psf), median_psf=round(med) if med else None, psf_vs_median_pct=vs_median,
                  market_value_psf=mv, growth_pct=ctx.growth_pct, rent_change_pct=ctx.rent_change_pct)

    if "land" in weights:
        comp["land"] = land_score(lst)
        if lst.road_width_ft is None:
            risks.append("Road width not stated")
    if "commercial_location" in weights:
        comp["commercial_location"] = commercial_location_score(lst, enr)

    total = sum(weights[k] / 100 * comp[k] for k in weights)

    # penalties
    if _flood_prone(cfg, lst.locality, flood):
        total -= 8
        risks.append("Area prone to waterlogging/flooding (−8)")
        if lst.floor == 0:
            total -= 3
            risks.append("Ground floor in a waterlogging-prone area (−3)")
    reason = _flagged_builder(cfg, lst.builder)
    if reason:
        total -= 5
        risks.append(f"Builder flagged: {reason} (−5)")
    if lst.possession == "under_construction":
        risks.append("Under construction: rent starts only after possession")
    total = round(max(0.0, min(100.0, total)), 1)

    # automatic rejects
    rejected = None
    if lst.type in ("flat", "commercial") and lst.possession == "under_construction" and not lst.rera_no:
        rejected = "Under construction with no WBRERA registration"
    elif vs_median is not None and vs_median < CHEAP_LIMIT_PCT and not lst.price_note:
        rejected = (f"Price {abs(vs_median):.0f}% below area average with no stated reason "
                    "(possible title or legal issue)")
    elif lst.type in ("plot", "house") and lst.land_type != "bastu":
        rejected = "Land type not confirmed as homestead (bastu) — conversion/mutation risk"
    elif lst.type == "plot" and lst.road_width_ft is not None and lst.road_width_ft < 8:
        rejected = "Plot reached by a road under 8 ft"

    # money
    loan = cfg.settings.get("loan", {})
    principal = round(lst.price * (1 - loan.get("down_payment", 0.2)))
    e = emi(principal, loan.get("annual_rate", 0.0875), int(loan.get("years", 20)))
    extras.update(emi=e, loan_principal=principal, enrichment=enr)
    if rent:
        extras["cash_flow"] = cash_flow(rent, e, lst.maintenance or 0)

    why = [f"Strong {LABELS[k]} ({v:.0f}/100)" for k, v in
           sorted(comp.items(), key=lambda kv: -kv[1]) if v >= 70][:2]
    return Result(total=total, grade="D" if rejected else grade_for(total), components=comp,
                  rejected_reason=rejected, why=why, risks=risks, extras=extras)


def _eligible(conn, cfg: Config, today: date, localities: list[str] | None) -> list[sqlite3.Row]:
    s = cfg.settings
    since = (today - timedelta(days=30)).isoformat()
    rows = conn.execute("select * from listings where kind='sale' and last_seen>=?", (since,)).fetchall()
    types = set(s.get("types", ["flat", "house", "plot", "commercial"]))
    budget = max_budget(s)
    lo, hi = s.get("bhk_range", [None, None])
    out = []
    for r in rows:
        if localities and r["locality"] not in localities:
            continue
        if r["type"] not in types:
            continue
        if budget and r["price"] and r["price"] > budget:
            continue
        if r["type"] in ("flat", "house") and r["bhk"] is not None and lo is not None \
                and not (lo <= r["bhk"] <= hi):
            continue
        out.append(r)
    return out


def score_all(conn: sqlite3.Connection, cfg: Config, today: date, localities: list[str] | None,
              notes: list[str] | None = None, skipped_sites: list[str] | None = None) -> int:
    rows = _eligible(conn, cfg, today, localities)
    cur = conn.execute("insert into runs (started_on, notes_json) values (?,?)",
                       (today.isoformat(), json.dumps({"notes": notes or [], "skipped_sites": skipped_sites or []})))
    run_id = cur.lastrowid
    covered = {r["locality"] for r in rows if r["last_seen"] == today.isoformat()}
    for loc in sorted(covered):
        conn.execute("insert into run_localities values (?,?)", (run_id, loc))
    growth = growth_percentiles(conn, [a.name for a in cfg.areas] + sorted({r["locality"] for r in rows}))
    flood = flood_shares(conn)
    for r in rows:
        lst = Listing.from_row(r)
        res = score_listing(conn, cfg, lst, today, growth, flood)
        if r["invalid_reason"] and not res.rejected_reason:
            res.rejected_reason, res.grade = r["invalid_reason"], "D"
        for k, v in res.components.items():
            conn.execute("insert into scores values (?,?,?,?)", (run_id, lst.id, k, v))
        conn.execute("insert into results values (?,?,?,?,?,?)",
                     (run_id, lst.id, res.total, res.grade, res.rejected_reason,
                      json.dumps({"why": res.why, "risks": res.risks, "extras": res.extras})))
    conn.commit()
    return run_id

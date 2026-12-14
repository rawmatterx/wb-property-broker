from __future__ import annotations

from dataclasses import dataclass

from pb.models import Listing


@dataclass
class CostBreakdown:
    price: int
    stamp_duty: int
    registration: int
    gst: int
    broker: int
    total: int


def _stamp_rate(price: int, slabs: list[dict]) -> float:
    for s in slabs:
        if s.get("upto") is None or price <= s["upto"]:
            return s["rate"]
    return slabs[-1]["rate"] if slabs else 0.0


def _gst_rate(lst: Listing, costs: dict) -> float:
    if lst.possession != "under_construction" or lst.type == "plot":
        return 0.0
    gst = costs.get("gst", {})
    if lst.type == "commercial":
        return gst.get("commercial", 0.0)
    aff = costs.get("affordable", {})
    if lst.price <= aff.get("max_price", 0) and (lst.area_sqft or 1e9) <= aff.get("max_carpet_sqft", 0):
        return gst.get("affordable", 0.0)
    return gst.get("residential", 0.0)


def total_cost(lst: Listing, cfg) -> CostBreakdown:
    c = cfg.costs
    p = int(lst.price or 0)
    stamp = round(p * _stamp_rate(p, c.get("stamp_duty_slabs", [])))
    reg = round(p * c.get("registration_pct", 0.0))
    gst = round(p * _gst_rate(lst, c))
    broker = round(p * c.get("broker_pct", 0.0))
    return CostBreakdown(p, stamp, reg, gst, broker, p + stamp + reg + gst + broker)


def emi(principal: int, annual_rate: float, years: int) -> int:
    if principal <= 0:
        return 0
    r, n = annual_rate / 12, years * 12
    if r == 0:
        return round(principal / n)
    f = (1 + r) ** n
    return round(principal * r * f / (f - 1))


def cash_flow(rent: int, emi_amount: int, maintenance: int) -> int:
    return int(rent - emi_amount - maintenance)

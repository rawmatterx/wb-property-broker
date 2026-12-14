from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pb.config import Config
from pb.models import KINDS, PROPERTY_TYPES, Listing
from pb.units import parse_area, parse_price

_BOOL_FIELDS = ("approved_layout", "corner", "frontage")
_INT_FIELDS = ("bhk", "floor")
_PRICE_FIELDS = ("maintenance", "pre_leased_rent")
_TEXT_FIELDS = ("title", "project", "builder", "rera_no", "possession", "furnishing",
                "land_type", "subtype", "price_note")


@dataclass
class IngestStats:
    added: int = 0
    updated: int = 0
    merged: int = 0
    invalid: int = 0


def project_key(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def map_locality(cfg: Config, raw: str | None, title: str | None) -> str:
    raw = (raw or "").strip()
    a = cfg.area(raw)
    if a:
        return a.name
    hay = f"{raw} {title or ''}".lower()
    best = None
    for area in cfg.areas:
        for alias in [area.name, *area.aliases]:
            if alias.lower() in hay and (best is None or len(alias) > len(best[1])):
                best = (area.name, alias)
    return best[0] if best else raw


def nearest_area(cfg: Config, lat: float, lng: float) -> str | None:
    """The nearest configured area whose own radius contains the point. For site localities that
    are roads spanning several areas (e.g. "Bt Road"). Kept tight: a looser distance put central
    Kolkata in Howrah, across the river."""
    from pb.geo import haversine_km
    best = min(((haversine_km(lat, lng, a.lat, a.lng), a) for a in cfg.areas),
               key=lambda t: t[0], default=None)
    return best[1].name if best and best[0] <= best[1].radius_km else None


def _to_bool(v):
    if v is None or isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("yes", "true", "1", "y")


def _to_int(v):
    if v in (None, ""):
        return None
    m = re.search(r"-?\d+", str(v))
    return int(m.group()) if m else None


def _to_float(v):
    m = re.search(r"-?\d+(\.\d+)?", str(v)) if v not in (None, "") else None
    return float(m.group()) if m else None


def normalise(rec: dict, cfg: Config) -> tuple[Listing | None, str | None]:
    """Turn one extracted record into a Listing. Returns (listing, invalid_reason)."""
    t = str(rec.get("type", "")).lower().strip()
    k = str(rec.get("kind", "sale")).lower().strip()
    if t not in PROPERTY_TYPES or k not in KINDS:
        return None, f"unknown type/kind: {t}/{k}"
    lst = Listing(type=t, kind=k, locality=map_locality(cfg, rec.get("locality"), rec.get("title")))
    for f in _TEXT_FIELDS:
        if rec.get(f) not in (None, ""):
            setattr(lst, f, str(rec[f]).strip())
    for f in _INT_FIELDS:
        setattr(lst, f, _to_int(rec.get(f)))
    for f in _PRICE_FIELDS:
        setattr(lst, f, parse_price(rec.get(f)))
    for f in _BOOL_FIELDS:
        setattr(lst, f, _to_bool(rec.get(f)))
    lst.road_width_ft = _to_float(rec.get("road_width_ft"))
    if lst.land_type:
        lst.land_type = lst.land_type.lower()
    if lst.possession:
        p = lst.possession.lower()
        lst.possession = "under_construction" if ("under" in p or "construction" in p or "new launch" in p) else "ready"
    lst.price = parse_price(rec.get("price"))
    area = parse_area(rec.get("area"), rec.get("area_unit"))
    land = parse_area(rec.get("land_area"), rec.get("land_area_unit"))
    if t == "plot":
        land = land or area
        area = land
    lst.area_sqft, lst.land_area_sqft = area, land
    for f in ("lat", "lng"):
        setattr(lst, f, _to_float(rec.get(f)))
    if not cfg.area(lst.locality) and lst.lat is not None and lst.lng is not None:
        lst.locality = nearest_area(cfg, lst.lat, lst.lng) or lst.locality
    reason = None if (lst.price and lst.area_sqft) else "missing price/area"
    return lst, reason


def _within(a, b, pct) -> bool:
    if not a or not b:
        return False
    return abs(a - b) <= pct * max(a, b)


def _find_duplicate(conn: sqlite3.Connection, lst: Listing, source: str) -> int | None:
    """The same sale listing seen on another site. Never merges rents (each is a comparable)
    or two listings from one site (they are separate units). A missing project or BHK on
    either side counts as a match."""
    if not lst.price or not lst.area_sqft or lst.kind != "sale":
        return None
    pk = project_key(lst.project) or ""
    rows = conn.execute(
        "select id, area_sqft, price, bhk, coalesce(project_key,'') pk from listings "
        "where type=? and kind=? and locality=? and invalid_reason is null",
        (lst.type, lst.kind, lst.locality)).fetchall()
    for r in rows:
        if conn.execute("select 1 from listing_urls where listing_id=? and source=?",
                        (r["id"], source)).fetchone():
            continue
        if (r["pk"] == pk or not r["pk"] or not pk) \
                and (r["bhk"] == lst.bhk or r["bhk"] is None or lst.bhk is None) \
                and _within(r["area_sqft"], lst.area_sqft, 0.05) and _within(r["price"], lst.price, 0.03):
            return r["id"]
    return None


def _insert(conn, lst: Listing, reason, today: str) -> int:
    lst.first_seen = lst.last_seen = today
    data = {c: getattr(lst, c) for c in Listing.column_names() if c != "id"}
    data["invalid_reason"] = reason
    data["project_key"] = project_key(lst.project)
    cols = ",".join(data)
    cur = conn.execute(f"insert into listings ({cols}) values ({','.join('?' * len(data))})",
                       list(data.values()))
    return cur.lastrowid


def ingest_records(conn: sqlite3.Connection, records: list[dict], today: date, cfg: Config) -> IngestStats:
    s = IngestStats()
    day = today.isoformat()
    for rec in records:
        lst, reason = normalise(rec, cfg)
        if lst is None:
            s.invalid += 1
            continue
        url, source = rec.get("url"), rec.get("source", "")
        known = conn.execute("select listing_id from listing_urls where url=?", (url,)).fetchone() if url else None
        if known:
            lid = known[0]
            old = conn.execute("select price, invalid_reason from listings where id=?", (lid,)).fetchone()
            conn.execute("update listings set last_seen=? where id=?", (day, lid))
            if old and old["invalid_reason"] and reason is None:  # e.g. "Price on request" now priced
                conn.execute("update listings set area_sqft=?, land_area_sqft=?, invalid_reason=null "
                             "where id=?", (lst.area_sqft, lst.land_area_sqft, lid))
            if lst.price and old and old["price"] != lst.price:
                conn.execute("update listings set price=? where id=?", (lst.price, lid))
                conn.execute("insert into price_history values (?,?,?)", (lid, day, lst.price))
            s.updated += 1
            continue
        dup = _find_duplicate(conn, lst, source) if reason is None else None
        if dup:
            conn.execute("update listings set last_seen=? where id=?", (day, dup))
            conn.execute("insert or ignore into listing_urls values (?,?,?)", (dup, source, url))
            s.merged += 1
            continue
        lid = _insert(conn, lst, reason, day)
        if url:
            conn.execute("insert or ignore into listing_urls values (?,?,?)", (lid, source, url))
        if lst.price:
            conn.execute("insert into price_history values (?,?,?)", (lid, day, lst.price))
        if reason:
            s.invalid += 1
        else:
            s.added += 1
    conn.commit()
    return s


def ingest_file(conn: sqlite3.Connection, path: Path, today: date, cfg: Config) -> IngestStats:
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict):
        data = data.get("listings", [])
    return ingest_records(conn, data, today, cfg)

"""Google Maps lookups (Geocoding, Routes, Places New), cached in SQLite."""
from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import date

import requests

from pb.config import Config
from pb.geo import haversine_km
from pb.models import Listing

MAX_GEOCODE_OFFSET_KM = 6.0  # a geocode further than this from its area centre is treated as a miss
GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
PLACES_URL = "https://places.googleapis.com/v1/places:searchNearby"

BUS_TYPES = ["bus_stop", "bus_station"]
COMMERCIAL_TYPES = ["store", "bank", "restaurant", "cafe", "pharmacy", "supermarket"]
MISSING_KEY_MSG = "GOOGLE_MAPS_API_KEY not set — transit scores skipped"
DENIED_MSG = ("Google Maps refused the requests ({}) — check billing and that the Geocoding, "
              "Routes and Places APIs are enabled; transit scores skipped for those listings.")


class MapsDenied(requests.RequestException):
    """Google answered but refused (bad key, billing off, quota). Never cached."""


def _check(r) -> dict:
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or "error" in data:
        err = data.get("error") or {}
        raise MapsDenied(err.get("status") or f"HTTP {r.status_code}")
    return data


class MapsClient:
    def __init__(self, api_key: str, conn: sqlite3.Connection, timeout: float = 20):
        self._key = api_key
        self.conn = conn
        self.timeout = timeout
        self.calls = 0

    # --- cache -----------------------------------------------------------
    def _cached(self, key: str):
        row = self.conn.execute("select json from geo_cache where key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def _store(self, key: str, value) -> None:
        self.conn.execute("insert or replace into geo_cache values (?,?,?)",
                          (key, json.dumps(value), date.today().isoformat()))
        self.conn.commit()

    # --- APIs ------------------------------------------------------------
    def geocode(self, query: str) -> tuple[float, float] | None:
        key = f"geocode:{query.lower().strip()}"
        hit = self._cached(key)
        if hit is not None:
            return tuple(hit) if hit else None
        self.calls += 1
        r = requests.get(GEOCODE_URL, params={"address": query, "key": self._key,
                                              "region": "in"}, timeout=self.timeout)
        data = _check(r)
        if data.get("status") not in ("OK", "ZERO_RESULTS"):
            raise MapsDenied(data.get("status") or "unknown status")
        out = None
        if data.get("status") == "OK" and data.get("results"):
            loc = data["results"][0]["geometry"]["location"]
            out = (loc["lat"], loc["lng"])
        self._store(key, list(out) if out else [])
        return out

    def walk_km(self, origin: tuple[float, float], dest: tuple[float, float]) -> float | None:
        key = "walk:%.5f,%.5f>%.5f,%.5f" % (*origin, *dest)
        hit = self._cached(key)
        if hit is not None:
            return hit.get("km")
        self.calls += 1

        def ll(p):
            return {"location": {"latLng": {"latitude": p[0], "longitude": p[1]}}}

        r = requests.post(ROUTES_URL, json={"origin": ll(origin), "destination": ll(dest),
                                            "travelMode": "WALK"},
                          headers={"X-Goog-Api-Key": self._key,
                                   "X-Goog-FieldMask": "routes.distanceMeters"},
                          timeout=self.timeout)
        routes = _check(r).get("routes") or []
        km = round(routes[0]["distanceMeters"] / 1000, 2) if routes else None
        self._store(key, {"km": km})
        return km

    def count_places(self, lat: float, lng: float, types: list[str], radius_m: int) -> int:
        key = "places:%.5f,%.5f:%s:%d" % (lat, lng, ",".join(types), radius_m)
        hit = self._cached(key)
        if hit is not None:
            return hit["n"]
        self.calls += 1
        r = requests.post(PLACES_URL, json={
            "includedTypes": types, "maxResultCount": 20,
            "locationRestriction": {"circle": {"center": {"latitude": lat, "longitude": lng},
                                               "radius": float(radius_m)}}},
            headers={"X-Goog-Api-Key": self._key, "X-Goog-FieldMask": "places.id"},
            timeout=self.timeout)
        n = len(_check(r).get("places") or [])
        self._store(key, {"n": n})
        return n


def client_from_env(conn: sqlite3.Connection) -> MapsClient | None:
    key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    return MapsClient(key, conn) if key else None


def _stations(cfg: Config, kind: str, status: str) -> list[dict]:
    return [s for s in cfg.transit.get("stations", [])
            if s.get("kind") == kind and s.get("status") == status]


def _nearest_walk(client: MapsClient, here, stations, top: int = 3):
    if not stations:
        return None, None
    ranked = sorted(stations, key=lambda s: haversine_km(*here, s["lat"], s["lng"]))[:top]
    best = (None, None)
    for s in ranked:
        km = client.walk_km(here, (s["lat"], s["lng"]))
        if km is not None and (best[0] is None or km < best[0]):
            best = (km, s["name"])
    return best


def enrich_listing(client: MapsClient, cfg: Config, lst: Listing) -> dict:
    approx = False
    here = (lst.lat, lst.lng) if lst.lat is not None and lst.lng is not None else None
    if here is None:
        q = ", ".join(x for x in (lst.project or lst.title, lst.locality.split(" / ")[0],
                                  "Kolkata, West Bengal") if x)
        here = client.geocode(q)
    area = cfg.area(lst.locality)
    if here is not None and area and haversine_km(*here, area.lat, area.lng) > MAX_GEOCODE_OFFSET_KM:
        here = None  # a point this far off is a geocoder fallback (often the Kolkata city centre)
    if here is None and area:
        here, approx = (area.lat, area.lng), True
    if here is None:
        return {"error": "no location"}
    out = {"lat": here[0], "lng": here[1], "approx_location": approx}
    out["metro_km"], out["metro_station"] = _nearest_walk(client, here, _stations(cfg, "metro", "operational"))
    out["rail_km"], out["rail_station"] = _nearest_walk(client, here, _stations(cfg, "rail", "operational"))
    uc = _stations(cfg, "metro", "under_construction")
    out["metro_uc_km"] = round(min(haversine_km(*here, s["lat"], s["lng"]) for s in uc), 2) if uc else None
    out["bus_stops_500m"] = client.count_places(*here, BUS_TYPES, 500)
    if lst.type == "commercial":
        out["commercial_poi_500m"] = client.count_places(*here, COMMERCIAL_TYPES, 500)
    return out


@dataclass
class EnrichStats:
    done: int = 0
    skipped: int = 0
    failed: int = 0
    message: str | None = None
    api_calls: int = 0


def enrich_all(conn: sqlite3.Connection, cfg: Config, client: MapsClient | None) -> EnrichStats:
    rows = conn.execute(
        "select l.* from listings l left join enrichment e on e.listing_id=l.id "
        "where l.kind='sale' and l.invalid_reason is null and e.listing_id is null").fetchall()
    if client is None:
        return EnrichStats(skipped=len(rows), message=MISSING_KEY_MSG)
    s = EnrichStats()
    for r in rows:
        lst = Listing.from_row(r)
        try:
            e = enrich_listing(client, cfg, lst)
        except MapsDenied as exc:  # refused: nothing cached, so the next run retries
            s.failed += 1
            s.message = DENIED_MSG.format(exc)
            continue
        except requests.RequestException as exc:  # network trouble: try again next run
            s.failed += 1
            s.message = f"Some Google Maps lookups failed ({type(exc).__name__}); retried next run."
            continue
        if "error" in e:
            s.failed += 1
            continue
        conn.execute("insert or replace into enrichment values (?,?,?)",
                     (lst.id, json.dumps(e), date.today().isoformat()))
        conn.execute("update listings set lat=?, lng=? where id=?", (e["lat"], e["lng"], lst.id))
        s.done += 1
    conn.commit()
    s.api_calls = client.calls
    return s

"""Per-locality satellite features from Google Earth Engine.

built_2018 / built_latest: share of the area classed as built-up by Dynamic World
(median 'built' probability over the year > 0.5). flood_share: share of the area where
JRC Global Surface Water saw water at least 25% of the time.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import date
from typing import Protocol

from pb.config import Config

BASE_YEAR = 2018
EE_UNAVAILABLE_NOTE = ("Earth Engine not available — area growth set to neutral (50). "
                       "Run `earthengine authenticate` and set EE_PROJECT in .env.")


class EEAdapter(Protocol):
    def built_up_share(self, lat: float, lng: float, radius_km: float, year: int) -> float: ...
    def flood_share(self, lat: float, lng: float, radius_km: float) -> float: ...


class RealEE:
    def __init__(self, project: str):
        self.project = project
        self._ee = None

    def _init(self):
        if self._ee is None:
            import ee
            ee.Initialize(project=self.project)
            self._ee = ee
        return self._ee

    def _geom(self, lat, lng, radius_km):
        ee = self._init()
        return ee.Geometry.Point([lng, lat]).buffer(radius_km * 1000)

    def built_up_share(self, lat, lng, radius_km, year):
        ee = self._init()
        g = self._geom(lat, lng, radius_km)
        img = (ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterBounds(g)
               .filterDate(f"{year}-01-01", f"{year + 1}-01-01").select("built").median())
        v = img.gt(0.5).reduceRegion(ee.Reducer.mean(), g, 10, maxPixels=1e9).get("built").getInfo()
        return round(float(v or 0), 4)

    def flood_share(self, lat, lng, radius_km):
        ee = self._init()
        g = self._geom(lat, lng, radius_km)
        occ = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
        v = occ.gte(25).reduceRegion(ee.Reducer.mean(), g, 30, maxPixels=1e9).get("occurrence").getInfo()
        return round(float(v or 0), 4)


def adapter_from_env() -> EEAdapter | None:
    project = os.environ.get("EE_PROJECT", "").strip()
    return RealEE(project) if project else None


def _fresh(conn, locality: str, today: date, max_age_days: int) -> bool:
    row = conn.execute("select as_of from locality_features where locality=? and feature='built_latest'",
                       (locality,)).fetchone()
    return bool(row) and (today - date.fromisoformat(row[0])).days < max_age_days


def refresh_localities(conn: sqlite3.Connection, cfg: Config, today: date, adapter: EEAdapter | None,
                       force: bool = False, notes: list[str] | None = None) -> list[str]:
    max_age = int(cfg.settings.get("satellite_refresh_days", 90))
    if adapter is None:
        if notes is not None:
            notes.append(EE_UNAVAILABLE_NOTE)
        return []
    done = []
    latest = today.year - 1  # last full calendar year
    for a in cfg.areas:
        if not force and _fresh(conn, a.name, today, max_age):
            continue
        try:
            vals = {"built_2018": adapter.built_up_share(a.lat, a.lng, a.radius_km, BASE_YEAR),
                    "built_latest": adapter.built_up_share(a.lat, a.lng, a.radius_km, latest),
                    "flood_share": adapter.flood_share(a.lat, a.lng, a.radius_km)}
        except Exception:  # auth/quota/network: fall back to neutral for this run
            if notes is not None:
                notes.append(EE_UNAVAILABLE_NOTE)
            return done
        for k, v in vals.items():
            conn.execute("insert or replace into locality_features values (?,?,?,?)",
                         (a.name, k, v, today.isoformat()))
        done.append(a.name)
    conn.commit()
    return done


def _features(conn, name: str) -> dict[str, float]:
    return {r[0]: r[1] for r in conn.execute(
        "select locality, value from locality_features where feature=?", (name,))}


def growth_percentiles(conn: sqlite3.Connection, localities: list[str]) -> dict[str, float]:
    """Percentile (0–100) of built-up growth since 2018 across localities with data; 50 if none."""
    b18, bl = _features(conn, "built_2018"), _features(conn, "built_latest")
    growth = {k: bl[k] - b18[k] for k in bl if k in b18}
    ranked = sorted(growth, key=growth.get)
    n = len(ranked)
    pct = {k: (100.0 * i / (n - 1) if n > 1 else 50.0) for i, k in enumerate(ranked)}
    return {loc: round(pct.get(loc, 50.0), 1) for loc in localities}


def flood_shares(conn: sqlite3.Connection) -> dict[str, float]:
    return _features(conn, "flood_share")

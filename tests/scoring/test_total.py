import json
from datetime import date
from pathlib import Path

import pytest

from pb.config import load_config
from pb.db import connect
from pb.ingest import ingest_records
from pb.models import Listing
from pb.scoring.total import score_all, score_listing
from pb.scoring.yield_ import estimate_rent

ROOT = Path(__file__).resolve().parents[2]
TODAY = date(2026, 12, 14)
NT = "New Town / Rajarhat"


@pytest.fixture
def cfg():
    c = load_config(ROOT)
    c.costs = {"stamp_duty_slabs": [{"upto": None, "rate": 0.06}], "registration_pct": 0.01,
               "gst": {"affordable": 0.01, "residential": 0.05, "commercial": 0.12},
               "affordable": {"max_price": 4_500_000, "max_carpet_sqft": 645}, "broker_pct": 0.01}
    c.market_value = {NT: {"flat": 4500, "plot": 2500}}
    c.transit = {"stations": []}
    c.infra = {"projects": []}
    c.waterlogging = {"localities": []}
    c.builders = {"flagged": []}
    return c


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "pb.sqlite")


def rec(**kw):
    base = {"source": "t", "type": "flat", "kind": "sale", "locality": "New Town"}
    base.update(kw)
    return base


def add(conn, cfg, *records, day=TODAY):
    ingest_records(conn, list(records), day, cfg)


def enrich(conn, lid, **e):
    base = {"lat": 22.58, "lng": 88.46, "approx_location": False, "metro_km": 0.4, "rail_km": 0.6,
            "bus_stops_500m": 4, "metro_uc_km": 1.0}
    base.update(e)
    conn.execute("insert or replace into enrichment values (?,?,?)", (lid, json.dumps(base), TODAY.isoformat()))


def growth(conn, loc, b18, bl):
    for f, v in (("built_2018", b18), ("built_latest", bl), ("flood_share", 0.0)):
        conn.execute("insert or replace into locality_features values (?,?,?,?)", (loc, f, v, TODAY.isoformat()))


def lid_of(conn, url):
    return conn.execute("select listing_id from listing_urls where url=?", (url,)).fetchone()[0]


def listing(conn, url):
    return Listing.from_row(conn.execute("select * from listings where id=?", (lid_of(conn, url),)).fetchone())


def rents(conn, cfg, n=3, area=850):
    # prices 3%+ apart so the comps are not merged as duplicates
    add(conn, cfg, *[rec(url=f"r{i}", kind="rent", bhk=2, price=30_000 + 1000 * i, area=area) for i in range(n)])


def test_flat_grade_A(conn, cfg):
    rents(conn, cfg)
    add(conn, cfg, rec(url="f1", bhk=2, price="40 L", area=850, possession="ready", maintenance=0),
        rec(url="f2", bhk=3, price="50 L", area=1000, possession="ready"),
        rec(url="f3", bhk=2, price="44 L", area=860, possession="ready"))
    enrich(conn, lid_of(conn, "f1"))
    growth(conn, NT, 0.3, 0.5)
    growth(conn, "Dum Dum", 0.3, 0.32)
    r = score_listing(conn, cfg, listing(conn, "f1"), TODAY)
    assert r.rejected_reason is None
    assert r.components["yield"] == 100 and r.components["transport"] == 100
    assert r.total >= 80 and r.grade == "A"
    assert r.why


def test_plot_no_yield(conn, cfg):
    add(conn, cfg, rec(url="p1", type="plot", locality="Rajpur", price="24 L", area=3, area_unit="katha",
                       road_width_ft=20, land_type="bastu"))
    r = score_listing(conn, cfg, listing(conn, "p1"), TODAY)
    assert "yield" not in r.components
    assert "Capital gain only, no rental income" in r.risks


def test_missing_area_rejected(conn, cfg):
    add(conn, cfg, rec(url="m1", bhk=2, price="40 L"))
    r = score_listing(conn, cfg, listing(conn, "m1"), TODAY)
    assert r.grade == "D" and r.rejected_reason == "missing price/area"


def test_zero_comps(conn, cfg):
    add(conn, cfg, rec(url="z1", bhk=2, price="40 L", area=850, possession="ready"))
    r = score_listing(conn, cfg, listing(conn, "z1"), TODAY)
    assert r.extras["rent_confidence"] == "none"
    assert r.components["yield"] == 0
    assert "No rent comparables found" in r.risks


def test_low_confidence_comps(conn, cfg):
    rents(conn, cfg, n=2)
    add(conn, cfg, rec(url="l1", bhk=2, price="40 L", area=850, possession="ready"))
    rent = estimate_rent(conn, cfg, listing(conn, "l1"), TODAY)
    assert rent.confidence == "low" and rent.comps == 2


def test_stale_comps_ignored(conn, cfg):
    add(conn, cfg, *[rec(url=f"old{i}", kind="rent", bhk=2, price="30,000", area=850) for i in range(3)],
        day=date(2026, 6, 1))
    add(conn, cfg, rec(url="s1", bhk=2, price="40 L", area=850, possession="ready"))
    assert estimate_rent(conn, cfg, listing(conn, "s1"), TODAY).confidence == "none"


def test_unregistered_uc_rejected(conn, cfg):
    add(conn, cfg, rec(url="u1", bhk=2, price="40 L", area=850, possession="under construction"))
    r = score_listing(conn, cfg, listing(conn, "u1"), TODAY)
    assert r.grade == "D" and "WBRERA" in r.rejected_reason


def test_agricultural_plot_rejected(conn, cfg):
    add(conn, cfg, rec(url="a1", type="plot", locality="Rajpur", price="20 L", area=3, area_unit="katha",
                       road_width_ft=20, land_type="agricultural"))
    assert "homestead" in score_listing(conn, cfg, listing(conn, "a1"), TODAY).rejected_reason


def test_house_land_type_missing_rejected(conn, cfg):
    add(conn, cfg, rec(url="h1", type="house", bhk=2, price="45 L", area=900, land_area=2, land_area_unit="katha"))
    assert "homestead" in score_listing(conn, cfg, listing(conn, "h1"), TODAY).rejected_reason


def test_narrow_road_rejected(conn, cfg):
    add(conn, cfg, rec(url="n1", type="plot", locality="Rajpur", price="20 L", area=3, area_unit="katha",
                       road_width_ft=6, land_type="bastu"))
    assert "8 ft" in score_listing(conn, cfg, listing(conn, "n1"), TODAY).rejected_reason


def test_too_cheap_rejected_unless_reason(conn, cfg):
    add(conn, cfg, *[rec(url=f"c{i}", bhk=2, price=f"{45 + 3 * i} L", area=900) for i in range(3)])
    add(conn, cfg, rec(url="cheap", bhk=2, price="28 L", area=900, possession="ready"),
        rec(url="cheap2", bhk=2, price="31.5 L", area=1000, possession="ready", price_note="urgent sale, owner relocating"))
    assert "below area average" in score_listing(conn, cfg, listing(conn, "cheap"), TODAY).rejected_reason
    assert score_listing(conn, cfg, listing(conn, "cheap2"), TODAY).rejected_reason is None


def test_flood_penalty_applied(conn, cfg):
    add(conn, cfg, rec(url="w1", bhk=2, price="40 L", area=850, possession="ready", floor=0))
    base = score_listing(conn, cfg, listing(conn, "w1"), TODAY)
    cfg.waterlogging = {"localities": [NT]}
    wet = score_listing(conn, cfg, listing(conn, "w1"), TODAY)
    assert base.total - wet.total == pytest.approx(11)  # -8 flood, -3 ground floor
    assert any("waterlogging" in r.lower() for r in wet.risks)


def test_builder_penalty(conn, cfg):
    add(conn, cfg, rec(url="b1", bhk=2, price="40 L", area=850, possession="ready", builder="Slow Builders Pvt Ltd"))
    base = score_listing(conn, cfg, listing(conn, "b1"), TODAY)
    cfg.builders = {"flagged": [{"name": "Slow Builders", "reason": "Project X lapsed"}]}
    assert base.total - score_listing(conn, cfg, listing(conn, "b1"), TODAY).total == pytest.approx(5)


def test_score_all_caps_at_top_band(conn, cfg):
    cfg.settings = {**cfg.settings, "budget_bands": [{"key": "a", "label": "A", "max": 4_000_000},
                                                     {"key": "b", "label": "B", "max": 12_000_000}]}
    cfg.settings.pop("budget", None)
    add(conn, cfg, rec(url="mid", bhk=2, price="95 L", area=1300, possession="ready"),
        rec(url="huge", bhk=3, price="1.5 Cr", area=1600, possession="ready"))
    run_id = score_all(conn, cfg, TODAY, None)
    ids = {r[0] for r in conn.execute("select listing_id from results where run_id=?", (run_id,))}
    assert ids == {lid_of(conn, "mid")}


def test_score_all_filters_budget_and_saves_run(conn, cfg):
    cfg.settings = {k: v for k, v in cfg.settings.items() if k != "budget_bands"} | {"budget": 5_000_000}
    add(conn, cfg, rec(url="ok", bhk=2, price="40 L", area=850, possession="ready"),
        rec(url="pricey", bhk=2, price="80 L", area=1200, possession="ready"),
        rec(url="big", bhk=5, price="49 L", area=2000, possession="ready"),
        rec(url="bad", bhk=2, price="on request", area=800))
    run_id = score_all(conn, cfg, TODAY, None, notes=["n1"], skipped_sites=["nobroker"])
    ids = {r[0] for r in conn.execute("select listing_id from results where run_id=?", (run_id,))}
    assert ids == {lid_of(conn, "ok"), lid_of(conn, "bad")}
    notes = json.loads(conn.execute("select notes_json from runs where id=?", (run_id,)).fetchone()[0])
    assert notes == {"notes": ["n1"], "skipped_sites": ["nobroker"]}
    assert conn.execute("select count(*) from run_localities where run_id=?", (run_id,)).fetchone()[0] == 1

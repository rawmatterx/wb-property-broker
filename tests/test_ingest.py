import json
from datetime import date
from pathlib import Path

import pytest

from pb.config import load_config
from pb.db import connect
from pb.ingest import ingest_file

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "listings_sample.json"


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "pb.sqlite")


@pytest.fixture
def cfg():
    return load_config(ROOT)


def test_dedupe_across_sites(conn, cfg):
    s = ingest_file(conn, FIX, date(2026, 12, 1), cfg)
    assert s.merged == 1
    rows = conn.execute("select id from listings where project_key='sunriseheights'").fetchall()
    assert len(rows) == 1
    urls = conn.execute("select count(*) from listing_urls where listing_id=?", (rows[0]["id"],)).fetchone()[0]
    assert urls == 2


def test_locality_alias_mapped_to_area(conn, cfg):
    ingest_file(conn, FIX, date(2026, 12, 1), cfg)
    locs = {r[0] for r in conn.execute("select distinct locality from listings")}
    assert "New Town / Rajarhat" in locs and "Rajpur" in locs


def test_plot_katha_converted(conn, cfg):
    ingest_file(conn, FIX, date(2026, 12, 1), cfg)
    r = conn.execute("select area_sqft, land_area_sqft from listings where type='plot'").fetchone()
    assert r["land_area_sqft"] == 2160 and r["area_sqft"] == 2160


def test_price_change_recorded(conn, cfg, tmp_path):
    ingest_file(conn, FIX, date(2026, 12, 1), cfg)
    data = json.loads(FIX.read_text())
    data[0]["price"] = "41.5 L"
    f2 = tmp_path / "later.json"
    f2.write_text(json.dumps(data[:1]))
    s = ingest_file(conn, f2, date(2026, 12, 8), cfg)
    assert s.updated == 1
    lid = conn.execute("select listing_id from listing_urls where url='https://www.99acres.com/a1'").fetchone()[0]
    hist = conn.execute("select price from price_history where listing_id=? order by seen_on", (lid,)).fetchall()
    assert [h[0] for h in hist] == [4_200_000, 4_150_000]
    row = conn.execute("select last_seen, price from listings where id=?", (lid,)).fetchone()
    assert row["last_seen"] == "2026-12-08" and row["price"] == 4_150_000


def test_invalid_kept_flagged(conn, cfg):
    s = ingest_file(conn, FIX, date(2026, 12, 1), cfg)
    assert s.invalid == 1
    r = conn.execute("select invalid_reason from listings where locality='Behala / Joka'").fetchone()
    assert r["invalid_reason"] == "missing price/area"


def test_unknown_type_counted_invalid(conn, cfg, tmp_path):
    f = tmp_path / "bad.json"
    f.write_text(json.dumps([{"source": "x", "url": "u", "type": "castle", "kind": "sale",
                              "locality": "Dum Dum", "price": "40 L", "area": 900}]))
    s = ingest_file(conn, f, date(2026, 12, 1), cfg)
    assert s.invalid == 1 and s.added == 0


def _rec(**kw):
    r = {"source": "a", "url": "https://a/1", "type": "flat", "kind": "sale", "locality": "Dum Dum",
         "price": "30 L", "area": "800", "bhk": 2, "project": "Sunrise Heights"}
    r.update(kw)
    return r


def _ingest(conn, cfg, recs):
    from pb.ingest import ingest_records
    return ingest_records(conn, recs, date(2026, 12, 14), cfg)


def test_cross_site_merge_when_one_lacks_project(conn, cfg):
    _ingest(conn, cfg, [_rec(), _rec(source="b", url="https://b/9", project=None, bhk=None)])
    assert conn.execute("select count(*) from listings").fetchone()[0] == 1
    assert conn.execute("select count(*) from listing_urls").fetchone()[0] == 2


def test_same_source_units_never_merge(conn, cfg):
    _ingest(conn, cfg, [_rec(), _rec(url="https://a/2", area="810")])
    assert conn.execute("select count(*) from listings").fetchone()[0] == 2


def test_rents_never_merge(conn, cfg):
    _ingest(conn, cfg, [_rec(kind="rent", price="12000"),
                        _rec(source="b", url="https://b/3", kind="rent", price="12000")])
    assert conn.execute("select count(*) from listings").fetchone()[0] == 2


def test_known_url_becomes_valid_when_price_appears(conn, cfg):
    _ingest(conn, cfg, [_rec(price="Price on request")])
    _ingest(conn, cfg, [_rec()])
    row = conn.execute("select price, invalid_reason from listings").fetchone()
    assert row["price"] == 3_000_000 and row["invalid_reason"] is None


def test_malformed_fields_do_not_crash_the_file(conn, cfg):
    s = _ingest(conn, cfg, [_rec(road_width_ft="Not mentioned", lat="NA"), _rec(url="https://a/2", area="1200")])
    assert s.added == 2
    assert tuple(conn.execute("select road_width_ft, lat from listings where id=1").fetchone()) == (None, None)


def test_unknown_road_name_placed_by_coordinates(conn, cfg):
    _ingest(conn, cfg, [_rec(locality="Bt Road", project=None, lat=22.6500837, lng=88.3789669)])
    assert conn.execute("select locality from listings").fetchone()[0] == "Belgharia / Dunlop"


def test_far_from_every_area_keeps_its_name(conn, cfg):
    _ingest(conn, cfg, [_rec(locality="Patharghata", project=None, lat=22.5684389, lng=88.5251068)])
    assert conn.execute("select locality from listings").fetchone()[0] == "Patharghata"


def test_point_outside_every_area_radius_is_not_moved_across_the_river(conn, cfg):
    _ingest(conn, cfg, [_rec(locality="Kolkatta Gpo", project=None, lat=22.5729311, lng=88.3473868)])
    assert conn.execute("select locality from listings").fetchone()[0] == "Kolkatta Gpo"

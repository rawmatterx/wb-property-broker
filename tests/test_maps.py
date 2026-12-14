import json
from datetime import date
from pathlib import Path

import pytest
import responses

from pb.config import load_config
from pb.db import connect
from pb.ingest import ingest_records
from pb.maps import GEOCODE_URL, PLACES_URL, ROUTES_URL, MapsClient, enrich_all, enrich_listing
from pb.models import Listing

ROOT = Path(__file__).resolve().parents[1]

TRANSIT = {"stations": [
    {"name": "Op Near", "line": "Purple", "kind": "metro", "lat": 22.5800, "lng": 88.4600, "status": "operational"},
    {"name": "Op Far", "line": "Blue", "kind": "metro", "lat": 22.6500, "lng": 88.4000, "status": "operational"},
    {"name": "UC Close", "line": "Orange", "kind": "metro", "lat": 22.5812, "lng": 88.4612, "status": "under_construction"},
    {"name": "Rail A", "line": "Sealdah North", "kind": "rail", "lat": 22.5900, "lng": 88.4500, "status": "operational"},
]}


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "pb.sqlite")


@pytest.fixture
def cfg():
    c = load_config(ROOT)
    c.transit = TRANSIT
    return c


def _route_cb(request):
    body = json.loads(request.body)
    dest = body["destination"]["location"]["latLng"]
    meters = 900 if dest["latitude"] == 22.58 else 3000
    return (200, {}, json.dumps({"routes": [{"distanceMeters": meters}]}))


@responses.activate
def test_geocode_cached(conn):
    responses.get(GEOCODE_URL, json={"status": "OK", "results": [
        {"geometry": {"location": {"lat": 22.58, "lng": 88.46}}}]})
    c = MapsClient("k", conn)
    assert c.geocode("Sunrise Heights, New Town") == (22.58, 88.46)
    assert c.geocode("Sunrise Heights, New Town") == (22.58, 88.46)
    assert len(responses.calls) == 1


@responses.activate
def test_enrich_picks_nearest_operational_metro(conn, cfg):
    responses.add_callback(responses.POST, ROUTES_URL, callback=_route_cb)
    responses.post(PLACES_URL, json={"places": [{"id": "a"}, {"id": "b"}, {"id": "c"}]})
    c = MapsClient("k", conn)
    lst = Listing(type="flat", kind="sale", locality="New Town / Rajarhat", lat=22.585, lng=88.462)
    e = enrich_listing(c, cfg, lst)
    assert e["metro_km"] == 0.9            # walking distance to "Op Near", not the UC station
    assert e["metro_station"] == "Op Near"
    assert e["metro_uc_km"] < 0.5          # straight-line to the under-construction station
    assert e["rail_km"] == 3.0
    assert e["bus_stops_500m"] == 3
    assert "commercial_poi_500m" not in e  # only for commercial listings
    assert e["approx_location"] is False


@responses.activate
def test_geocode_failure_falls_back_to_area_centre(conn, cfg):
    responses.get(GEOCODE_URL, json={"status": "ZERO_RESULTS", "results": []})
    responses.add_callback(responses.POST, ROUTES_URL, callback=_route_cb)
    responses.post(PLACES_URL, json={})
    c = MapsClient("k", conn)
    lst = Listing(type="commercial", kind="sale", locality="New Town / Rajarhat", title="Shop")
    e = enrich_listing(c, cfg, lst)
    assert e["approx_location"] is True
    assert (e["lat"], e["lng"]) == (22.581, 88.46)
    assert e["bus_stops_500m"] == 0 and e["commercial_poi_500m"] == 0


def test_missing_key_skips_cleanly(conn, cfg):
    ingest_records(conn, [{"source": "s", "url": "u1", "type": "flat", "kind": "sale",
                           "locality": "New Town", "price": "40 L", "area": 800}], date(2026, 12, 1), cfg)
    s = enrich_all(conn, cfg, None)
    assert s.skipped == 1 and s.done == 0
    assert s.message == "GOOGLE_MAPS_API_KEY not set — transit scores skipped"


@responses.activate
def test_geocode_far_from_area_falls_back_to_area_centre(conn, cfg):
    # "Barrackpore, Kolkata" resolves to the Kolkata city centre, ~20 km from Barrackpore
    responses.get(GEOCODE_URL, json={"status": "OK", "results": [
        {"geometry": {"location": {"lat": 22.5743545, "lng": 88.3628734}}}]})
    responses.add_callback(responses.POST, ROUTES_URL, callback=_route_cb)
    responses.post(PLACES_URL, json={})
    c = MapsClient("k", conn)
    lst = Listing(type="flat", kind="sale", locality="Barrackpore", title="Flat")
    e = enrich_listing(c, cfg, lst)
    area = cfg.area("Barrackpore")
    assert e["approx_location"] is True
    assert (e["lat"], e["lng"]) == (area.lat, area.lng)


@responses.activate
def test_stored_point_far_from_area_is_replaced(conn, cfg):
    # a bad geocode written back to the listing must not be trusted on the next run
    responses.add_callback(responses.POST, ROUTES_URL, callback=_route_cb)
    responses.post(PLACES_URL, json={})
    c = MapsClient("k", conn)
    lst = Listing(type="flat", kind="sale", locality="Barrackpore", lat=22.5743545, lng=88.3628734)
    e = enrich_listing(c, cfg, lst)
    assert e["approx_location"] is True
    assert (e["lat"], e["lng"]) == (cfg.area("Barrackpore").lat, cfg.area("Barrackpore").lng)


@responses.activate
def test_denied_key_is_a_failure_not_cached(conn, cfg):
    responses.get(GEOCODE_URL, json={"status": "REQUEST_DENIED", "error_message": "billing"})
    responses.post(ROUTES_URL, status=403, json={"error": {"status": "PERMISSION_DENIED"}})
    responses.post(PLACES_URL, status=403, json={"error": {"status": "PERMISSION_DENIED"}})
    ingest_records(conn, [{"source": "x", "url": "https://x/1", "type": "flat", "kind": "sale",
                           "locality": "Dum Dum", "price": "30 L", "area": "800"}], date.today(), cfg)
    s = enrich_all(conn, cfg, MapsClient("k", conn))
    assert s.done == 0 and s.failed == 1
    assert "denied" in s.message.lower()
    assert conn.execute("select count(*) from enrichment").fetchone()[0] == 0
    assert conn.execute("select count(*) from geo_cache").fetchone()[0] == 0

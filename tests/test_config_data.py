from pathlib import Path

import pytest

from pb.config import load_config

ROOT = Path(__file__).resolve().parents[1]
CFG = load_config(ROOT)


def test_stations_well_formed():
    st = CFG.transit["stations"]
    assert len(st) > 80
    for s in st:
        assert {"name", "line", "kind", "lat", "lng", "status"} <= s.keys(), s
        assert s["status"] in ("operational", "under_construction")
        assert s["kind"] in ("metro", "rail")
        assert 22.3 < s["lat"] < 22.9 and 88.1 < s["lng"] < 88.7, s


@pytest.mark.parametrize("line", ["blue", "green", "purple", "orange"])
def test_operational_station_on_each_line(line):
    assert any(s["kind"] == "metro" and s["status"] == "operational" and line in s["line"]
               for s in CFG.transit["stations"])


def test_every_area_has_market_value_entries():
    for a in CFG.areas:
        mv = CFG.market_value.get(a.name)
        assert mv, a.name
        for t in CFG.settings["types"]:
            assert t in mv, (a.name, t)
            assert mv[t]["psf"] is None or mv[t]["psf"] > 500
            assert mv[t]["confidence"] in ("low", "medium", "high", "none")


def test_costs_complete():
    c = CFG.costs
    assert c["stamp_duty_slabs"] and c["registration_pct"] == 0.01
    assert {"affordable", "residential", "commercial"} <= c["gst"].keys()
    assert "broker_pct" in c


@pytest.mark.parametrize("name", ["transit", "market_value", "costs", "waterlogging", "infra", "builders"])
def test_every_file_cites_sources(name):
    data = getattr(CFG, name)
    assert data.get("as_of"), name
    assert data.get("sources") and all(str(s).startswith("http") for s in data["sources"]), name

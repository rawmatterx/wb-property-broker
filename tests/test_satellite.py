from datetime import date
from pathlib import Path

import pytest

from pb.config import load_config
from pb.db import connect
from pb.satellite import EE_UNAVAILABLE_NOTE, flood_shares, growth_percentiles, refresh_localities

ROOT = Path(__file__).resolve().parents[1]


class FakeEE:
    def __init__(self, built=None, flood=0.05, fail=False):
        self.calls = 0
        self.built = built or {}
        self.flood = flood
        self.fail = fail

    def built_up_share(self, lat, lng, radius_km, year):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Please authorize access to your Earth Engine account")
        return self.built.get(year, 0.4)

    def flood_share(self, lat, lng, radius_km):
        self.calls += 1
        return self.flood


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "pb.sqlite")


@pytest.fixture
def cfg():
    return load_config(ROOT)


def _put(conn, loc, b18, blatest, as_of="2026-12-01"):
    conn.execute("insert or replace into locality_features values (?,?,?,?)", (loc, "built_2018", b18, as_of))
    conn.execute("insert or replace into locality_features values (?,?,?,?)", (loc, "built_latest", blatest, as_of))


def test_percentiles(conn):
    _put(conn, "a", 0.30, 0.35)
    _put(conn, "b", 0.30, 0.40)
    _put(conn, "c", 0.30, 0.50)
    p = growth_percentiles(conn, ["a", "b", "c", "d"])
    assert p["c"] == 100 and p["a"] == 0 and p["b"] == 50
    assert p["d"] == 50  # no data -> neutral


def test_refresh_writes_features(conn, cfg):
    ee = FakeEE(built={2018: 0.3, 2025: 0.45})
    done = refresh_localities(conn, cfg, date(2026, 12, 14), ee)
    assert len(done) == len(cfg.areas)
    v = dict(conn.execute("select feature, value from locality_features where locality='Dum Dum'").fetchall())
    assert v == {"built_2018": 0.3, "built_latest": 0.45, "flood_share": 0.05}


def test_refresh_skips_fresh(conn, cfg):
    for a in cfg.areas:
        _put(conn, a.name, 0.3, 0.4, as_of="2026-11-14")
    ee = FakeEE()
    assert refresh_localities(conn, cfg, date(2026, 12, 14), ee) == []
    assert ee.calls == 0
    assert len(refresh_localities(conn, cfg, date(2026, 12, 14), ee, force=True)) == len(cfg.areas)


def test_ee_unavailable_neutral(conn, cfg):
    notes = []
    assert refresh_localities(conn, cfg, date(2026, 12, 14), FakeEE(fail=True), notes=notes) == []
    assert refresh_localities(conn, cfg, date(2026, 12, 14), None, notes=notes) == []
    assert notes.count(EE_UNAVAILABLE_NOTE) == 2
    assert set(growth_percentiles(conn, [a.name for a in cfg.areas]).values()) == {50}


def test_flood_shares(conn, cfg):
    refresh_localities(conn, cfg, date(2026, 12, 14), FakeEE(flood=0.2))
    assert flood_shares(conn)["Rajpur"] == 0.2

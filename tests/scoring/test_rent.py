from datetime import date
from pathlib import Path

from pb.config import load_config
from pb.db import connect
from pb.ingest import ingest_records
from pb.models import Listing
from pb.scoring.yield_ import _neighbours, estimate_rent, shrink_by_confidence

ROOT = Path(__file__).resolve().parents[2]
DAY = date(2026, 12, 14)


def _rent(n, loc, area, rent, bhk=2):
    return {"source": "s", "url": f"https://s/{loc}/{n}", "type": "flat", "kind": "rent",
            "locality": loc, "price": str(rent), "area": str(area), "bhk": bhk}


def test_neighbours_stay_on_the_same_river_bank():
    cfg = load_config(ROOT)
    assert "Uttarpara / Konnagar" not in _neighbours(cfg, "Sodepur / Khardah")
    assert "Uttarpara / Konnagar" not in _neighbours(cfg, "Barrackpore")
    assert "Belgharia / Dunlop" in _neighbours(cfg, "Sodepur / Khardah")


def test_unknown_bhk_uses_a_tighter_size_band(tmp_path):
    cfg = load_config(ROOT)
    conn = connect(tmp_path / "pb.sqlite")
    ingest_records(conn, [_rent(1, "Dum Dum", 1000, 20000, bhk=3), _rent(2, "Dum Dum", 800, 9000)], DAY, cfg)
    est = estimate_rent(conn, cfg, Listing(type="flat", kind="sale", locality="Dum Dum", area_sqft=900), DAY)
    assert est.comps == 0  # 1000 and 800 sq ft are more than 10% away from 900


def test_few_comps_pull_the_yield_score_towards_neutral():
    assert shrink_by_confidence(100.0, 1) == 50 + 50 / 3
    assert shrink_by_confidence(0.0, 2) == 50 - 50 * 2 / 3
    assert shrink_by_confidence(80.0, 3) == 80.0
    assert shrink_by_confidence(0.0, 0) == 0.0  # no comps: the spec's 0 stands

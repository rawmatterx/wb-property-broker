from pathlib import Path

from pb.config import load_config

ROOT = Path(__file__).resolve().parents[1]

LAUNCH_AREAS = {
    "New Town / Rajarhat", "Kaikhali / VIP Road", "Dum Dum", "Madhyamgram / Barasat",
    "Behala / Joka", "Garia / Narendrapur / Sonarpur", "Baranagar / Dakshineswar",
    "Howrah / Shibpur", "Uttarpara / Konnagar", "Rajpur",
    "Belgharia / Dunlop", "Sodepur / Khardah", "Barrackpore",
}


def test_areas_loaded():
    cfg = load_config(ROOT)
    names = {a.name for a in cfg.areas}
    assert names == LAUNCH_AREAS
    for a in cfg.areas:
        assert 22.3 <= a.lat <= 22.9, a
        assert 88.1 <= a.lng <= 88.6, a
        assert a.radius_km == 1.5


def test_settings_defaults():
    cfg = load_config(ROOT)
    assert [b["max"] for b in cfg.settings["budget_bands"]] == [5_000_000, 7_500_000, 10_000_000]
    assert cfg.settings["page_caps"] == {"sale": 5, "rent": 3}


def test_missing_optional_yaml_is_empty(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "areas.yaml").write_text("areas: []\n")
    cfg = load_config(tmp_path)
    assert cfg.transit == {} and cfg.costs == {}


def test_ring_sublocalities_map_to_areas():
    from pb.ingest import map_locality
    cfg = load_config(ROOT)
    cases = {
        "Kolkata Airport Quarters": "Dum Dum", "Purba Sinthi": "Dum Dum", "Sinthee": "Dum Dum",
        "Italgacha": "Dum Dum", "Dum Dum Park": "Dum Dum",
        "Rahara": "Sodepur / Khardah", "Ariadaha": "Baranagar / Dakshineswar",
        "Titagarh": "Barrackpore",
    }
    for raw, area in cases.items():
        assert map_locality(cfg, raw, None) == area, raw

import pytest

from pb.bands import band_for, bands, max_budget

S = {"budget_bands": [{"key": "upto40", "label": "Up to ₹40 L", "max": 4_000_000},
                      {"key": "41to80", "label": "₹41–80 L", "max": 8_000_000},
                      {"key": "81to120", "label": "₹81 L–1.2 Cr", "max": 12_000_000}]}


@pytest.mark.parametrize("price,key", [(1_500_000, "upto40"), (4_000_000, "upto40"), (4_050_000, "41to80"),
                                       (8_000_000, "41to80"), (8_000_001, "81to120"), (12_000_000, "81to120"),
                                       (12_000_001, None), (None, None)])
def test_band_for_contiguous(price, key):
    assert band_for(price, S) == key


def test_bands_sorted_with_lower_bounds():
    b = bands(S)
    assert [x.key for x in b] == ["upto40", "41to80", "81to120"]
    assert [x.min for x in b] == [0, 4_000_000, 8_000_000]


def test_max_budget_is_top_band():
    assert max_budget(S) == 12_000_000


def test_legacy_single_budget_is_one_band():
    assert max_budget({"budget": 5_000_000}) == 5_000_000
    assert band_for(3_000_000, {"budget": 5_000_000}) == "all"


def test_settings_file_has_three_bands():
    from pathlib import Path
    from pb.config import load_config
    cfg = load_config(Path(__file__).resolve().parents[1])
    assert [b.max for b in bands(cfg.settings)] == [4_000_000, 8_000_000, 12_000_000]

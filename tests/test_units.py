import pytest

from pb.units import parse_area, parse_price


@pytest.mark.parametrize("s", ["45 L", "₹45,00,000", "45 Lac", "45 lakh", "Rs. 45 Lakhs", 4500000, "45L"])
def test_price_lakh_forms(s):
    assert parse_price(s) == 4_500_000


def test_price_crore():
    assert parse_price("1.2 Cr") == 12_000_000
    assert parse_price("₹1.05 Crore") == 10_500_000


def test_price_monthly_rent_plain():
    assert parse_price("₹18,500") == 18_500
    assert parse_price("18.5K") == 18_500


def test_price_unparseable():
    assert parse_price("price on request") is None
    assert parse_price(None) is None
    assert parse_price("") is None


def test_area_units():
    assert parse_area(3, "katha") == 2160
    assert parse_area("2", "decimal") == pytest.approx(871.2)
    assert parse_area("850 sq.ft", None) == 850
    assert parse_area("1,050 sqft", None) == 1050
    assert parse_area(100, "sqm") == pytest.approx(1076.39, rel=1e-3)
    assert parse_area("3 Katha", None) == 2160
    assert parse_area(None, None) is None
    assert parse_area("n/a", None) is None


def test_rent_with_slash_per_month():
    # Square Yards shows rents as "₹ 96,000 / Per Month"
    assert parse_price("₹ 96,000 / Per Month") == 96_000
    assert parse_price("₹ 22,000 /month") == 22_000

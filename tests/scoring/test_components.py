import pytest

from pb.models import Listing
from pb.scoring.commercial import commercial_location_score
from pb.scoring.land import land_score
from pb.scoring.price_rise import PriceRiseCtx, price_rise_score
from pb.scoring.transport import transport_score
from pb.scoring.util import grade_for, lin
from pb.scoring.weights import WEIGHTS
from pb.scoring.yield_ import yield_score


def test_lin():
    assert lin(1.5, 1.5, 5.5) == 0 and lin(5.5, 1.5, 5.5) == 100 and lin(3.5, 1.5, 5.5) == 50
    assert lin(10, 1.5, 5.5) == 100 and lin(-1, 1.5, 5.5) == 0
    assert lin(0.5, 3, 0.5) == 100 and lin(3, 3, 0.5) == 0      # descending
    assert lin(None, 0, 1) == 0


@pytest.mark.parametrize("total,grade", [(80, "A"), (79.9, "B"), (65, "B"), (64.9, "C"), (50, "C"), (49.9, "D")])
def test_grade_boundaries(total, grade):
    assert grade_for(total) == grade


@pytest.mark.parametrize("t", ["flat", "house", "plot", "commercial"])
def test_weights_sum_100(t):
    assert sum(WEIGHTS[t].values()) == 100


def test_weights_match_spec():
    assert WEIGHTS["flat"] == {"yield": 40, "transport": 25, "price_rise": 35}
    assert WEIGHTS["house"] == {"yield": 35, "transport": 20, "price_rise": 35, "land": 10}
    assert WEIGHTS["plot"] == {"transport": 25, "price_rise": 60, "land": 15}
    assert WEIGHTS["commercial"] == {"yield": 45, "price_rise": 25, "commercial_location": 30}


class Cfg:
    settings = {"property_tax_pct_of_annual_rent": 0.05}


def test_yield_residential_scale():
    flat = Listing(type="flat", kind="sale", locality="x", price=4_000_000, maintenance=0)
    # net = (rent*11 - 0.05*rent*12) / total = 10.4*rent/total
    score, net = yield_score(flat, rent=21_154, total_cost=4_000_000, cfg=Cfg)
    assert net == pytest.approx(0.055, abs=1e-4) and score == pytest.approx(100, abs=0.1)


def test_yield_commercial_scale_and_preleased():
    shop = Listing(type="commercial", kind="sale", locality="x", price=3_000_000, maintenance=0,
                   pre_leased_rent=17_308)
    score, net = yield_score(shop, rent=5_000, total_cost=3_000_000, cfg=Cfg)  # pre-leased rent wins
    assert net == pytest.approx(0.06, abs=1e-4) and score == pytest.approx(50, abs=0.2)


def test_yield_no_rent():
    flat = Listing(type="flat", kind="sale", locality="x", price=4_000_000)
    assert yield_score(flat, rent=None, total_cost=4_300_000, cfg=Cfg) == (0.0, None)


def test_transport():
    assert transport_score({"metro_km": 0.4, "rail_km": 0.6, "bus_stops_500m": 4}) == 100
    assert transport_score({"metro_km": 3.0, "rail_km": 4.0, "bus_stops_500m": 0}) == 0
    assert transport_score({"metro_km": None, "rail_km": 0.7, "bus_stops_500m": 2}) == pytest.approx(40)


def test_price_rise_all_max():
    ctx = PriceRiseCtx(growth_pct=100, uc_metro_km=1.0, road_project_km=None, rent_change_pct=15,
                       price_to_market_value=1.0, psf_vs_median_pct=-20)
    assert price_rise_score(ctx) == 100


def test_price_rise_neutral_when_unknown():
    ctx = PriceRiseCtx(growth_pct=50, uc_metro_km=None, road_project_km=None, rent_change_pct=None,
                       price_to_market_value=None, psf_vs_median_pct=None)
    # 0.30*50 + 0.25*0 + 0.15*50 + 0.15*50 + 0.15*50
    assert price_rise_score(ctx) == pytest.approx(37.5)


def test_price_rise_infra_mid_and_road_bonus():
    ctx = PriceRiseCtx(growth_pct=0, uc_metro_km=2.5, road_project_km=1.0, rent_change_pct=None,
                       price_to_market_value=None, psf_vs_median_pct=None)
    assert price_rise_score(ctx) == pytest.approx(0.25 * 75 + 0.45 * 50)


def test_land():
    good = Listing(type="plot", kind="sale", locality="x", road_width_ft=20, land_type="bastu",
                   approved_layout=True, corner=True)
    assert land_score(good) == 100
    assert land_score(Listing(type="plot", kind="sale", locality="x")) == 0


def test_commercial_location():
    shop = Listing(type="commercial", kind="sale", locality="x", frontage=True)
    assert commercial_location_score(shop, {"commercial_poi_500m": 20, "metro_km": 0.5}) == 100
    assert commercial_location_score(Listing(type="commercial", kind="sale", locality="x"),
                                     {"commercial_poi_500m": 10, "metro_km": 3}) == pytest.approx(15)

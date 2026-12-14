import pytest

from pb.costs import cash_flow, emi, total_cost
from pb.models import Listing

CFG_COSTS = {
    "stamp_duty_slabs": [{"upto": 10_000_000, "rate": 0.06}, {"upto": None, "rate": 0.07}],
    "registration_pct": 0.01,
    "gst": {"affordable": 0.01, "residential": 0.05, "commercial": 0.12},
    "affordable": {"max_price": 4_500_000, "max_carpet_sqft": 645},
    "broker_pct": 0.01,
}


class Cfg:
    costs = CFG_COSTS


def test_emi():
    assert emi(4_000_000, 0.0875, 20) == pytest.approx(35_348, abs=1)
    assert emi(0, 0.0875, 20) == 0


def test_cash_flow():
    assert cash_flow(20_000, 30_000, 2_000) == -12_000


def test_ready_flat_no_gst():
    c = total_cost(Listing(type="flat", kind="sale", locality="x", price=4_000_000,
                           area_sqft=800, possession="ready"), Cfg)
    assert c.gst == 0
    assert c.stamp_duty == 240_000 and c.registration == 40_000 and c.broker == 40_000
    assert c.total == 4_320_000


def test_gst_only_under_construction():
    uc_aff = total_cost(Listing(type="flat", kind="sale", locality="x", price=4_000_000,
                                area_sqft=600, possession="under_construction"), Cfg)
    assert uc_aff.gst == 40_000  # affordable 1%
    uc = total_cost(Listing(type="flat", kind="sale", locality="x", price=4_800_000,
                            area_sqft=900, possession="under_construction"), Cfg)
    assert uc.gst == 240_000     # 5%
    shop = total_cost(Listing(type="commercial", kind="sale", locality="x", price=3_000_000,
                              area_sqft=300, possession="under_construction"), Cfg)
    assert shop.gst == 360_000
    plot = total_cost(Listing(type="plot", kind="sale", locality="x", price=2_400_000,
                              area_sqft=2160, possession="under_construction"), Cfg)
    assert plot.gst == 0


def test_stamp_duty_slab_above_crore():
    c = total_cost(Listing(type="house", kind="sale", locality="x", price=12_000_000, area_sqft=1500), Cfg)
    assert c.stamp_duty == 840_000

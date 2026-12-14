from pb.models import Listing
from pb.scoring.util import lin


def land_score(lst: Listing) -> float:
    return round(0.60 * lin(lst.road_width_ft, 8, 20)
                 + 0.25 * (100 if lst.land_type == "bastu" else 0)
                 + 0.10 * (100 if lst.approved_layout else 0)
                 + 0.05 * (100 if lst.corner else 0), 2)

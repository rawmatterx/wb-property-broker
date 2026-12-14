from pb.models import Listing
from pb.scoring.util import lin


def commercial_location_score(lst: Listing, enr: dict) -> float:
    # Places searchNearby caps at 20 results, so the density scale is 0–20 (ledger ruling).
    return round(0.40 * (100 if lst.frontage else 0)
                 + 0.30 * lin(enr.get("commercial_poi_500m"), 0, 20)
                 + 0.30 * lin(enr.get("metro_km"), 3.0, 0.5), 2)

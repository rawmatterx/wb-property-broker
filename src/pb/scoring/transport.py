from pb.scoring.util import lin


def transport_score(enr: dict) -> float:
    metro = lin(enr.get("metro_km"), 3.0, 0.5)
    rail = lin(enr.get("rail_km"), 4.0, 0.7)
    bus = lin(enr.get("bus_stops_500m"), 0, 4)
    return round(0.5 * metro + 0.3 * rail + 0.2 * bus, 2)

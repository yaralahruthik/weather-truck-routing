from zoneinfo import ZoneInfo

import pytest

from truck_routing.features.places.time_zones import _table, is_in_lower_48, time_zone_at

NEW_YORK, CHICAGO, DENVER, PHOENIX, LOS_ANGELES = (
    "America/New_York",
    "America/Chicago",
    "America/Denver",
    "America/Phoenix",
    "America/Los_Angeles",
)


@pytest.mark.parametrize(
    ("place", "lat", "lon", "zone"),
    [
        ("New York", 40.71, -74.01, NEW_YORK),
        ("Miami", 25.76, -80.19, NEW_YORK),
        ("Key West", 24.56, -81.78, NEW_YORK),
        ("Detroit", 42.33, -83.05, NEW_YORK),
        ("Louisville", 38.25, -85.76, NEW_YORK),
        ("Indianapolis", 39.77, -86.16, NEW_YORK),
        ("Evansville", 37.97, -87.56, CHICAGO),
        ("Gary", 41.59, -87.35, CHICAGO),
        ("Nashville", 36.16, -86.78, CHICAGO),
        ("Chattanooga", 35.05, -85.31, NEW_YORK),
        ("Pensacola", 30.42, -87.22, CHICAGO),
        ("Tallahassee", 30.44, -84.28, NEW_YORK),
        ("Omaha", 41.26, -95.93, CHICAGO),
        ("North Platte", 41.12, -100.77, CHICAGO),
        ("Ogallala", 41.13, -101.72, DENVER),
        ("El Paso", 31.76, -106.49, DENVER),
        ("Van Horn", 31.04, -104.83, CHICAGO),
        ("Phoenix", 33.45, -112.07, PHOENIX),
        ("Flagstaff", 35.2, -111.65, PHOENIX),
        ("Albuquerque", 35.08, -106.65, DENVER),
        ("Salt Lake City", 40.76, -111.89, DENVER),
        ("Elko", 40.83, -115.76, LOS_ANGELES),
        ("Boise", 43.62, -116.2, DENVER),
        ("Coeur d'Alene", 47.68, -116.78, LOS_ANGELES),
        ("Seattle", 47.61, -122.33, LOS_ANGELES),
        ("Los Angeles", 34.05, -118.24, LOS_ANGELES),
        ("Chesapeake Bay Bridge", 38.99, -76.38, NEW_YORK),
    ],
)
def test_known_places(place: str, lat: float, lon: float, zone: str) -> None:
    assert time_zone_at(lat, lon) == zone
    assert is_in_lower_48(lat, lon)


def test_a_place_on_open_water_gets_the_zone_of_the_nearest_shore() -> None:
    lake_pontchartrain_causeway = (30.2, -90.12)
    assert time_zone_at(*lake_pontchartrain_causeway) == CHICAGO


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (61.22, -149.9),  # Anchorage
        (21.31, -157.86),  # Honolulu
        (18.47, -66.11),  # San Juan
        (43.65, -79.38),  # Toronto
        (49.28, -123.12),  # Vancouver
        (25.69, -100.32),  # Monterrey
        (27.0, -90.0),  # Gulf of Mexico
        (0.0, 0.0),
    ],
)
def test_places_outside_the_lower_48(lat: float, lon: float) -> None:
    assert not is_in_lower_48(lat, lon)


def test_every_zone_is_real_and_every_row_has_land() -> None:
    table = _table()
    assert all(ZoneInfo(name) for name in table["zones"])
    assert all(table["rows"])

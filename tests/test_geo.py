import math

from flyover.geo import (
    closest_point_on_segment_miles,
    haversine_miles,
    meters_to_feet,
)


def test_haversine_zero_distance():
    assert haversine_miles(27.85, -82.5, 27.85, -82.5) == 0.0


def test_haversine_known_distance():
    # Tampa (27.9506, -82.4572) to St. Petersburg (27.7676, -82.6403) is
    # roughly 16-17 statute miles as the crow flies.
    d = haversine_miles(27.9506, -82.4572, 27.7676, -82.6403)
    assert 16.0 < d < 17.5


def test_haversine_one_degree_longitude_at_equator():
    # 1 degree of longitude at the equator is ~69.17 statute miles.
    d = haversine_miles(0.0, 0.0, 0.0, 1.0)
    assert math.isclose(d, 69.17, rel_tol=0.01)


def test_meters_to_feet():
    assert math.isclose(meters_to_feet(100.0), 328.084, rel_tol=1e-4)
    assert meters_to_feet(None) is None


def test_closest_point_on_segment_endpoint_is_closest():
    # Segment a->b heads away from home starting at a, so the closest point
    # on the (clamped) segment is a itself -> t should be 0.
    home_lat, home_lon = 27.85, -82.50
    lat_mi = 69.0
    lon_mi = 69.0 * math.cos(math.radians(home_lat))
    a_lat, a_lon = home_lat + 1.0 / lat_mi, home_lon
    b_lat, b_lon = home_lat + 2.0 / lat_mi, home_lon + 2.0 / lon_mi
    d, t = closest_point_on_segment_miles(home_lat, home_lon, a_lat, a_lon, b_lat, b_lon)
    assert t == 0.0
    assert math.isclose(d, 1.0, rel_tol=0.02)


def test_closest_point_on_segment_midpoint():
    # Segment passes directly over home; closest point should be near the
    # midpoint (t ~= 0.5) with distance ~= 0.
    home_lat, home_lon = 27.85, -82.50
    d, t = closest_point_on_segment_miles(
        home_lat, home_lon, 27.80, -82.50, 27.90, -82.50
    )
    assert d < 0.01
    assert math.isclose(t, 0.5, abs_tol=0.01)


def test_closest_point_on_segment_perpendicular_offset():
    # Segment runs north-south, offset 1 mile east of home. Closest distance
    # should be close to 1 mile at the segment's midpoint latitude.
    home_lat, home_lon = 27.85, -82.50
    lon_offset_deg = 1.0 / (69.0 * math.cos(math.radians(home_lat)))
    d, t = closest_point_on_segment_miles(
        home_lat, home_lon, 27.80, -82.50 + lon_offset_deg, 27.90, -82.50 + lon_offset_deg
    )
    assert math.isclose(d, 1.0, rel_tol=0.02)
    assert math.isclose(t, 0.5, abs_tol=0.01)

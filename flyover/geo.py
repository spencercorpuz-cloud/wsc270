"""Distance geometry for closest-approach calculations.

All distances are in statute miles. Track points are assumed to be sparse
(one every few seconds to tens of seconds), so closest approach is computed
against line segments between consecutive points, not just the points
themselves -- otherwise a real close pass can be missed if it happened
between two received positions.
"""
from __future__ import annotations

import math

EARTH_RADIUS_MI = 3958.7613
METERS_PER_FOOT = 0.3048
FEET_PER_METER = 1 / METERS_PER_FOOT


def meters_to_feet(meters: float | None) -> float | None:
    if meters is None:
        return None
    return meters * FEET_PER_METER


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points, in statute miles."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(min(1.0, a)))


def _local_xy_miles(lat: float, lon: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    """Equirectangular projection centered on origin, in miles.

    Accurate to well under 1% for spans of a few miles, which is all that
    matters here since anything beyond ~1 mile from home is out of scope.
    """
    lat_mi_per_deg = 69.0
    lon_mi_per_deg = 69.0 * math.cos(math.radians(origin_lat))
    x = (lon - origin_lon) * lon_mi_per_deg
    y = (lat - origin_lat) * lat_mi_per_deg
    return x, y


def closest_point_on_segment_miles(
    p_lat: float,
    p_lon: float,
    a_lat: float,
    a_lon: float,
    b_lat: float,
    b_lon: float,
) -> tuple[float, float]:
    """Distance in miles from point p to segment a->b, plus interpolation
    fraction t in [0, 1] locating the closest point along the segment
    (0 = at a, 1 = at b). Uses a local flat-earth projection centered at p.
    """
    ax, ay = _local_xy_miles(a_lat, a_lon, p_lat, p_lon)
    bx, by = _local_xy_miles(b_lat, b_lon, p_lat, p_lon)
    abx, aby = bx - ax, by - ay
    seg_len_sq = abx * abx + aby * aby
    if seg_len_sq == 0:
        t = 0.0
    else:
        t = ((0 - ax) * abx + (0 - ay) * aby) / seg_len_sq
        t = max(0.0, min(1.0, t))
    cx, cy = ax + t * abx, ay + t * aby
    return math.hypot(cx, cy), t

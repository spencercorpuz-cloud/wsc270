"""Infer which physical runway (05 vs 23) a flight track used.

MacDill's single runway is named for the magnetic heading you're pointed
along while using it, rounded to the nearest 10 degrees: "05" ~= 050 deg,
"23" ~= 230 deg (the same strip, opposite ends). Both landing and takeoff
tracks align with the runway centerline near the airport, so a ground track
(heading) close to 050 deg means "runway 05 in use" and close to 230 deg
means "runway 23 in use" -- regardless of arrival or departure. Headings
that don't fall near either are pattern work, transitions, or noise and are
left unclassified rather than forced into a guess.
"""
from __future__ import annotations

RUNWAY_HEADINGS = {"05": 50.0, "23": 230.0}
DEFAULT_TOLERANCE_DEG = 30.0


def angle_diff(a: float, b: float) -> float:
    """Smallest absolute difference between two compass headings, in degrees."""
    d = abs(a - b) % 360
    return min(d, 360 - d)


def classify_runway(heading_deg: float | None, tolerance_deg: float = DEFAULT_TOLERANCE_DEG) -> str | None:
    """Return "05", "23", or None if the heading doesn't align with either
    within tolerance (or heading is unknown).
    """
    if heading_deg is None:
        return None
    best_runway = None
    best_diff = tolerance_deg + 1
    for name, runway_hdg in RUNWAY_HEADINGS.items():
        diff = angle_diff(heading_deg, runway_hdg)
        if diff < best_diff:
            best_diff = diff
            best_runway = name
    return best_runway if best_diff <= tolerance_deg else None

from datetime import date

from flyover.pipeline import _closest_approach, week_windows


def test_week_windows_splits_into_7_day_chunks():
    windows = list(week_windows(date(2026, 6, 1), date(2026, 6, 22)))
    assert windows == [
        (date(2026, 6, 1), date(2026, 6, 8)),
        (date(2026, 6, 8), date(2026, 6, 15)),
        (date(2026, 6, 15), date(2026, 6, 22)),
    ]


def test_week_windows_partial_final_chunk():
    windows = list(week_windows(date(2026, 6, 1), date(2026, 6, 10)))
    assert windows == [
        (date(2026, 6, 1), date(2026, 6, 8)),
        (date(2026, 6, 8), date(2026, 6, 10)),
    ]


def test_closest_approach_directly_overhead():
    home_lat, home_lon = 27.85, -82.50
    # Track flies due north straight over home, descending through 300m.
    path = [
        [1000, 27.80, -82.50, 300.0, 50.0, False],
        [1010, 27.85, -82.50, 250.0, 50.0, False],
        [1020, 27.90, -82.50, 200.0, 50.0, False],
    ]
    approach = _closest_approach(path, home_lat, home_lon)
    assert approach is not None
    assert approach.distance_mi < 0.01
    assert approach.heading_deg == 50.0
    # Interpolated altitude near the midpoint should be close to 250m.
    assert abs(approach.alt_ft_msl - 250.0 * 3.28084) < 5.0


def test_closest_approach_no_points_returns_none():
    assert _closest_approach([], 27.85, -82.50) is None
    assert _closest_approach([[1000, None, None, None, None, False]], 27.85, -82.50) is None


def test_closest_approach_far_away_track():
    home_lat, home_lon = 27.85, -82.50
    path = [
        [1000, 30.0, -85.0, 10000.0, 90.0, False],
        [1010, 30.1, -84.9, 10000.0, 90.0, False],
    ]
    approach = _closest_approach(path, home_lat, home_lon)
    assert approach is not None
    assert approach.distance_mi > 100

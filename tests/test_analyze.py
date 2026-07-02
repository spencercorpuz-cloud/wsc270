from datetime import date, datetime, timezone

import pandas as pd
import pytest

from flyover import analyze, storage
from flyover.config import Settings


def _settings(tmp_path) -> Settings:
    return Settings(
        home_lat=27.85,
        home_lon=-82.50,
        home_elevation_ft_msl=20.0,
        airport_icao="KMCF",
        opensky_client_id="id",
        opensky_client_secret="secret",
        analysis_start=date(2026, 6, 1),
        analysis_end=date(2026, 6, 8),
        direct_flyover_mi=0.25,
        very_close_mi=0.50,
        nearby_mi=1.00,
        max_altitude_ft_agl=5000,
        cluster_window_minutes=15,
        local_tz="America/New_York",
        enrich_aircraft_type=False,
        data_dir=tmp_path / "data",
        cache_dir=tmp_path / "data" / "cache",
        report_dir=tmp_path / "reports",
    )


def _seed_event(conn, icao24, first_seen, flight_type, closest_time, distance_mi, alt_agl, heading, aircraft_type="B738"):
    storage.insert_flyover_event(
        conn,
        {
            "icao24": icao24,
            "first_seen": first_seen,
            "flight_type": flight_type,
            "callsign": "TEST123",
            "last_seen": first_seen + 600,
            "est_departure_airport": None,
            "est_arrival_airport": None,
            "closest_time": closest_time,
            "closest_distance_mi": distance_mi,
            "closest_alt_ft_msl": alt_agl + 20,
            "closest_alt_ft_agl": alt_agl,
            "heading_at_closest": heading,
            "runway_inferred": "05" if heading and abs(heading - 50) < 30 else None,
            "aircraft_type": aircraft_type,
            "manufacturer": "Boeing",
            "model": "737-800",
        },
    )
    conn.commit()


def test_summarize_empty():
    settings_df = pd.DataFrame()
    settings = _settings(__import__("pathlib").Path("/tmp"))
    summary = analyze.summarize(settings_df, settings)
    assert summary["total_events"] == 0
    assert summary["annualized_estimate"] == 0.0


def test_load_events_and_summarize(tmp_path):
    settings = _settings(tmp_path)
    conn = storage.connect(settings.db_path)

    base = int(datetime(2026, 6, 3, 14, 0, tzinfo=timezone.utc).timestamp())  # 10am local (EDT)
    _seed_event(conn, "abc123", base, "arrival", base, 0.10, 250, 50.0)
    _seed_event(conn, "abc124", base + 300, "departure", base + 300, 0.40, 600, 230.0)
    _seed_event(conn, "abc125", base + 3600, "arrival", base + 3600, 0.90, 1600, 90.0, aircraft_type="C130")
    conn.close()

    df = analyze.load_events(settings.db_path, settings)
    assert len(df) == 3
    assert set(df["distance_band"]) == {
        "Direct flyover (<= 0.25 mi)",
        "Very close (<= 0.5 mi)",
        "Nearby corridor (<= 1 mi)",
    }

    summary = analyze.summarize(df, settings)
    assert summary["total_events"] == 3
    assert summary["by_arrival_departure"].set_index("flight_type")["count"].to_dict() == {
        "arrival": 2,
        "departure": 1,
    }
    # First two events are 5 minutes apart -> same cluster; third is 1hr later -> new cluster.
    assert summary["num_clusters_2plus"] == 1
    assert summary["largest_cluster_size"] == 2

    by_alt = summary["by_altitude_band"].set_index("altitude_band")["count"].to_dict()
    assert by_alt["0-300 ft"] == 1
    assert by_alt["500-750 ft"] == 1
    assert by_alt["1500+ ft"] == 1


def test_altitude_band_boundaries():
    assert analyze._altitude_band(0) == "0-300 ft"
    assert analyze._altitude_band(299.9) == "0-300 ft"
    assert analyze._altitude_band(300) == "300-500 ft"
    assert analyze._altitude_band(1500) == "1500+ ft"
    assert analyze._altitude_band(None) == "Unknown"


def test_detect_clusters_groups_by_gap():
    df = pd.DataFrame({"closest_time": [1000, 1500, 1600, 10000]})
    clustered = analyze.detect_clusters(df, window_minutes=15)
    ids = list(clustered["cluster_id"])
    assert ids[0] == ids[1] == ids[2] != ids[3]

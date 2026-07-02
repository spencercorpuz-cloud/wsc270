"""Aggregate stored flyover events into the report's headline breakdowns."""
from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from . import storage
from .config import Settings

ALTITUDE_BANDS_FT: list[tuple[str, float, float | None]] = [
    ("0-300 ft", 0, 300),
    ("300-500 ft", 300, 500),
    ("500-750 ft", 500, 750),
    ("750-1000 ft", 750, 1000),
    ("1000-1500 ft", 1000, 1500),
    ("1500+ ft", 1500, None),
]

DOW_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _altitude_band(agl: float | None) -> str:
    if agl is None or pd.isna(agl):
        return "Unknown"
    for label, low, high in ALTITUDE_BANDS_FT:
        if high is None:
            if agl >= low:
                return label
        elif low <= agl < high:
            return label
    return "Unknown"


def _distance_band_fn(direct_mi: float, very_close_mi: float, nearby_mi: float):
    def f(mi: float) -> str:
        if mi <= direct_mi:
            return f"Direct flyover (<= {direct_mi:g} mi)"
        if mi <= very_close_mi:
            return f"Very close (<= {very_close_mi:g} mi)"
        if mi <= nearby_mi:
            return f"Nearby corridor (<= {nearby_mi:g} mi)"
        return "Outside bands"

    return f


def load_events(db_path: Path, settings: Settings) -> pd.DataFrame:
    conn = storage.connect(db_path)
    try:
        df = pd.read_sql_query("SELECT * FROM flyover_events", conn)
    finally:
        conn.close()

    if df.empty:
        return df

    tz = ZoneInfo(settings.local_tz)
    df["closest_dt_utc"] = pd.to_datetime(df["closest_time"], unit="s", utc=True)
    df["closest_dt_local"] = df["closest_dt_utc"].dt.tz_convert(tz)
    df["month"] = df["closest_dt_local"].dt.strftime("%Y-%m")
    df["day_of_week"] = df["closest_dt_local"].dt.day_name()
    df["hour_of_day"] = df["closest_dt_local"].dt.hour
    df["altitude_band"] = df["closest_alt_ft_agl"].apply(_altitude_band)
    band_fn = _distance_band_fn(settings.direct_flyover_mi, settings.very_close_mi, settings.nearby_mi)
    df["distance_band"] = df["closest_distance_mi"].apply(band_fn)
    df["aircraft_label"] = df["aircraft_type"].fillna("Unknown")
    df = df.sort_values("closest_time").reset_index(drop=True)
    return df


def detect_clusters(df: pd.DataFrame, window_minutes: int) -> pd.DataFrame:
    """Assigns a cluster_id to each event: consecutive events (sorted by
    time) less than window_minutes apart share a cluster.
    """
    if df.empty:
        df = df.copy()
        df["cluster_id"] = pd.Series(dtype="int64")
        return df
    df = df.sort_values("closest_time").reset_index(drop=True).copy()
    gap = df["closest_time"].diff().fillna(float("inf"))
    new_cluster = gap > (window_minutes * 60)
    df["cluster_id"] = new_cluster.cumsum()
    return df


def summarize(df: pd.DataFrame, settings: Settings) -> dict:
    if df.empty:
        return {
            "total_events": 0,
            "date_range_days": (settings.analysis_end - settings.analysis_start).days,
            "annualized_estimate": 0.0,
            "by_month": pd.DataFrame(),
            "by_day_of_week": pd.DataFrame(),
            "by_hour": pd.DataFrame(),
            "by_aircraft_type": pd.DataFrame(),
            "by_arrival_departure": pd.DataFrame(),
            "by_altitude_band": pd.DataFrame(),
            "by_distance_band": pd.DataFrame(),
            "by_runway": pd.DataFrame(),
            "closest_overall": None,
            "clusters": pd.DataFrame(),
        }

    days_measured = max(1, (settings.analysis_end - settings.analysis_start).days)
    total_events = len(df)
    annualized = total_events / days_measured * 365.25

    clustered = detect_clusters(df, settings.cluster_window_minutes)
    cluster_sizes = clustered.groupby("cluster_id").size()

    return {
        "total_events": total_events,
        "date_range_days": days_measured,
        "annualized_estimate": annualized,
        "by_month": df.groupby("month").size().rename("count").reset_index().sort_values("month"),
        "by_day_of_week": (
            df.groupby("day_of_week").size().reindex(DOW_ORDER, fill_value=0).rename("count").reset_index()
        ),
        "by_hour": (
            df.groupby("hour_of_day").size().reindex(range(24), fill_value=0).rename("count").reset_index()
        ),
        "by_aircraft_type": (
            df.groupby("aircraft_label").size().rename("count").reset_index().sort_values("count", ascending=False)
        ),
        "by_arrival_departure": df.groupby("flight_type").size().rename("count").reset_index(),
        "by_altitude_band": (
            df.groupby("altitude_band")
            .size()
            .reindex([b[0] for b in ALTITUDE_BANDS_FT] + ["Unknown"], fill_value=0)
            .rename("count")
            .reset_index()
        ),
        "by_distance_band": df.groupby("distance_band").size().rename("count").reset_index(),
        "by_runway": (
            df.groupby(df["runway_inferred"].fillna("Unclassified")).size().rename("count").reset_index()
        ),
        "closest_overall": df.loc[df["closest_distance_mi"].idxmin()].to_dict(),
        "clusters": pd.DataFrame(
            {
                "cluster_size": cluster_sizes.values,
            }
        ),
        "num_clusters_2plus": int((cluster_sizes >= 2).sum()),
        "largest_cluster_size": int(cluster_sizes.max()) if not cluster_sizes.empty else 0,
    }

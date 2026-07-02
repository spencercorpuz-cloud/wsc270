"""Turn scored flyover events into CSV exports, charts, and a markdown report."""
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import analyze, storage
from .config import Settings

log = logging.getLogger(__name__)

# Fixed-order, colorblind-safe categorical palette (Okabe-Ito). Used for
# charts with a handful of distinct, named categories (aircraft type,
# arrival/departure, runway). Single-series ordered charts (month, day of
# week, hour, altitude/distance bands) use one consistent hue instead, since
# there's nothing to distinguish by identity there.
CATEGORICAL = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"]
SEQUENTIAL_HUE = "#0072B2"
INK = "#333333"
MUTED_GRID = "#DDDDDD"


def _style_axes(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="both", colors=INK, labelsize=9)
    ax.yaxis.grid(True, color=MUTED_GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _bar_chart(labels, values, title, ylabel, path: Path, color=SEQUENTIAL_HUE, rotate=0):
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    bars = ax.bar(labels, values, color=color, width=0.62, edgecolor="white", linewidth=0.5)
    ax.set_title(title, fontsize=12, color=INK, loc="left", fontweight="bold")
    ax.set_ylabel(ylabel, fontsize=9, color=INK)
    _style_axes(ax)
    if rotate:
        plt.setp(ax.get_xticklabels(), rotation=rotate, ha="right")
    for rect in bars:
        h = rect.get_height()
        if h > 0:
            ax.annotate(
                f"{int(h)}",
                xy=(rect.get_x() + rect.get_width() / 2, h),
                xytext=(0, 2),
                textcoords="offset points",
                ha="center",
                fontsize=8,
                color=INK,
            )
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def generate_charts(summary: dict, settings: Settings) -> list[Path]:
    charts_dir = settings.report_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    if summary["total_events"] == 0:
        return paths

    by_month = summary["by_month"]
    p = charts_dir / "by_month.png"
    _bar_chart(by_month["month"], by_month["count"], "Flyovers by month", "Events", p, rotate=45)
    paths.append(p)

    by_dow = summary["by_day_of_week"]
    p = charts_dir / "by_day_of_week.png"
    _bar_chart(by_dow["day_of_week"], by_dow["count"], "Flyovers by day of week", "Events", p, rotate=30)
    paths.append(p)

    by_hour = summary["by_hour"]
    p = charts_dir / "by_hour.png"
    _bar_chart(by_hour["hour_of_day"], by_hour["count"], "Flyovers by hour of day (local time)", "Events", p)
    paths.append(p)

    by_alt = summary["by_altitude_band"]
    p = charts_dir / "by_altitude_band.png"
    _bar_chart(by_alt["altitude_band"], by_alt["count"], "Flyovers by altitude band (AGL, approx.)", "Events", p, rotate=20)
    paths.append(p)

    by_dist = summary["by_distance_band"]
    p = charts_dir / "by_distance_band.png"
    _bar_chart(by_dist["distance_band"], by_dist["count"], "Flyovers by distance band from home", "Events", p, rotate=15)
    paths.append(p)

    by_type = summary["by_aircraft_type"].head(12)
    colors = [CATEGORICAL[i % len(CATEGORICAL)] for i in range(len(by_type))]
    p = charts_dir / "by_aircraft_type.png"
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    bars = ax.bar(by_type["aircraft_label"], by_type["count"], color=colors, width=0.62, edgecolor="white", linewidth=0.5)
    ax.set_title("Flyovers by aircraft type", fontsize=12, color=INK, loc="left", fontweight="bold")
    ax.set_ylabel("Events", fontsize=9, color=INK)
    _style_axes(ax)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    for rect in bars:
        h = rect.get_height()
        if h > 0:
            ax.annotate(f"{int(h)}", xy=(rect.get_x() + rect.get_width() / 2, h), xytext=(0, 2),
                        textcoords="offset points", ha="center", fontsize=8, color=INK)
    fig.tight_layout()
    fig.savefig(p)
    plt.close(fig)
    paths.append(p)

    return paths


def export_csvs(df: pd.DataFrame, summary: dict, settings: Settings) -> list[Path]:
    settings.report_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    events_path = settings.report_dir / "flyover_events.csv"
    df.to_csv(events_path, index=False)
    paths.append(events_path)

    if summary["total_events"] == 0:
        return paths

    for key in (
        "by_month",
        "by_day_of_week",
        "by_hour",
        "by_aircraft_type",
        "by_arrival_departure",
        "by_altitude_band",
        "by_distance_band",
        "by_runway",
    ):
        p = settings.report_dir / f"summary_{key}.csv"
        summary[key].to_csv(p, index=False)
        paths.append(p)

    return paths


def _fmt_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "_No data._\n"
    return df.to_markdown(index=False) + "\n"


def generate_markdown(df: pd.DataFrame, summary: dict, settings: Settings, coverage: dict) -> Path:
    settings.report_dir.mkdir(parents=True, exist_ok=True)
    out_path = settings.report_dir / "REPORT.md"

    lines: list[str] = []
    a = lines.append

    a(f"# Aircraft flyover exposure report — {settings.airport_icao}\n")
    a(
        f"Home location: `{settings.home_lat:.5f}, {settings.home_lon:.5f}` "
        f"(elevation ~{settings.home_elevation_ft_msl:g} ft MSL, used to approximate AGL altitude).\n"
    )
    a(
        f"Measured period: **{settings.analysis_start} to {settings.analysis_end}** "
        f"({summary['date_range_days']} days), based on flights OpenSky Network reports "
        f"arriving at or departing from {settings.airport_icao}.\n"
    )

    a("## Data coverage — read this before the numbers below\n")
    total = coverage.get("flights_seen", 0)
    with_track = coverage.get("flights_with_track", 0)
    without_track = coverage.get("flights_without_track", 0)
    pct_with_track = (with_track / total * 100) if total else 0.0
    a(
        f"- OpenSky reported **{total}** arrival/departure legs at {settings.airport_icao} in this window.\n"
        f"- Of those, **{with_track}** ({pct_with_track:.0f}%) had usable position-track data; "
        f"**{without_track}** had none (outside OpenSky's track retention window, no ADS-B coverage "
        f"at low altitude, or filtered out).\n"
        f"- **{coverage.get('flyover_events', 0)}** flights had a closest approach to home within "
        f"{settings.nearby_mi:g} miles and below {settings.max_altitude_ft_agl:g} ft AGL — these are the "
        "flyover events analyzed below.\n"
    )
    a(
        "> **MacDill AFB is a military airfield.** OpenSky Network explicitly filters/anonymizes "
        "position data for many military and government aircraft as a matter of policy. KC-135, "
        "KC-46, and C-130 traffic — the aircraft in the observational log this report was built "
        "against — may be systematically under-represented or entirely absent here, independent of "
        "the coverage percentage above. Treat this report as a **lower bound** on total exposure, "
        "strongest for civilian/GA traffic and weakest for military traffic. Cross-check the raw "
        "counts against `docs/observation_log.md` and the Flightradar24 weekly-operations sample in "
        "`data/reference/` before drawing conclusions about overall exposure levels.\n"
    )

    if summary["total_events"] == 0:
        a("## No flyover events found in this window\n")
        a(
            "No tracked flight came within the configured distance/altitude bands during the "
            "measured period. This may reflect genuinely low OpenSky-visible traffic near the "
            "home, or it may reflect the coverage gap described above (especially if "
            "`flights_with_track` is low). Re-run after widening the date range or after OpenSky "
            "accumulates more coverage.\n"
        )
        out_path.write_text("\n".join(lines))
        return out_path

    a("## Headline numbers\n")
    a(
        f"- **{summary['total_events']}** flyover events recorded over {summary['date_range_days']} days.\n"
        f"- Annualized estimate: **{summary['annualized_estimate']:.0f} events/year** "
        "(measured-period count scaled to 365.25 days — a straight-line extrapolation, not a "
        "seasonally adjusted forecast; treat with caution over short measurement windows).\n"
    )
    closest = summary["closest_overall"]
    if closest:
        a(
            f"- Closest single approach: **{closest['closest_distance_mi']:.3f} mi** "
            f"({closest.get('aircraft_type') or 'unknown type'}, {closest['flight_type']}, "
            f"~{closest.get('closest_alt_ft_agl'):.0f} ft AGL) at {closest['closest_dt_local']}.\n"
            if closest.get("closest_alt_ft_agl") is not None
            else f"- Closest single approach: **{closest['closest_distance_mi']:.3f} mi** at {closest['closest_dt_local']}.\n"
        )
    a(
        f"- **{summary['num_clusters_2plus']}** time clusters of 2+ events within "
        f"{settings.cluster_window_minutes} minutes of each other "
        f"(largest cluster: {summary['largest_cluster_size']} events).\n"
    )

    a("## By month\n")
    a(_fmt_table(summary["by_month"]))
    a("![Flyovers by month](charts/by_month.png)\n")

    a("## By day of week\n")
    a(_fmt_table(summary["by_day_of_week"]))
    a("![Flyovers by day of week](charts/by_day_of_week.png)\n")

    a("## By hour of day (local time)\n")
    a(_fmt_table(summary["by_hour"]))
    a("![Flyovers by hour of day](charts/by_hour.png)\n")

    a("## By aircraft type\n")
    a(_fmt_table(summary["by_aircraft_type"]))
    a("![Flyovers by aircraft type](charts/by_aircraft_type.png)\n")

    a("## Arrival vs. departure\n")
    a(_fmt_table(summary["by_arrival_departure"]))

    a("## By altitude band (AGL, approximate)\n")
    a(_fmt_table(summary["by_altitude_band"]))
    a("![Flyovers by altitude band](charts/by_altitude_band.png)\n")

    a("## By distance band from home\n")
    a(_fmt_table(summary["by_distance_band"]))
    a("![Flyovers by distance band](charts/by_distance_band.png)\n")

    a("## Inferred runway direction\n")
    a(
        "Classified from ground track heading at closest approach: headings near 050° are "
        "attributed to runway 05, near 230° to runway 23, and anything else is left "
        "unclassified (pattern work, transitions, or noisy track data).\n"
    )
    a(_fmt_table(summary["by_runway"]))

    a("## Raw data\n")
    a(
        "Full event-level records (one row per flyover, with timestamp, distance, altitude, "
        "heading, aircraft type, and runway classification) are in `flyover_events.csv`. "
        "Per-breakdown CSVs matching each table above are also in this directory.\n"
    )

    out_path.write_text("\n".join(lines))
    return out_path


def run_report(settings: Settings) -> Path:
    df = analyze.load_events(settings.db_path, settings)
    summary = analyze.summarize(df, settings)

    conn = storage.connect(settings.db_path)
    coverage = storage.coverage_stats(conn)
    conn.close()

    export_csvs(df, summary, settings)
    generate_charts(summary, settings)
    report_path = generate_markdown(df, summary, settings, coverage)
    log.info("Report written to %s", report_path)
    return report_path

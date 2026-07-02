"""Command-line entry point.

    python -m flyover fetch    # pull + score OpenSky data into the local cache
    python -m flyover report   # regenerate CSVs/charts/markdown from the cache
    python -m flyover run      # fetch, then report
"""
from __future__ import annotations

import argparse
import logging
import sys

from . import pipeline, report
from .aircraft_db import load_aircraft_lookup
from .config import ConfigError, load_settings


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="flyover", description=__doc__)
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch", help="Fetch and score OpenSky data for the configured window.")
    sub.add_parser("report", help="Regenerate the report from already-fetched data.")
    sub.add_parser("run", help="Fetch, then report.")
    return parser


def _do_fetch(settings) -> None:
    aircraft_table = {}
    if settings.enrich_aircraft_type:
        print("Loading aircraft type database (first run downloads ~100MB, cached after)...")
        aircraft_table = load_aircraft_lookup(settings.cache_dir)
    print(f"Fetching {settings.airport_icao} flights from {settings.analysis_start} to {settings.analysis_end}...")
    stats = pipeline.run_pipeline(settings, aircraft_table=aircraft_table)
    print(
        f"Done. Flights seen: {stats['flights_seen']}, with track: {stats['flights_with_track']}, "
        f"without track: {stats['flights_without_track']}, flyover events: {stats['flyover_events']}."
    )


def _do_report(settings) -> None:
    path = report.run_report(settings)
    print(f"Report written to {path}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    try:
        if args.command == "fetch":
            _do_fetch(settings)
        elif args.command == "report":
            _do_report(settings)
        elif args.command == "run":
            _do_fetch(settings)
            _do_report(settings)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

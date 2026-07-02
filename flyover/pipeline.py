"""Fetch, dedupe, and score flights against the home location.

For each 7-day window in the analysis range:
  1. Pull arrivals and departures for the airport (OpenSky caps this query
     at 7 days, hence the windowing).
  2. For each flight not already processed, fetch its position track.
  3. If a track exists, find the closest approach to home (interpolated
     between track points, not just nearest sample) and its altitude/heading.
  4. If that closest approach is within the "nearby" distance band and below
     the altitude cutoff, store it as a flyover event.
  5. Mark the flight processed either way, and the window fetched, so
     re-running the pipeline is a cheap no-op over unchanged history.

Every flight is marked processed regardless of outcome, which is what lets
`storage.coverage_stats` report what fraction of flights had no track data
at all -- the number that matters most for judging how much of MacDill's
(largely military) traffic OpenSky can actually see.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from . import storage
from .aircraft_db import lookup as aircraft_lookup
from .config import Settings
from .geo import closest_point_on_segment_miles, haversine_miles, meters_to_feet
from .opensky_client import OpenSkyClient
from .runway import classify_runway

log = logging.getLogger(__name__)

WINDOW_DAYS = 7


def _epoch(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def week_windows(start: date, end: date):
    cur = start
    step = timedelta(days=WINDOW_DAYS)
    while cur < end:
        nxt = min(cur + step, end)
        yield cur, nxt
        cur = nxt


@dataclass
class ClosestApproach:
    distance_mi: float
    time_epoch: float
    alt_ft_msl: float | None
    heading_deg: float | None


def _closest_approach(path: list[list], home_lat: float, home_lon: float) -> ClosestApproach | None:
    """path is OpenSky's raw track path: [time, lat, lon, baro_alt_m, true_track, on_ground]."""
    pts = [
        {
            "time": p[0],
            "lat": p[1],
            "lon": p[2],
            "baro_alt_m": p[3],
            "heading": p[4],
            "on_ground": p[5],
        }
        for p in path
        if p[1] is not None and p[2] is not None
    ]
    if not pts:
        return None
    if len(pts) == 1:
        p = pts[0]
        d = haversine_miles(home_lat, home_lon, p["lat"], p["lon"])
        return ClosestApproach(d, p["time"], meters_to_feet(p["baro_alt_m"]), p["heading"])

    best: ClosestApproach | None = None
    for a, b in zip(pts, pts[1:]):
        d, t = closest_point_on_segment_miles(home_lat, home_lon, a["lat"], a["lon"], b["lat"], b["lon"])
        if best is not None and d >= best.distance_mi:
            continue
        interp_time = a["time"] + t * (b["time"] - a["time"])
        alt_a, alt_b = a["baro_alt_m"], b["baro_alt_m"]
        alt_m = alt_a + t * (alt_b - alt_a) if (alt_a is not None and alt_b is not None) else (alt_a or alt_b)
        heading = a["heading"] if t < 0.5 else b["heading"]
        best = ClosestApproach(d, interp_time, meters_to_feet(alt_m), heading)
    return best


def _process_flight(
    conn,
    client: OpenSkyClient,
    settings: Settings,
    flight: dict,
    flight_type: str,
    aircraft_table: dict,
) -> None:
    icao24 = flight.get("icao24")
    first_seen = flight.get("firstSeen")
    if not icao24 or first_seen is None:
        return
    if storage.flight_processed(conn, icao24, first_seen, flight_type):
        return

    track = client.get_track(icao24, first_seen)
    track_available = bool(track and track.get("path"))

    if track_available:
        approach = _closest_approach(track["path"], settings.home_lat, settings.home_lon)
        if approach is not None and approach.distance_mi <= settings.nearby_mi:
            alt_agl = (
                approach.alt_ft_msl - settings.home_elevation_ft_msl
                if approach.alt_ft_msl is not None
                else None
            )
            if alt_agl is None or alt_agl <= settings.max_altitude_ft_agl:
                ac = aircraft_lookup(icao24, aircraft_table)
                storage.insert_flyover_event(
                    conn,
                    {
                        "icao24": icao24,
                        "first_seen": first_seen,
                        "flight_type": flight_type,
                        "callsign": (flight.get("callsign") or "").strip() or None,
                        "last_seen": flight.get("lastSeen"),
                        "est_departure_airport": flight.get("estDepartureAirport"),
                        "est_arrival_airport": flight.get("estArrivalAirport"),
                        "closest_time": int(approach.time_epoch),
                        "closest_distance_mi": approach.distance_mi,
                        "closest_alt_ft_msl": approach.alt_ft_msl,
                        "closest_alt_ft_agl": alt_agl,
                        "heading_at_closest": approach.heading_deg,
                        "runway_inferred": classify_runway(approach.heading_deg),
                        "aircraft_type": ac["type"] or None,
                        "manufacturer": ac["manufacturer"] or None,
                        "model": ac["model"] or None,
                    },
                )

    storage.mark_flight_processed(
        conn,
        icao24,
        first_seen,
        flight_type,
        (flight.get("callsign") or "").strip() or None,
        flight.get("lastSeen"),
        track_available,
        int(time.time()),
    )


def run_pipeline(settings: Settings, aircraft_table: dict | None = None) -> dict:
    if not settings.has_opensky_credentials():
        raise RuntimeError(
            "OPENSKY_CLIENT_ID / OPENSKY_CLIENT_SECRET are not set. Register a free "
            "account at https://opensky-network.org and create an API client under "
            "your account settings, then add the credentials to .env."
        )

    client = OpenSkyClient(settings.opensky_client_id, settings.opensky_client_secret)
    conn = storage.connect(settings.db_path)
    aircraft_table = aircraft_table or {}

    windows = list(week_windows(settings.analysis_start, settings.analysis_end))
    for i, (win_start, win_end) in enumerate(windows, start=1):
        begin_epoch, end_epoch = _epoch(win_start), _epoch(win_end)
        if storage.window_fetched(conn, settings.airport_icao, begin_epoch, end_epoch):
            log.info("Window %s -> %s already fetched, skipping.", win_start, win_end)
            continue

        log.info(
            "Fetching window %d/%d: %s -> %s", i, len(windows), win_start, win_end
        )
        arrivals = client.get_arrivals(settings.airport_icao, begin_epoch, end_epoch)
        departures = client.get_departures(settings.airport_icao, begin_epoch, end_epoch)

        for flight in arrivals:
            _process_flight(conn, client, settings, flight, "arrival", aircraft_table)
        for flight in departures:
            _process_flight(conn, client, settings, flight, "departure", aircraft_table)

        conn.commit()
        storage.mark_window_fetched(conn, settings.airport_icao, begin_epoch, end_epoch, int(time.time()))

    stats = storage.coverage_stats(conn)
    conn.close()
    return stats

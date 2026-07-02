"""SQLite cache/store for fetched flight data.

Three tables:

- fetch_windows: which 7-day (icao, begin, end) windows have already been
  pulled from /flights/arrival and /flights/departure, so re-running the
  pipeline doesn't re-fetch unchanged history.
- processed_flights: every individual flight leg (arrival or departure)
  that's been resolved to a track (or found to have none), so re-running
  never re-fetches /tracks/all for the same flight twice. This table is
  also what lets the report quantify OpenSky's coverage gap.
- flyover_events: one row per flight whose closest approach to home fell
  within the configured distance/altitude bands -- the actual exposure data.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS fetch_windows (
    airport_icao TEXT NOT NULL,
    window_start INTEGER NOT NULL,
    window_end INTEGER NOT NULL,
    fetched_at INTEGER NOT NULL,
    PRIMARY KEY (airport_icao, window_start, window_end)
);

CREATE TABLE IF NOT EXISTS processed_flights (
    icao24 TEXT NOT NULL,
    first_seen INTEGER NOT NULL,
    flight_type TEXT NOT NULL,
    callsign TEXT,
    last_seen INTEGER,
    track_available INTEGER NOT NULL,
    processed_at INTEGER NOT NULL,
    PRIMARY KEY (icao24, first_seen, flight_type)
);

CREATE TABLE IF NOT EXISTS flyover_events (
    icao24 TEXT NOT NULL,
    first_seen INTEGER NOT NULL,
    flight_type TEXT NOT NULL,
    callsign TEXT,
    last_seen INTEGER,
    est_departure_airport TEXT,
    est_arrival_airport TEXT,
    closest_time INTEGER NOT NULL,
    closest_distance_mi REAL NOT NULL,
    closest_alt_ft_msl REAL,
    closest_alt_ft_agl REAL,
    heading_at_closest REAL,
    runway_inferred TEXT,
    aircraft_type TEXT,
    manufacturer TEXT,
    model TEXT,
    PRIMARY KEY (icao24, first_seen, flight_type)
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    return conn


def window_fetched(conn: sqlite3.Connection, airport: str, window_start: int, window_end: int) -> bool:
    cur = conn.execute(
        "SELECT 1 FROM fetch_windows WHERE airport_icao = ? AND window_start = ? AND window_end = ?",
        (airport, window_start, window_end),
    )
    return cur.fetchone() is not None


def mark_window_fetched(conn: sqlite3.Connection, airport: str, window_start: int, window_end: int, fetched_at: int) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO fetch_windows (airport_icao, window_start, window_end, fetched_at) "
        "VALUES (?, ?, ?, ?)",
        (airport, window_start, window_end, fetched_at),
    )
    conn.commit()


def flight_processed(conn: sqlite3.Connection, icao24: str, first_seen: int, flight_type: str) -> bool:
    cur = conn.execute(
        "SELECT 1 FROM processed_flights WHERE icao24 = ? AND first_seen = ? AND flight_type = ?",
        (icao24, first_seen, flight_type),
    )
    return cur.fetchone() is not None


def mark_flight_processed(
    conn: sqlite3.Connection,
    icao24: str,
    first_seen: int,
    flight_type: str,
    callsign: str | None,
    last_seen: int | None,
    track_available: bool,
    processed_at: int,
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO processed_flights "
        "(icao24, first_seen, flight_type, callsign, last_seen, track_available, processed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (icao24, first_seen, flight_type, callsign, last_seen, int(track_available), processed_at),
    )


def insert_flyover_event(conn: sqlite3.Connection, event: dict) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO flyover_events (
            icao24, first_seen, flight_type, callsign, last_seen,
            est_departure_airport, est_arrival_airport,
            closest_time, closest_distance_mi, closest_alt_ft_msl, closest_alt_ft_agl,
            heading_at_closest, runway_inferred, aircraft_type, manufacturer, model
        ) VALUES (
            :icao24, :first_seen, :flight_type, :callsign, :last_seen,
            :est_departure_airport, :est_arrival_airport,
            :closest_time, :closest_distance_mi, :closest_alt_ft_msl, :closest_alt_ft_agl,
            :heading_at_closest, :runway_inferred, :aircraft_type, :manufacturer, :model
        )
        """,
        event,
    )


def coverage_stats(conn: sqlite3.Connection) -> dict:
    total = conn.execute("SELECT COUNT(*) FROM processed_flights").fetchone()[0]
    with_track = conn.execute(
        "SELECT COUNT(*) FROM processed_flights WHERE track_available = 1"
    ).fetchone()[0]
    events = conn.execute("SELECT COUNT(*) FROM flyover_events").fetchone()[0]
    return {
        "flights_seen": total,
        "flights_with_track": with_track,
        "flights_without_track": total - with_track,
        "flyover_events": events,
    }

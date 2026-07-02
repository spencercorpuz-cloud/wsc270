"""Optional aircraft-type enrichment via OpenSky's public metadata database.

The /flights and /tracks endpoints only return an icao24 hex address, not a
human-readable aircraft type. OpenSky separately publishes a CSV dump of
known icao24 -> aircraft metadata mappings, which we download once and cache
locally. This is best-effort: if the download fails or a given icao24 isn't
in the database (both common for military aircraft, which are often absent
or scrubbed), lookups just return an "Unknown" record instead of raising.
"""
from __future__ import annotations

import csv
import logging
from pathlib import Path

import requests

log = logging.getLogger(__name__)

METADATA_URL = "https://opensky-network.org/datasets/metadata/aircraftDatabase.csv"
UNKNOWN = {"type": "", "manufacturer": "", "model": "", "operator": ""}


def ensure_aircraft_db(cache_dir: Path) -> Path | None:
    dest = cache_dir / "aircraftDatabase.csv"
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    tmp = dest.with_suffix(".csv.part")
    try:
        resp = requests.get(METADATA_URL, timeout=300, stream=True)
        resp.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                f.write(chunk)
        tmp.rename(dest)
    except Exception:
        log.warning(
            "Could not download OpenSky aircraft metadata database; "
            "aircraft type enrichment will be skipped.",
            exc_info=True,
        )
        tmp.unlink(missing_ok=True)
        return None
    return dest


def load_aircraft_lookup(cache_dir: Path) -> dict[str, dict]:
    """Returns {icao24_lowercase: {type, manufacturer, model, operator}}.
    Returns an empty dict (not an error) if the database is unavailable.
    """
    path = ensure_aircraft_db(cache_dir)
    if path is None:
        return {}
    lookup: dict[str, dict] = {}
    try:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            for row in reader:
                icao24 = (row.get("icao24") or "").strip().lower()
                if not icao24:
                    continue
                lookup[icao24] = {
                    "type": (row.get("typecode") or "").strip(),
                    "manufacturer": (row.get("manufacturername") or "").strip(),
                    "model": (row.get("model") or "").strip(),
                    "operator": (row.get("operator") or "").strip(),
                }
    except Exception:
        log.warning("Failed to parse aircraft metadata database.", exc_info=True)
        return {}
    return lookup


def lookup(icao24: str | None, table: dict[str, dict]) -> dict:
    if not icao24:
        return dict(UNKNOWN)
    return table.get(icao24.strip().lower(), UNKNOWN)

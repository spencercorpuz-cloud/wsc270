"""Environment-driven configuration.

All site-specific values (home coordinates, credentials) live in a local
.env file (gitignored) rather than in source. See .env.example for the full
list of variables and their meaning.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class ConfigError(RuntimeError):
    pass


def _str(name: str, default: str | None = None) -> str | None:
    val = os.environ.get(name)
    return val if val not in (None, "") else default


def _require_float(name: str) -> float:
    val = os.environ.get(name)
    if val in (None, ""):
        raise ConfigError(
            f"Missing required environment variable: {name}. "
            "Copy .env.example to .env and fill it in."
        )
    try:
        return float(val)
    except ValueError as exc:
        raise ConfigError(f"Environment variable {name}={val!r} is not a valid number.") from exc


def _float(name: str, default: float) -> float:
    val = os.environ.get(name)
    return float(val) if val not in (None, "") else default


def _int(name: str, default: int) -> int:
    val = os.environ.get(name)
    return int(val) if val not in (None, "") else default


def _bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val in (None, ""):
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    home_lat: float
    home_lon: float
    home_elevation_ft_msl: float
    airport_icao: str
    opensky_client_id: str | None
    opensky_client_secret: str | None
    analysis_start: date
    analysis_end: date
    direct_flyover_mi: float
    very_close_mi: float
    nearby_mi: float
    max_altitude_ft_agl: float
    cluster_window_minutes: int
    local_tz: str
    enrich_aircraft_type: bool
    data_dir: Path
    cache_dir: Path
    report_dir: Path

    @property
    def db_path(self) -> Path:
        return self.cache_dir / "flyover.db"

    def has_opensky_credentials(self) -> bool:
        return bool(self.opensky_client_id and self.opensky_client_secret)


def load_settings() -> Settings:
    data_dir = Path(_str("DATA_DIR", "data"))
    cache_dir = data_dir / "cache"
    report_dir = Path(_str("REPORT_DIR", "reports"))
    cache_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    start = date.fromisoformat(_str("ANALYSIS_START_DATE", "2026-06-01"))
    end = date.fromisoformat(_str("ANALYSIS_END_DATE", date.today().isoformat()))
    if end <= start:
        raise ConfigError("ANALYSIS_END_DATE must be after ANALYSIS_START_DATE.")

    return Settings(
        home_lat=_require_float("HOME_LAT"),
        home_lon=_require_float("HOME_LON"),
        home_elevation_ft_msl=_float("HOME_ELEVATION_FT_MSL", 20.0),
        airport_icao=(_str("AIRPORT_ICAO", "KMCF") or "KMCF").upper(),
        opensky_client_id=_str("OPENSKY_CLIENT_ID"),
        opensky_client_secret=_str("OPENSKY_CLIENT_SECRET"),
        analysis_start=start,
        analysis_end=end,
        direct_flyover_mi=_float("DIRECT_FLYOVER_MI", 0.25),
        very_close_mi=_float("VERY_CLOSE_MI", 0.50),
        nearby_mi=_float("NEARBY_MI", 1.00),
        max_altitude_ft_agl=_float("MAX_ALTITUDE_FT_AGL", 5000.0),
        cluster_window_minutes=_int("CLUSTER_WINDOW_MINUTES", 15),
        local_tz=_str("LOCAL_TZ", "America/New_York"),
        enrich_aircraft_type=_bool("ENRICH_AIRCRAFT_TYPE", True),
        data_dir=data_dir,
        cache_dir=cache_dir,
        report_dir=report_dir,
    )

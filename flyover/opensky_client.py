"""Thin client for the OpenSky Network REST API.

Covers exactly the endpoints this project needs:

- POST <auth>/token             OAuth2 client-credentials login
- GET  /flights/arrival         flights that arrived at an airport
- GET  /flights/departure       flights that departed from an airport
- GET  /tracks/all              position history for one flight

Historical /flights queries are capped at a 7-day window by OpenSky, and
/tracks/all position history is only retained for a limited rolling window
(commonly on the order of ~30 days). Both limits are enforced server-side;
this client does not try to route around them -- it surfaces missing data
(via a None return) so the caller can record the gap instead of guessing.
"""
from __future__ import annotations

import time
from typing import Any

import requests

API_BASE = "https://opensky-network.org/api"
TOKEN_URL = (
    "https://auth.opensky-network.org/auth/realms/opensky-network/"
    "protocol/openid-connect/token"
)


class OpenSkyAuthError(RuntimeError):
    pass


class OpenSkyClient:
    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        session: requests.Session | None = None,
        min_request_interval: float = 2.0,
        max_retries: int = 5,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.session = session or requests.Session()
        self.min_request_interval = min_request_interval
        self.max_retries = max_retries
        self._token: str | None = None
        self._token_expiry: float = 0.0
        self._last_request_ts: float = 0.0

    def is_authenticated(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def _get_token(self) -> str | None:
        if not self.is_authenticated():
            return None
        if self._token and time.time() < self._token_expiry - 30:
            return self._token
        resp = self.session.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            timeout=30,
        )
        if resp.status_code != 200:
            raise OpenSkyAuthError(
                f"OpenSky token request failed ({resp.status_code}): {resp.text[:300]}"
            )
        payload = resp.json()
        self._token = payload["access_token"]
        self._token_expiry = time.time() + float(payload.get("expires_in", 1800))
        return self._token

    def _headers(self) -> dict:
        token = self._get_token()
        return {"Authorization": f"Bearer {token}"} if token else {}

    def _throttle(self) -> None:
        elapsed = time.time() - self._last_request_ts
        if elapsed < self.min_request_interval:
            time.sleep(self.min_request_interval - elapsed)

    def _get(self, path: str, params: dict) -> Any:
        url = f"{API_BASE}{path}"
        last_status = None
        for attempt in range(self.max_retries):
            self._throttle()
            self._last_request_ts = time.time()
            resp = self.session.get(url, params=params, headers=self._headers(), timeout=60)
            last_status = resp.status_code
            if resp.status_code == 200:
                if not resp.text.strip():
                    return None
                return resp.json()
            if resp.status_code in (404,):
                return None
            if resp.status_code in (429, 500, 502, 503, 504):
                wait = min(60.0, (2 ** attempt) * 5.0)
                time.sleep(wait)
                continue
            resp.raise_for_status()
        raise RuntimeError(
            f"OpenSky request to {path} failed after {self.max_retries} retries "
            f"(last status {last_status})."
        )

    def get_arrivals(self, icao: str, begin_epoch: int, end_epoch: int) -> list[dict]:
        data = self._get("/flights/arrival", {"airport": icao, "begin": begin_epoch, "end": end_epoch})
        return data or []

    def get_departures(self, icao: str, begin_epoch: int, end_epoch: int) -> list[dict]:
        data = self._get("/flights/departure", {"airport": icao, "begin": begin_epoch, "end": end_epoch})
        return data or []

    def get_track(self, icao24: str, t_epoch: int) -> dict | None:
        """Position history for the flight containing t_epoch. Returns None
        if OpenSky has no track for this flight (outside retention window,
        never received low enough for ADS-B coverage, or -- notably for a
        military airfield like KMCF -- filtered out as a sensitive aircraft).
        """
        return self._get("/tracks/all", {"icao24": icao24, "time": t_epoch})

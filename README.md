# wsc270 — MacDill AFB (KMCF) home flyover exposure analysis

This is a home-location aircraft exposure analysis, not a flight tracker. It uses
[OpenSky Network](https://opensky-network.org) historical flight and track data to
measure how often aircraft associated with MacDill Air Force Base (IATA `MCF`,
ICAO `KMCF`, runway 05/23) pass near or over a specific home, and turns that into
counts broken down by month, day of week, hour of day, aircraft type,
arrival/departure, altitude band, distance band, and inferred runway direction.

**Read [Limitations](#limitations) before trusting the numbers.** The single
biggest caveat: MacDill is a military airfield, and OpenSky is documented to
filter/anonymize military and government aircraft. Much of the traffic this
analysis was commissioned to measure (KC-135, KC-46, C-130) may be invisible to
it. This tool is honest about that gap in its own output rather than hiding it.

## What it does

1. **Fetch** (`flyover fetch`): pulls every arrival and departure OpenSky has for
   KMCF in a configured date range (`/flights/arrival`, `/flights/departure`),
   then pulls the position track for each flight (`/tracks/all`).
2. **Score**: for each track, finds the closest approach to the home's
   lat/lon (interpolated between GPS samples, not just nearest point), computes
   distance, approximate AGL altitude, ground heading, and infers which physical
   runway (05 or 23) the flight was aligned with. Flights within
   `NEARBY_MI` (default 1.0 mi) and below `MAX_ALTITUDE_FT_AGL` (default 5000 ft)
   are stored as flyover events; everything else is discarded, but *every*
   flight is recorded as "processed" either way, including whether a track was
   available at all -- that's what lets the report quantify OpenSky's coverage
   gap instead of just silently under-counting.
3. **Report** (`flyover report`): aggregates stored events into CSVs, charts, and
   a markdown report (`reports/REPORT.md`) answering the primary question this
   tool exists to answer.

Fetching is incremental and idempotent: re-running `flyover fetch` after
changing `ANALYSIS_END_DATE` only pulls the new date range; already-fetched
weeks and already-scored flights are skipped via a local SQLite cache
(`data/cache/flyover.db`).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt          # or requirements-dev.txt to also get pytest

cp .env.example .env
```

Edit `.env`:

- **`HOME_LAT` / `HOME_LON`** (required) — the home's coordinates. Get precise
  values from a mapping tool. `.env` is gitignored; the real coordinates never
  need to touch source control.
- **`HOME_ELEVATION_FT_MSL`** — ground elevation at the home. Used to convert
  OpenSky's barometric (MSL) altitude into an approximate AGL figure. Look up
  the actual parcel elevation for better accuracy than the placeholder default.
- **`OPENSKY_CLIENT_ID` / `OPENSKY_CLIENT_SECRET`** (required to fetch) —
  register a free account at opensky-network.org, then create an API client
  under account settings. The old anonymous/basic-auth REST API is retired;
  `/flights` and `/tracks` now require OAuth2 client-credentials.
- **`ANALYSIS_START_DATE` / `ANALYSIS_END_DATE`** — the window to analyze.
  OpenSky's `/tracks/all` endpoint only retains position history for a limited
  rolling window (on the order of ~30 days for most accounts), so flights older
  than that will have arrival/departure records but no track, and can't be
  scored for distance. Keep this window recent and re-run `flyover fetch`
  periodically (e.g. weekly, via cron) to accumulate history over time.
- Distance bands (`DIRECT_FLYOVER_MI` / `VERY_CLOSE_MI` / `NEARBY_MI`) and
  altitude cutoff (`MAX_ALTITUDE_FT_AGL`) default to the values specified for
  this analysis; adjust if needed.

See `.env.example` for the full list with inline documentation.

**Run all commands from the repo root** — configuration loading (`python-dotenv`)
resolves `.env` relative to this package's location, not an arbitrary working
directory.

## Usage

```bash
python -m flyover fetch    # pull + score OpenSky data into the local cache
python -m flyover report   # regenerate CSVs/charts/markdown from the cache
python -m flyover run      # fetch, then report
```

Output lands in `reports/` (gitignored):

- `reports/REPORT.md` — the narrative report with headline numbers, every
  requested breakdown, and the data-coverage caveats up front.
- `reports/flyover_events.csv` — one row per flyover event: `icao24`,
  `callsign`, `flight_type` (arrival/departure), timestamps, `closest_distance_mi`,
  `closest_alt_ft_agl`, `heading_at_closest`, `runway_inferred`, `aircraft_type`,
  `manufacturer`, `model`.
- `reports/summary_*.csv` — one CSV per breakdown table in the report.
- `reports/charts/*.png` — bar charts for each breakdown.

## Distance and altitude bands

| Distance band | Threshold |
|---|---|
| Direct flyover | within 0.25 mi of home |
| Very close | within 0.50 mi |
| Nearby / audible corridor | within 1.00 mi |

| Altitude band (AGL, approx.) |
|---|
| 0-300 ft |
| 300-500 ft |
| 500-750 ft |
| 750-1000 ft |
| 1000-1500 ft |
| 1500+ ft |

## Runway inference

MacDill's single runway is named for the magnetic heading you travel while using
it: "05" ~ 050°, "23" ~ 230° (same physical strip, opposite ends). Both landing
and takeoff ground tracks align with the runway centerline near the field, so a
track heading within 30° of 050° at closest approach is classified as runway 05
in use, within 30° of 230° as runway 23, and anything else (pattern work,
transitions, noisy data) is left unclassified rather than guessed. See
`flyover/runway.py`.

Flightradar24's own per-flight runway assignment turned out to be unreliable for
this airport — in a 7-day sample (`data/reference/`), it only labeled a runway
for 7 of 250 total movements, because runway assignment there depends on
receiving a transponder signal at very low altitude near the field. That's the
reason this project infers runway from track geometry itself instead of trusting
a third-party "runway used" field.

## Limitations

**Military aircraft are the whole reason this analysis exists, and OpenSky is
the part of the stack least likely to show them.** MacDill is a military
airfield (KC-135, KC-46, C-130 traffic, per `docs/observation_log.md`). OpenSky
Network's public API and crowdsourced feed are documented to filter or
anonymize position data for sensitive military/government aircraft. That
filtering happens upstream of anything this tool can detect or correct for — a
flight with no track available (tracked in `flights_without_track` in the
report's coverage section) might mean "outside ADS-B coverage," "outside
OpenSky's retention window," or "filtered as sensitive," and there's no way to
tell those apart from the API response alone.

**Practical effect:** treat every count in this report as a **lower bound**,
strongest for civilian/general-aviation traffic and weakest for military
traffic. Cross-check the report's numbers against `docs/observation_log.md`
(human-observed events, including specific KC-135/KC-46/C-130 sightings) and
`data/reference/fr24_kmcf_operations_*.csv` (a known 7-day total-operations
count from Flightradar24) — if OpenSky's flyover-event count for the same week
is far below what those sources imply, that's the coverage gap made visible,
not evidence of low actual exposure.

Other approximations worth knowing about:

- **AGL altitude is approximate.** OpenSky reports barometric altitude (MSL);
  this tool subtracts a single configured home elevation to estimate AGL. It
  doesn't account for local terrain variation along the flight path or for
  barometric (QNH) miscalibration, both usually small relative to the width of
  the altitude bands used here.
- **Closest approach uses linear interpolation between GPS samples**, not just
  the single closest reported point — track points can be tens of seconds
  apart, so a genuine close pass between two samples would otherwise be missed.
- **KMCF vs. TPA.** Tampa International Airport (TPA) is a separate, nearby
  civilian airport. Some observed traffic (see the 6/17 log entry) is
  explicitly TPA traffic, not MacDill's. This tool only queries KMCF; it will
  not explain or count TPA-origin flyovers.
- **Annualized estimates are straight-line extrapolations** (measured count ÷
  measured days × 365.25), not seasonally adjusted. Short measurement windows
  should be treated as rough, not authoritative, annual figures — accumulate
  more weeks of `flyover fetch` runs before leaning on the annualized number.

## Project layout

```
flyover/
  config.py        .env-driven settings (home coords, credentials, bands, paths)
  geo.py           haversine distance, point-to-segment closest approach
  runway.py        05/23 runway classification from ground track heading
  opensky_client.py  OAuth2 client + /flights and /tracks HTTP calls
  aircraft_db.py   optional icao24 -> aircraft type/model enrichment
  storage.py       SQLite schema and access (fetch cache, processed flights, events)
  pipeline.py      fetch/dedupe/score orchestration
  analyze.py       aggregation into the report's breakdowns, clustering
  report.py        CSV export, chart generation, markdown report
  cli.py           `flyover fetch|report|run`
tests/             pytest coverage for geo, runway, pipeline scoring, analyze
docs/
  observation_log.md   preserved human observation log, for cross-checking
data/reference/    known-good third-party data (FR24 weekly operations) for validation
```

## Development

```bash
pip install -r requirements-dev.txt
pytest
```

Tests cover the parts of this project that are pure logic and don't need
network access or real credentials: distance geometry, runway classification,
closest-approach scoring against synthetic tracks, and aggregation/clustering.
They do not exercise the live OpenSky API.

# Observation log

Raw human-observed aircraft noise/sighting events near the home, collected before
this tool existed. Preserved here verbatim (lightly formatted) so automated
OpenSky-derived counts can be cross-checked against what was actually seen/heard on
the ground -- this is the main way to sanity-check how much of the real exposure
OpenSky is (and isn't) capturing, given OpenSky's military-aircraft filtering (see
`README.md#limitations`).

Times are local (America/New_York). Sound levels are the observer's own dB
readings and are not calibrated instrumentation.

## June 2026

**6/11**
- 09:16 — Plane takeoff, 45 dB
- (time n/a) — Prop plane overhead, 42 dB
- 10:00 — Plane takeoff, 50 dB
- (time n/a) — Prop plane ~1000 ft west, 41 dB

**6/16**
- 11:45 — Propeller takeoff
- 11:54 — Jet landing
- 12:11 — Propeller plane

**6/17**
- 08:03 — Takeoff from TPA (Tampa International, not KMCF)
- 09:00 — Prop plane
- 18:59 — KC-46 landing
- 19:01 — C-130 landing
- 20:57 — Landing (aircraft type not noted)
- Note: three consecutive landings in this window were noticeable.

**6/21**
- 12:12 — Jet takeoff, heading southwest

**6/26**
- ~19:00 — KC-135 landing, west of position, approx. 200-300 ft, peak flyover
  sound 79 dB directly overhead

**6/29**
- 11:35 — KC-135 takeoff, directly overhead

## Cross-check notes

- The 6/17 08:03 entry is explicitly from **TPA** (Tampa International Airport), a
  separate civilian airport near MacDill, not KMCF. The home may sit under
  flight paths for both airports -- don't attribute every observed jet to MacDill
  without checking which airport's traffic it matches.
- Every military type named here (KC-46, C-130, KC-135) is exactly the traffic
  category OpenSky is documented to filter/anonymize. If the automated report
  shows few or no flyover events on these dates, that is expected under OpenSky's
  policy and should **not** be read as "no aircraft flew over" -- it should be read
  as "OpenSky didn't expose this traffic."
- The 6/26 KC-135 (79 dB, ~200-300 ft) and 6/29 KC-135 (directly overhead takeoff)
  are the two most severe events in this log and the ones least likely to be
  visible to this tool.

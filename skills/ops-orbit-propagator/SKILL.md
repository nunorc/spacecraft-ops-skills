---
name: ops-orbit-propagator
description: Compute satellite passes (AOS/LOS times, max elevation, azimuth, duration) over a ground station given TLE data or a spacecraft name. Use when the user asks about satellite visibility windows, pass predictions, when a satellite will be overhead, or ground station contact opportunities.
compatibility:
  python: ">=3.10"
  package: none — fully self-contained; dependencies are declared inline (PEP 723) and installed automatically by `uv run`
  credentials: SPACETRACK_USER / SPACETRACK_PASS in .env — required only for --spacecraft, which invokes ops-tle-fetcher as a subprocess; not needed for explicit TLE input, and not read by this script directly
metadata:
  version: "0.0.1"
  dependencies:
    - skyfield
    - tabulate
  inputs:
    - name: spacecraft
      type: string
      required: false
      description: Spacecraft name to resolve and fetch a TLE for via space-track.org. Mutually exclusive with tle_line1/tle_line2/spacecraft_name.
    - name: tle_line1
      type: string
      required: false
      description: TLE line 1. Must be given together with tle_line2 and spacecraft_name.
    - name: tle_line2
      type: string
      required: false
      description: TLE line 2. Must be given together with tle_line1 and spacecraft_name.
    - name: spacecraft_name
      type: string
      required: false
      description: Human-readable spacecraft name for the explicit TLE inputs.
    - name: station
      type: string
      required: true
      description: Ground station catalogue name (e.g. "Madrid", "Kiruna") or "lat, lon[, elev_m]".
    - name: start
      type: string (ISO 8601)
      required: false
      default: current UTC time
      description: Propagation start time.
    - name: end
      type: string (ISO 8601)
      required: false
      description: Propagation end time. Provide either end or duration_hours.
    - name: duration_hours
      type: number
      required: false
      default: 24
      description: Hours to propagate from start.
    - name: format
      type: string
      required: false
      default: compact
      enum: [compact, full]
      description: compact is 5-column/Discord-friendly; full is 8-column, adds AOS/LOS at 5° elevation and azimuth at max elevation.
---

# Orbit Propagator

Computes satellite passes over a ground station directly via Skyfield, entirely locally — no HTTP API server or external agent framework required. Use this for quick, local pass computations from any agent working in this repo.

`--station` resolves against the shared ground station catalogue by invoking `ops-ground-stations-catalogue`'s script as a subprocess. Use that skill to list what's available, look up a station's coordinates, or add a new one — anything added there is immediately usable here by name, no restart needed.

`--spacecraft` resolves and fetches a TLE by invoking `ops-tle-fetcher`'s script as a subprocess — this script has no space-track.org credentials or network logic of its own; that surface lives entirely in `ops-tle-fetcher`.

## Usage

Run from the repo root:

```bash
uv run skills/ops-orbit-propagator/scripts/propagate_orbits.py \
  --station Madrid --duration-hours 48 --format full \
  --tle-line1 "<TLE line 1>" --tle-line2 "<TLE line 2>" --spacecraft-name ISS
```

### Flags

| Flag | Description |
|---|---|
| `--spacecraft NAME` | Resolve + fetch the latest TLE via space-track.org. Requires `SPACETRACK_USER`/`SPACETRACK_PASS` in `.env` (see `.env.example`). Mutually exclusive with the explicit TLE flags below. |
| `--tle-line1` / `--tle-line2` / `--spacecraft-name` | Supply a TLE directly — no space-track.org credentials needed. All three must be given together. |
| `--station` (required) | Ground station catalogue name (e.g. `Madrid`, `Kiruna`) or `lat, lon[, elev_m]`. |
| `--start` | ISO 8601 UTC start time. Defaults to now. |
| `--end` | ISO 8601 UTC end time. Provide either `--end` or `--duration-hours`. |
| `--duration-hours` | Hours to propagate from `--start`. Default 24. |
| `--format` | `compact` (default, 5-column, Discord-friendly) or `full` (8-column, adds AOS/LOS at 5° elevation and azimuth at max elevation). |

### Examples

Fetch TLE by name (needs space-track.org credentials):

```bash
uv run skills/ops-orbit-propagator/scripts/propagate_orbits.py \
  --spacecraft ISS --station Kiruna --duration-hours 72
```

Fully offline with an explicit TLE (no credentials needed):

```bash
uv run skills/ops-orbit-propagator/scripts/propagate_orbits.py \
  --tle-line1 "1 25544U 98067A   26221.52510417  .00016717  00000-0  10270-3 0  9994" \
  --tle-line2 "2 25544  51.6400 208.9163 0006317  69.9862 290.2226 15.50633158000000" \
  --spacecraft-name ISS --station "Madrid" --format full
```

Output is printed to stdout as a plain text table; errors (unresolvable station, bad time range, missing credentials) go to stderr with a non-zero exit code.

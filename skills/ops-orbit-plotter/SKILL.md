---
name: ops-orbit-plotter
description: Generate polar azimuth/elevation pass plots and/or ground-track maps (PNG) for a satellite over a ground station, given TLE data or a spacecraft name. Use when the user asks to plot, chart, visualize, or "show me" a satellite's pass geometry, visibility window, or ground track/trajectory.
compatibility:
  python: ">=3.10"
  package: none — fully self-contained; dependencies are declared inline (PEP 723) and installed automatically by `uv run`
  credentials: SPACETRACK_USER / SPACETRACK_PASS in .env — required only for --spacecraft, which invokes ops-tle-fetcher as a subprocess; not needed for explicit TLE input, and not read by this script directly
metadata:
  version: "0.0.1"
  dependencies:
    - skyfield
    - matplotlib
    - numpy
    - python-dotenv
    - cartopy               # optional, not declared in the script's PEP 723 block — ground_track plots fall back to a plain lat/lon scatter if not installed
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
    - name: plot_type
      type: string
      required: false
      default: polar
      enum: [polar, ground_track, both]
      description: polar draws an az/el radar-style chart per pass; ground_track draws a world map with the satellite's lat/lon trajectory; both generates both PNGs.
    - name: start
      type: string (ISO 8601)
      required: false
      default: current UTC time
      description: Plot window start time.
    - name: end
      type: string (ISO 8601)
      required: false
      description: Plot window end time. Provide either end or duration_hours.
    - name: duration_hours
      type: number
      required: false
      default: 24
      description: Hours to plot from start.
---

# Orbit Plotter

Generates polar az/el pass plots and ground-track maps directly via Skyfield/Matplotlib, entirely locally — no HTTP API server or external agent framework required. Use this for quick, local plot generation from any agent working in this repo.

`--station` resolves against the shared ground station catalogue by invoking `ops-ground-stations-catalogue`'s script as a subprocess. Use that skill to list what's available, look up a station's coordinates, or add a new one — anything added there is immediately usable here by name, no restart needed.

`--spacecraft` resolves and fetches a TLE by invoking `ops-tle-fetcher`'s script as a subprocess — this script has no space-track.org credentials or network logic of its own; that surface lives entirely in `ops-tle-fetcher`.

Generated PNGs are written to `OUTPUT_DIR` (default `output/` at the repo root, configurable via `.env`). The script prints the saved file path(s) to stdout.

## Usage

Run from the repo root:

```bash
uv run skills/ops-orbit-plotter/scripts/plot_orbits.py \
  --station Madrid --duration-hours 48 --plot-type both \
  --tle-line1 "<TLE line 1>" --tle-line2 "<TLE line 2>" --spacecraft-name ISS
```

### Flags

| Flag | Description |
|---|---|
| `--spacecraft NAME` | Resolve + fetch the latest TLE via space-track.org. Requires `SPACETRACK_USER`/`SPACETRACK_PASS` in `.env` (see `.env.example`). Mutually exclusive with the explicit TLE flags below. |
| `--tle-line1` / `--tle-line2` / `--spacecraft-name` | Supply a TLE directly — no space-track.org credentials needed. All three must be given together. |
| `--station` (required) | Ground station catalogue name (e.g. `Madrid`, `Kiruna`) or `lat, lon[, elev_m]`. |
| `--plot-type` | `polar` (default, az/el radar chart per pass), `ground_track` (world map with lat/lon trajectory), or `both`. |
| `--start` | ISO 8601 UTC start time. Defaults to now. |
| `--end` | ISO 8601 UTC end time. Provide either `--end` or `--duration-hours`. |
| `--duration-hours` | Hours to plot from `--start`. Default 24. |

### Examples

Fetch TLE by name (needs space-track.org credentials):

```bash
uv run skills/ops-orbit-plotter/scripts/plot_orbits.py \
  --spacecraft ISS --station Kiruna --duration-hours 72 --plot-type polar
```

Fully offline with an explicit TLE (no credentials needed):

```bash
uv run skills/ops-orbit-plotter/scripts/plot_orbits.py \
  --tle-line1 "1 25544U 98067A   26221.52510417  .00016717  00000-0  10270-3 0  9994" \
  --tle-line2 "2 25544  51.6400 208.9163 0006317  69.9862 290.2226 15.50633158000000" \
  --spacecraft-name ISS --station "Madrid" --plot-type ground_track
```

Both plot types in one run:

```bash
uv run skills/ops-orbit-plotter/scripts/plot_orbits.py \
  --spacecraft ISS --station Madrid --duration-hours 12 --plot-type both
```

Output is printed to stdout as a bullet list of saved PNG paths; errors (unresolvable station, bad time range, missing credentials) go to stderr with a non-zero exit code.

### Chaining with `ops-tle-fetcher`

```bash
uv run skills/ops-tle-fetcher/scripts/fetch_tle.py --spacecraft ISS > /tmp/iss_tle.json
uv run skills/ops-orbit-plotter/scripts/plot_orbits.py \
  --tle-line1 "$(jq -r .tle_line1 /tmp/iss_tle.json)" \
  --tle-line2 "$(jq -r .tle_line2 /tmp/iss_tle.json)" \
  --spacecraft-name ISS --station Madrid --plot-type both
```

`ops-orbit-plotter` also supports `--spacecraft ISS` directly (it invokes `fetch_tle.py` as a subprocess internally), so chaining is only needed when you want the TLE as a separate artifact.

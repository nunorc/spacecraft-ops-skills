---
name: ops-tle-fetcher
description: Fetch the latest TLE (Two-Line Element set) for a spacecraft from space-track.org by name, with fuzzy alias resolution via the built-in spacecraft catalogue. Use when the user asks for a satellite's current orbital elements/TLE, or needs TLE input for another tool such as ops-orbit-propagator.
compatibility:
  python: ">=3.10"
  package: none — fully self-contained; dependencies are declared inline (PEP 723) and installed automatically by `uv run`
  credentials: SPACETRACK_USER / SPACETRACK_PASS required in .env — this skill always needs live space-track.org access (no offline mode)
metadata:
  version: "0.0.1"
  dependencies:
    - requests
    - python-dotenv
  inputs:
    - name: spacecraft
      type: string
      required: true
      description: Full or partial spacecraft name or alias, e.g. 'ISS', 'Sentinel-6', 'PRETTY', 'GOES-18'. Resolved via the built-in catalogue when known, else used as a raw fuzzy space-track.org OBJECT_NAME search term.
---

# TLE Fetcher

Fetches the latest TLE (Two-Line Element set) for a spacecraft from space-track.org. Spacecraft name/alias resolution is delegated to `ops-spacecraft-catalogue` (invoked as a subprocess); if that lookup doesn't resolve, the raw name is used as a fuzzy space-track.org `OBJECT_NAME` search term instead. Use this for quick, local TLE lookups from any agent working in this repo. The output feeds directly into `ops-orbit-propagator`'s `--tle-line1`/`--tle-line2`/`--spacecraft-name` flags (and into `ops-orbit-propagator`/`ops-orbit-plotter`'s `--spacecraft` flag, which invokes this script the same way). Unlike `ops-orbit-propagator`, this skill has no offline mode — it always calls space-track.org and requires `SPACETRACK_USER`/`SPACETRACK_PASS` in `.env`.

## Usage

Run from the repo root:

```bash
uv run skills/ops-tle-fetcher/scripts/fetch_tle.py --spacecraft ISS
```

### Flags

| Flag | Description |
|---|---|
| `--spacecraft NAME` (required) | Full or partial spacecraft name or alias, e.g. `ISS`, `Sentinel-6`, `PRETTY`, `GOES-18`. |

### Example

```bash
uv run skills/ops-tle-fetcher/scripts/fetch_tle.py --spacecraft ISS
```

On success, prints a JSON object to stdout with `object_name`, `norad_id`, `epoch`, `tle_line1`, `tle_line2`. On failure (unresolvable spacecraft, missing/invalid credentials, space-track.org errors), prints an error message to stderr and exits non-zero.

### Chaining with `ops-orbit-propagator`

```bash
uv run skills/ops-tle-fetcher/scripts/fetch_tle.py --spacecraft ISS > /tmp/iss_tle.json
uv run skills/ops-orbit-propagator/scripts/propagate_orbits.py \
  --tle-line1 "$(jq -r .tle_line1 /tmp/iss_tle.json)" \
  --tle-line2 "$(jq -r .tle_line2 /tmp/iss_tle.json)" \
  --spacecraft-name ISS --station Madrid
```

`ops-orbit-propagator` also supports `--spacecraft ISS` directly (it invokes `fetch_tle.py` as a subprocess internally), so chaining is only needed when you want the TLE as a separate artifact.

---
name: ops-ground-stations-catalogue
description: Look up a ground station by name or alias (returning latitude, longitude, elevation, and known aliases), list all known stations, or add a new station to the shared catalogue. Use when the user asks about a ground station's coordinates, wants to see what stations are available, or wants to register a new ground station for later use (e.g. by ops-orbit-propagator).
compatibility:
  python: ">=3.10"
  package: none — fully self-contained; dependencies are declared inline (PEP 723) and installed automatically by `uv run`
  credentials: none — this is a purely local, file-backed catalogue with no external service calls
metadata:
  version: "0.0.1"
  dependencies: []   # ground_stations.py uses only the stdlib (json, re, dataclasses)
  inputs:
    - name: command
      type: string
      required: true
      enum: [lookup, list, add]
      description: Subcommand to run.
    - name: identifier
      type: string
      required: false
      description: (lookup only) Station name, alias (e.g. 'Kiruna', 'ksc'), or 'lat, lon[, elev_m]'.
    - name: verbose
      type: boolean
      required: false
      default: false
      description: (list only) Print full JSON details (lat/lon/elev/aliases) instead of just names.
    - name: name
      type: string
      required: false
      description: (add only) The new station's name.
    - name: lat
      type: number
      required: false
      description: (add only) Latitude in degrees north (-90 to 90).
    - name: lon
      type: number
      required: false
      description: (add only) Longitude in degrees east (-180 to 180).
    - name: elev_m
      type: number
      required: false
      default: 0
      description: (add only) Elevation in meters above sea level.
    - name: alias
      type: array of string
      required: false
      description: (add only) Alternate name(s) for the station. Repeat the flag for multiple aliases.
---

# Ground Stations

Manages the shared ground station catalogue used across this repo — the same catalogue `ops-orbit-propagator`'s `--station` flag resolves against. The catalogue has two layers:

- **Built-in stations** — bootstrapped at import time from the committed seed file `skills/ops-ground-stations-catalogue/data/ground_stations_catalogue.json` (ESAC, ESOC, ESRIN, Kiruna, Maspalomas, Cebreros, New Norcia, Malargue, Goldstone, Canberra DSS, Madrid DSS, Kourou, Cape Canaveral SFS, Vandenberg SFB, TU Graz — plus their aliases, e.g. `ksc`→Cape Canaveral SFS, `dss14`→Goldstone). These can never be overwritten or removed by `add`; change them only by editing that seed file in a PR.
- **Added stations** — anything registered with `add` is persisted to `skills/ops-ground-stations-catalogue/data/custom_ground_stations.json` (gitignored, machine-local), so it's immediately visible to any later `ops-orbit-propagator` invocation and future runs of this script — no restart needed.

All catalogue data lives inside this skill's own `data/` directory — nothing is stored elsewhere in the repo.

`add` rejects a name or alias that already exists in either layer, so built-ins are always safe from collision.

## Instructions

1. Determine which operation is needed: `lookup` (resolve a station's coordinates/aliases), `list` (enumerate known stations), or `add` (register a new station). If that isn't clear from the request, ask the user.
2. Validate the required parameters for that operation before calling the script — do not guess or invent values:
   - `lookup`: an `identifier` (station name, alias, or `lat, lon[, elev_m]`) must be explicitly provided. If it's missing or ambiguous, ask the user which station they mean.
   - `add`: `name`, `lat`, and `lon` must all be explicitly provided, with `lat` in `[-90, 90]` and `lon` in `[-180, 180]`. If any is missing, ask the user for it.
   - `list`: no required parameters.
3. Locate the runner script at `scripts/manage_ground_stations.py`, relative to this file.
4. Call the script via the terminal interface, from the repo root:
   - `uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py lookup "{identifier}"`
   - `uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py list [--verbose]`
   - `uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py add --name "{name}" --lat {lat} --lon {lon} [--elev-m {elev_m}] [--alias {alias} ...]`
5. Parse the structured JSON the script prints to stdout (or the plain newline-separated station names for `list` without `--verbose`). A non-zero exit code means the identifier couldn't be resolved, the coordinates were out of range, or the name/alias collided with an existing entry — read the stderr message and relay it to the user rather than retrying blindly.
6. Format the resulting station name, latitude, longitude, elevation, and aliases into a clean markdown table (or a short summary for a single station) before presenting it to the user.

## Usage

Run from the repo root:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py <command> [args]
```

### Commands

| Command | Description |
|---|---|
| `lookup <identifier>` | Resolve a station by name, alias, or `lat, lon[, elev_m]` and print its details as JSON. |
| `list [--verbose]` | Print all known station names, one per line. With `--verbose`, print full JSON details for each. |
| `add --name --lat --lon [--elev-m] [--alias ... repeatable]` | Add a new station to the catalogue and persist it. Prints the new station as JSON on success. |

Errors (unresolvable identifier, out-of-range coordinates, name/alias collisions) go to stderr with a non-zero exit code.

### Examples

Look up a built-in station by name:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py lookup Kiruna
```
```json
{
  "name": "Kiruna",
  "lat": 67.86,
  "lon": 20.97,
  "elev_m": 400.0,
  "aliases": []
}
```

Look up a station by one of its aliases — resolves to the same station as the canonical name:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py lookup ksc
```
```json
{
  "name": "Cape Canaveral SFS",
  "lat": 28.4889,
  "lon": -80.5778,
  "elev_m": 3.0,
  "aliases": ["kennedy", "ksc"]
}
```

Look up raw coordinates instead of a catalogue name:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py lookup "40.4N, 3.7W, 660"
```

List just the names of every known station (built-in + added):

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py list
```

List full details (lat/lon/elev/aliases) for every known station:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py list --verbose
```

Add a new station with two aliases:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py add \
  --name "My Backyard Station" --lat 52.5 --lon 13.4 --elev-m 34 \
  --alias MBS --alias home
```

Add a station with no aliases and default (sea-level) elevation:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py add \
  --name "Pop-up Site" --lat -12.05 --lon -77.05
```

Adding a name that already exists (built-in or previously added) fails loudly instead of silently overwriting:

```bash
uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py add \
  --name Kiruna --lat 0 --lon 0
# ERROR: A ground station named 'Kiruna' already exists.  (exit code 1)
```

### Chaining with `ops-orbit-propagator`

Once added, the new station is usable immediately by name in `--station`:

```bash
uv run skills/ops-orbit-propagator/scripts/propagate_orbits.py \
  --spacecraft ISS --station "My Backyard Station" --duration-hours 48
```

No code changes or restarts are needed — `ops-orbit-propagator`/`ops-orbit-plotter` resolve `--station` by invoking this skill's script directly (as a subprocess) and parsing its JSON output, so anything `add`ed here is immediately visible to them.

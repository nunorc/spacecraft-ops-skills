---
name: ops-spacecraft-catalogue
description: Look up a spacecraft by name or alias (returning its official space-track.org OBJECT_NAME, NORAD ID, description, and known aliases), list all known spacecraft, or add a new spacecraft to the shared catalogue. Use when the user asks about a spacecraft's NORAD ID or official designation, wants to see what spacecraft are available, or wants to register a new spacecraft for later use (e.g. by fetch_tle / ops-orbit-propagator).
compatibility:
  python: ">=3.10"
  package: none — fully self-contained; dependencies are declared inline (PEP 723) and installed automatically by `uv run`
  credentials: none — this is a purely local, file-backed catalogue with no external service calls
metadata:
  version: "0.0.1"
  dependencies: []   # spacecraft_catalogue.py uses only the stdlib (json, dataclasses)
  inputs:
    - name: command
      type: string
      required: true
      enum: [lookup, list, add]
      description: Subcommand to run.
    - name: identifier
      type: string
      required: false
      description: (lookup only) Spacecraft name or alias, e.g. 'ISS', 'Sentinel-2A', 's2a', 'PRETTY'.
    - name: verbose
      type: boolean
      required: false
      default: false
      description: (list only) Print full JSON details (norad_id/description/aliases) instead of just names.
    - name: name
      type: string
      required: false
      description: (add only) The new spacecraft's official space-track.org OBJECT_NAME.
    - name: norad_id
      type: number
      required: false
      description: (add only) NORAD catalog number (positive integer).
    - name: description
      type: string
      required: false
      default: ""
      description: (add only) Optional short description.
    - name: alias
      type: array of string
      required: false
      description: (add only) Alternate name(s) for the spacecraft. Repeat the flag for multiple aliases.
---

# Spacecraft

Manages the shared spacecraft catalogue used across this repo — the same catalogue `fetch_tle` and `ops-orbit-propagator` resolve a spacecraft's official name against. The catalogue has two layers:

- **Built-in spacecraft** — bootstrapped at import time from the committed seed file `skills/ops-spacecraft-catalogue/data/spacecraft_catalogue.json` (ISS, the ESA Sentinel-1/2/3/5P/6 series, Swarm-A/B/C, Aeolus, CryoSat-2, EarthCARE, OPS-SAT PRETTY — plus their aliases, e.g. `s2a`→SENTINEL-2A, `pretty`→OPS-SAT PRETTY, `cryosat`→CRYOSAT 2). These can never be overwritten or removed by `add`; change them only by editing that seed file in a PR.
- **Added spacecraft** — anything registered with `add` is persisted to `skills/ops-spacecraft-catalogue/data/custom_spacecraft.json` (gitignored, machine-local), so it's immediately visible to any later `fetch_tle`/`ops-orbit-propagator` invocation and future runs of this script — no restart needed.

All catalogue data lives inside this skill's own `data/` directory — nothing is stored elsewhere in the repo.

`add` rejects a name or alias that already exists in either layer, so built-ins are always safe from collision.

Unlike `ops-ground-stations-catalogue`'s `lookup`, a spacecraft `lookup` miss is reported as a plain "not found" result rather than treating an unresolved identifier as an error condition in the underlying catalogue — the CLI script still exits non-zero in that case, so scripted callers can detect it the same way.

## Instructions

1. Determine which operation is needed: `lookup` (resolve a spacecraft's NORAD ID/official name/aliases), `list` (enumerate known spacecraft), or `add` (register a new spacecraft). If that isn't clear from the request, ask the user.
2. Validate the required parameters for that operation before calling the script — do not guess or invent values:
   - `lookup`: an `identifier` (spacecraft name or alias) must be explicitly provided. If it's missing or ambiguous, ask the user which spacecraft they mean.
   - `add`: `name` and `norad_id` must both be explicitly provided, with `norad_id` a positive integer. If either is missing, ask the user for it.
   - `list`: no required parameters.
3. Locate the runner script at `scripts/manage_spacecraft.py`, relative to this file.
4. Call the script via the terminal interface, from the repo root:
   - `uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py lookup "{identifier}"`
   - `uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py list [--verbose]`
   - `uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py add --name "{name}" --norad-id {norad_id} [--description "{description}"] [--alias {alias} ...]`
5. Parse the structured JSON the script prints to stdout (or the plain newline-separated spacecraft names for `list` without `--verbose`). A non-zero exit code means the identifier couldn't be resolved, the NORAD ID was invalid, or the name/alias collided with an existing entry — read the stderr message and relay it to the user rather than retrying blindly.
6. Format the resulting spacecraft name, NORAD ID, description, and aliases into a clean markdown table (or a short summary for a single spacecraft) before presenting it to the user. When chaining into `fetch_tle`, use the resolved official `name`, not the identifier the user typed.

## Usage

Run from the repo root:

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py <command> [args]
```

### Commands

| Command | Description |
|---|---|
| `lookup <identifier>` | Resolve a spacecraft by name or alias and print its details as JSON. |
| `list [--verbose]` | Print all known spacecraft names, one per line. With `--verbose`, print full JSON details for each. |
| `add --name --norad-id [--description] [--alias ... repeatable]` | Add a new spacecraft to the catalogue and persist it. Prints the new spacecraft as JSON on success. |

Errors (unresolvable identifier, invalid NORAD ID, name/alias collisions) go to stderr with a non-zero exit code.

### Examples

Look up a built-in spacecraft by name:

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py lookup "SENTINEL-2A"
```
```json
{
  "name": "SENTINEL-2A",
  "norad_id": 40697,
  "description": "ESA optical multispectral",
  "aliases": ["s2a"]
}
```

Look up a spacecraft by one of its aliases — resolves to the same spacecraft as the canonical name:

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py lookup pretty
```
```json
{
  "name": "OPS-SAT PRETTY",
  "norad_id": 58023,
  "description": "ESA passive reflectometry & dosimetry",
  "aliases": ["ops-sat-pretty", "pretty"]
}
```

List just the names of every known spacecraft (built-in + added):

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py list
```

List full details (norad_id/description/aliases) for every known spacecraft:

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py list --verbose
```

Add a new spacecraft with two aliases:

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py add \
  --name "NOAA 19" --norad-id 33591 --description "NOAA polar weather satellite" \
  --alias noaa19 --alias n19
```

Add a spacecraft with no aliases and no description:

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py add \
  --name "CUSTOM-SAT 1" --norad-id 99999
```

Adding a name that already exists (built-in or previously added) fails loudly instead of silently overwriting:

```bash
uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py add \
  --name "ISS (ZARYA)" --norad-id 1
# ERROR: A spacecraft named 'ISS (ZARYA)' already exists.  (exit code 1)
```

### Chaining with `fetch_tle` / `ops-orbit-propagator`

Once added, the new spacecraft is usable immediately by name in `fetch_tle` and `ops-orbit-propagator`'s `--spacecraft` flag:

```bash
uv run skills/ops-orbit-propagator/scripts/propagate_orbits.py \
  --spacecraft "NOAA 19" --station Kiruna --duration-hours 48
```

No code changes or restarts are needed — `fetch_tle` and `ops-orbit-propagator` resolve a spacecraft name by invoking this skill's script directly (as a subprocess) and parsing its JSON output, so anything `add`ed here is immediately visible to them.

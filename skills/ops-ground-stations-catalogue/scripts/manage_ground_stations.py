#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Self-contained CLI for the shared ground station catalogue.

Owns the two-layer catalogue logic itself (committed seed JSON + a
gitignored local JSON for additions) — no external package dependency.
Other skills resolve ground stations by invoking this script as a
subprocess and parsing its JSON stdout.

Run with:
    uv run skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py <command> [args]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path

__version__ = "0.0.1"

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
GROUND_STATIONS_SEED_FILE = _DATA_DIR / "ground_stations_catalogue.json"
GROUND_STATIONS_FILE = _DATA_DIR / "custom_ground_stations.json"


@dataclass
class GroundStation:
    name: str
    lat: float   # degrees north
    lon: float   # degrees east
    elev_m: float = 0.0
    aliases: tuple[str, ...] = ()

    def __str__(self) -> str:
        return f"{self.name} ({self.lat:.4f}°N, {self.lon:.4f}°E, {self.elev_m:.0f}m)"


def _normalise(s: str) -> str:
    return s.strip().lower()


def _load_seed_catalogue() -> tuple[dict[str, GroundStation], dict[str, str]]:
    """Bootstrap the built-in catalogue and aliases from GROUND_STATIONS_SEED_FILE."""
    entries = json.loads(GROUND_STATIONS_SEED_FILE.read_text())

    catalogue: dict[str, GroundStation] = {}
    aliases: dict[str, str] = {}
    for entry in entries:
        key = _normalise(entry["name"])
        catalogue[key] = GroundStation(
            name=entry["name"],
            lat=entry["lat"],
            lon=entry["lon"],
            elev_m=entry.get("elev_m", 0.0),
        )
        for alias in entry.get("aliases", []):
            aliases[_normalise(alias)] = key

    return catalogue, aliases


# Built-in station catalogue (bootstrapped from GROUND_STATIONS_SEED_FILE)
_CATALOGUE, _ALIASES = _load_seed_catalogue()

# Catalogue keys that ship with the seed file — add_ground_station may never
# overwrite one of these, only entries loaded from GROUND_STATIONS_FILE.
_BUILTIN_KEYS: frozenset[str] = frozenset(_CATALOGUE)


def _aliases_for(key: str) -> tuple[str, ...]:
    return tuple(sorted(alias for alias, target in _ALIASES.items() if target == key))


def _load_custom_stations() -> None:
    """Merge stations persisted in GROUND_STATIONS_FILE into the in-memory catalogue."""
    if not GROUND_STATIONS_FILE.exists():
        return

    try:
        entries = json.loads(GROUND_STATIONS_FILE.read_text())
        for entry in entries:
            key = _normalise(entry["name"])
            _CATALOGUE[key] = GroundStation(
                name=entry["name"],
                lat=entry["lat"],
                lon=entry["lon"],
                elev_m=entry.get("elev_m", 0.0),
            )
            for alias in entry.get("aliases", []):
                _ALIASES[_normalise(alias)] = key
    except (json.JSONDecodeError, OSError, KeyError, TypeError) as exc:
        print(f"WARNING: ignoring unreadable {GROUND_STATIONS_FILE}: {exc}", file=sys.stderr)


_load_custom_stations()


def _save_custom_stations() -> None:
    """Rewrite GROUND_STATIONS_FILE with every catalogue entry that isn't built in."""
    entries = [
        {
            "name": station.name,
            "lat": station.lat,
            "lon": station.lon,
            "elev_m": station.elev_m,
            "aliases": list(_aliases_for(key)),
        }
        for key, station in _CATALOGUE.items()
        if key not in _BUILTIN_KEYS
    ]
    tmp_path = GROUND_STATIONS_FILE.with_name(GROUND_STATIONS_FILE.name + ".tmp")
    tmp_path.write_text(json.dumps(entries, indent=2))
    tmp_path.replace(GROUND_STATIONS_FILE)


def _find_by_name(name: str) -> tuple[str, GroundStation] | None:
    key = _normalise(name)
    if not key:
        return None

    # Exact match
    if key in _CATALOGUE:
        return key, _CATALOGUE[key]

    # Alias match
    if key in _ALIASES:
        canonical = _ALIASES[key]
        return canonical, _CATALOGUE[canonical]

    # Substring match (return first hit)
    for k, station in _CATALOGUE.items():
        if key in k or k in key:
            return k, station

    return None


def _parse_coords(text: str) -> GroundStation | None:
    """Parse 'lat, lon' or 'lat, lon, elev_m' from a free text string."""
    # Accept optional degree symbols and N/S/E/W suffixes (with or without
    # a space before the letter, e.g. both "3.7 W" and "3.7W")
    pattern = re.compile(
        r"([+-]?\d+(?:\.\d+)?)\s*[°]?\s*([NSns])?\s*[,\s]+"
        r"([+-]?\d+(?:\.\d+)?)\s*[°]?\s*([EWew])?"
        r"(?:\s*[,\s]+([+-]?\d+(?:\.\d+)?))?"
    )
    m = pattern.search(text)
    if not m:
        return None

    lat = float(m.group(1))
    lat_dir = m.group(2)
    lon = float(m.group(3))
    lon_dir = m.group(4)
    elev = float(m.group(5)) if m.group(5) else 0.0

    # Handle S/W as negative
    if lat_dir and lat_dir.upper() == "S":
        lat = -abs(lat)
    if lon_dir and lon_dir.upper() == "W":
        lon = -abs(lon)

    return GroundStation(
        name=f"Custom ({lat:.4f}°, {lon:.4f}°)",
        lat=lat,
        lon=lon,
        elev_m=elev,
    )


def resolve_ground_station(identifier: str) -> GroundStation:
    """
    Resolve a ground station from a name or coordinate string.

    Tries name lookup first; if no match, attempts to parse coordinates.
    Raises ValueError if neither succeeds.
    """
    match = _find_by_name(identifier)
    if match:
        key, station = match
        aliases = _aliases_for(key)
        return replace(station, aliases=aliases) if aliases else station

    station = _parse_coords(identifier)
    if station:
        return station

    known = ", ".join(sorted({s.name for s in _CATALOGUE.values()}))
    raise ValueError(
        f"Cannot resolve ground station '{identifier}'. "
        f"Known stations: {known}. "
        f"You can also provide coordinates as 'lat, lon' or 'lat, lon, elev_m'."
    )


def list_known_stations() -> list[str]:
    """Return a sorted list of known station names."""
    return sorted({s.name for s in _CATALOGUE.values()})


def add_ground_station(
    name: str,
    lat: float,
    lon: float,
    elev_m: float = 0.0,
    aliases: list[str] | None = None,
) -> GroundStation:
    """
    Add a new ground station to the catalogue and persist it to
    GROUND_STATIONS_FILE so it's available to later processes (other skill
    invocations, etc.) via the same resolve_ground_station/list_known_stations
    functions.

    Raises ValueError if lat/lon are out of range, or if the name or any
    alias collides with an existing catalogue entry or alias (built-in or
    previously added) — built-in stations can never be overwritten.
    """
    if not -90.0 <= lat <= 90.0:
        raise ValueError(f"Invalid latitude {lat}: must be between -90 and 90.")
    if not -180.0 <= lon <= 180.0:
        raise ValueError(f"Invalid longitude {lon}: must be between -180 and 180.")

    key = _normalise(name)
    norm_aliases = [_normalise(a) for a in (aliases or []) if a.strip()]

    if key in _CATALOGUE:
        raise ValueError(f"A ground station named '{name}' already exists.")
    if key in _ALIASES:
        raise ValueError(
            f"'{name}' collides with an existing alias for '{_CATALOGUE[_ALIASES[key]].name}'."
        )
    for alias in norm_aliases:
        if alias in _CATALOGUE or alias in _ALIASES:
            raise ValueError(f"Alias '{alias}' collides with an existing station or alias.")

    _CATALOGUE[key] = GroundStation(name=name, lat=lat, lon=lon, elev_m=elev_m)
    for alias in norm_aliases:
        _ALIASES[alias] = key

    _save_custom_stations()
    return replace(_CATALOGUE[key], aliases=tuple(sorted(norm_aliases)))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _station_dict(gs: GroundStation) -> dict:
    return {
        "name": gs.name,
        "lat": gs.lat,
        "lon": gs.lon,
        "elev_m": gs.elev_m,
        "aliases": list(gs.aliases),
    }


def _cmd_lookup(args: argparse.Namespace) -> None:
    try:
        gs = resolve_ground_station(args.identifier)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(_station_dict(gs), indent=2))


def _cmd_list(args: argparse.Namespace) -> None:
    names = list_known_stations()
    if not args.verbose:
        for name in names:
            print(name)
        return

    print(json.dumps([_station_dict(resolve_ground_station(name)) for name in names], indent=2))


def _cmd_add(args: argparse.Namespace) -> None:
    try:
        gs = add_ground_station(
            args.name,
            args.lat,
            args.lon,
            elev_m=args.elev_m,
            aliases=args.alias or [],
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(_station_dict(gs), indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Look up, list, or add ground stations in the shared catalogue.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    lookup_p = subparsers.add_parser(
        "lookup", help="Resolve a station by name, alias, or coordinates."
    )
    lookup_p.add_argument(
        "identifier",
        help="Station name/alias (e.g. 'Kiruna') or coordinates as 'lat, lon[, elev_m]'.",
    )
    lookup_p.set_defaults(func=_cmd_lookup)

    list_p = subparsers.add_parser("list", help="List all known stations.")
    list_p.add_argument(
        "--verbose",
        action="store_true",
        help="Print full details as JSON instead of just names.",
    )
    list_p.set_defaults(func=_cmd_list)

    add_p = subparsers.add_parser("add", help="Add a new station to the catalogue.")
    add_p.add_argument("--name", required=True, help="Station name, e.g. 'My Backyard Station'.")
    add_p.add_argument(
        "--lat", required=True, type=float, help="Latitude in degrees north (-90 to 90)."
    )
    add_p.add_argument(
        "--lon", required=True, type=float, help="Longitude in degrees east (-180 to 180)."
    )
    add_p.add_argument(
        "--elev-m", type=float, default=0.0, dest="elev_m", help="Elevation in meters. Default 0."
    )
    add_p.add_argument(
        "--alias",
        action="append",
        help="Alternate name for the station. Repeatable, e.g. --alias MBS --alias home.",
    )
    add_p.set_defaults(func=_cmd_add)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

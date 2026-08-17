#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Self-contained CLI for the shared spacecraft catalogue.

Owns the two-layer catalogue logic itself (committed seed JSON + a
gitignored local JSON for additions) — no external package dependency.
Other skills resolve spacecraft by invoking this script as a subprocess
and parsing its JSON stdout.

Run with:
    uv run skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py <command> [args]
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

__version__ = "0.0.1"

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SPACECRAFT_SEED_FILE = _DATA_DIR / "spacecraft_catalogue.json"
SPACECRAFT_FILE = _DATA_DIR / "custom_spacecraft.json"


@dataclass
class Spacecraft:
    name: str        # official space-track.org OBJECT_NAME (or prefix)
    norad_id: int    # NORAD catalog number (for reference / disambiguation)
    description: str = ""
    aliases: tuple[str, ...] = ()

    def __str__(self) -> str:
        return f"{self.name} (NORAD {self.norad_id})"


def _normalise(s: str) -> str:
    return s.strip().lower()


def _load_seed_catalogue() -> tuple[dict[str, Spacecraft], dict[str, str]]:
    """Bootstrap the built-in catalogue and aliases from SPACECRAFT_SEED_FILE."""
    entries = json.loads(SPACECRAFT_SEED_FILE.read_text())

    catalogue: dict[str, Spacecraft] = {}
    aliases: dict[str, str] = {}
    for entry in entries:
        key = _normalise(entry["name"])
        catalogue[key] = Spacecraft(
            name=entry["name"],
            norad_id=entry["norad_id"],
            description=entry.get("description", ""),
        )
        for alias in entry.get("aliases", []):
            aliases[_normalise(alias)] = key

    return catalogue, aliases


# ---------------------------------------------------------------------------
# Built-in spacecraft catalogue (bootstrapped from SPACECRAFT_SEED_FILE)
# ---------------------------------------------------------------------------
_CATALOGUE, _ALIASES = _load_seed_catalogue()

# Catalogue keys that ship with the seed file — add_spacecraft may never
# overwrite one of these, only entries loaded from SPACECRAFT_FILE.
_BUILTIN_KEYS: frozenset[str] = frozenset(_CATALOGUE)


def _aliases_for(key: str) -> tuple[str, ...]:
    return tuple(sorted(alias for alias, target in _ALIASES.items() if target == key))


def _load_custom_spacecraft() -> None:
    """Merge spacecraft persisted in SPACECRAFT_FILE into the in-memory catalogue."""
    if not SPACECRAFT_FILE.exists():
        return

    try:
        entries = json.loads(SPACECRAFT_FILE.read_text())
        for entry in entries:
            key = _normalise(entry["name"])
            _CATALOGUE[key] = Spacecraft(
                name=entry["name"],
                norad_id=entry["norad_id"],
                description=entry.get("description", ""),
            )
            for alias in entry.get("aliases", []):
                _ALIASES[_normalise(alias)] = key
    except (json.JSONDecodeError, OSError, KeyError, TypeError) as exc:
        print(f"WARNING: ignoring unreadable {SPACECRAFT_FILE}: {exc}", file=sys.stderr)


_load_custom_spacecraft()


def _save_custom_spacecraft() -> None:
    """Rewrite SPACECRAFT_FILE with every catalogue entry that isn't built in."""
    entries = [
        {
            "name": sc.name,
            "norad_id": sc.norad_id,
            "description": sc.description,
            "aliases": list(_aliases_for(key)),
        }
        for key, sc in _CATALOGUE.items()
        if key not in _BUILTIN_KEYS
    ]
    tmp_path = SPACECRAFT_FILE.with_name(SPACECRAFT_FILE.name + ".tmp")
    tmp_path.write_text(json.dumps(entries, indent=2))
    tmp_path.replace(SPACECRAFT_FILE)


def resolve_spacecraft(name: str) -> Spacecraft | None:
    """
    Look up a spacecraft by alias or partial name.
    Returns the Spacecraft dataclass, or None if not found.
    The caller should use the returned .name as the fetch_tle argument.
    """
    key = _normalise(name)
    if not key:
        return None

    # Exact key match
    if key in _CATALOGUE:
        aliases = _aliases_for(key)
        return replace(_CATALOGUE[key], aliases=aliases) if aliases else _CATALOGUE[key]

    # Alias match
    if key in _ALIASES:
        canonical = _ALIASES[key]
        aliases = _aliases_for(canonical)
        return replace(_CATALOGUE[canonical], aliases=aliases) if aliases else _CATALOGUE[canonical]

    # Substring match (catalogue key contains the query or vice versa)
    for k, sc in _CATALOGUE.items():
        if key in k or k in key:
            aliases = _aliases_for(k)
            return replace(sc, aliases=aliases) if aliases else sc

    # Substring match against official name
    for k, sc in _CATALOGUE.items():
        if key in sc.name.lower():
            aliases = _aliases_for(k)
            return replace(sc, aliases=aliases) if aliases else sc

    return None


def list_known_spacecraft() -> list[str]:
    """Return a sorted list of known spacecraft display names."""
    seen: set[str] = set()
    result = []
    for sc in _CATALOGUE.values():
        if sc.name not in seen:
            seen.add(sc.name)
            result.append(f"{sc.name} — {sc.description}" if sc.description else sc.name)
    return sorted(result)


def list_known_spacecraft_objects() -> list[Spacecraft]:
    """Return a sorted (by name), deduped list of full Spacecraft objects with aliases attached."""
    seen: set[str] = set()
    result: list[Spacecraft] = []
    for key, sc in _CATALOGUE.items():
        if sc.name in seen:
            continue
        seen.add(sc.name)
        aliases = _aliases_for(key)
        result.append(replace(sc, aliases=aliases) if aliases else sc)
    return sorted(result, key=lambda sc: sc.name)


def add_spacecraft(
    name: str,
    norad_id: int,
    description: str = "",
    aliases: list[str] | None = None,
) -> Spacecraft:
    """
    Add a new spacecraft to the catalogue and persist it to SPACECRAFT_FILE
    so it's available to later processes (other skill invocations, etc.)
    via the same resolve_spacecraft/list_known_spacecraft functions.

    Raises ValueError if norad_id isn't a positive integer, or if the name
    or any alias collides with an existing catalogue entry or alias (built-in
    or previously added) — built-in spacecraft can never be overwritten.
    """
    if not isinstance(norad_id, int) or isinstance(norad_id, bool) or norad_id <= 0:
        raise ValueError(f"Invalid NORAD ID {norad_id}: must be a positive integer.")

    key = _normalise(name)
    norm_aliases = [_normalise(a) for a in (aliases or []) if a.strip()]

    if key in _CATALOGUE:
        raise ValueError(f"A spacecraft named '{name}' already exists.")
    if key in _ALIASES:
        raise ValueError(
            f"'{name}' collides with an existing alias for '{_CATALOGUE[_ALIASES[key]].name}'."
        )
    for alias in norm_aliases:
        if alias in _CATALOGUE or alias in _ALIASES:
            raise ValueError(f"Alias '{alias}' collides with an existing spacecraft or alias.")

    _CATALOGUE[key] = Spacecraft(name=name, norad_id=norad_id, description=description)
    for alias in norm_aliases:
        _ALIASES[alias] = key

    _save_custom_spacecraft()
    return replace(_CATALOGUE[key], aliases=tuple(sorted(norm_aliases)))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _spacecraft_dict(sc: Spacecraft) -> dict:
    return {
        "name": sc.name,
        "norad_id": sc.norad_id,
        "description": sc.description,
        "aliases": list(sc.aliases),
    }


def _cmd_lookup(args: argparse.Namespace) -> None:
    sc = resolve_spacecraft(args.identifier)
    if sc is None:
        known = ", ".join(s.name for s in list_known_spacecraft_objects())
        print(
            f"ERROR: Spacecraft '{args.identifier}' not found in catalogue. "
            f"Known spacecraft: {known}.",
            file=sys.stderr,
        )
        sys.exit(1)
    print(json.dumps(_spacecraft_dict(sc), indent=2))


def _cmd_list(args: argparse.Namespace) -> None:
    spacecraft = list_known_spacecraft_objects()
    if not args.verbose:
        for sc in spacecraft:
            print(sc.name)
        return

    print(json.dumps([_spacecraft_dict(sc) for sc in spacecraft], indent=2))


def _cmd_add(args: argparse.Namespace) -> None:
    try:
        sc = add_spacecraft(
            args.name,
            args.norad_id,
            description=args.description,
            aliases=args.alias or [],
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(_spacecraft_dict(sc), indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Look up, list, or add spacecraft in the shared catalogue.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    lookup_p = subparsers.add_parser("lookup", help="Resolve a spacecraft by name or alias.")
    lookup_p.add_argument(
        "identifier",
        help="Spacecraft name or alias (e.g. 'ISS', 'Sentinel-2A', 's2a', 'PRETTY').",
    )
    lookup_p.set_defaults(func=_cmd_lookup)

    list_p = subparsers.add_parser("list", help="List all known spacecraft.")
    list_p.add_argument(
        "--verbose",
        action="store_true",
        help="Print full details as JSON instead of just names.",
    )
    list_p.set_defaults(func=_cmd_list)

    add_p = subparsers.add_parser("add", help="Add a new spacecraft to the catalogue.")
    add_p.add_argument(
        "--name", required=True, help="Official space-track.org OBJECT_NAME, e.g. 'NOAA 19'."
    )
    add_p.add_argument(
        "--norad-id",
        required=True,
        type=int,
        dest="norad_id",
        help="NORAD catalog number (positive integer).",
    )
    add_p.add_argument("--description", default="", help="Optional short description.")
    add_p.add_argument(
        "--alias",
        action="append",
        help="Alternate name for the spacecraft. Repeatable, e.g. --alias noaa19 --alias n19.",
    )
    add_p.set_defaults(func=_cmd_add)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

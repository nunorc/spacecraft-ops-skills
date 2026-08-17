#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "skyfield",
#     "tabulate",
# ]
# ///
"""
Self-contained satellite pass propagator.

Resolves --station by invoking ops-ground-stations-catalogue's
manage_ground_stations.py as a subprocess, and (when --spacecraft is
given) fetches a TLE by invoking ops-tle-fetcher's fetch_tle.py as a
subprocess — rather than importing anything outside this file. Both
credentials and the space-track.org network call live entirely in
fetch_tle.py, not here.

Run with:
    uv run skills/ops-orbit-propagator/scripts/propagate_orbits.py [args]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple, Optional

from skyfield.api import EarthSatellite, load, wgs84
from tabulate import tabulate

__version__ = "0.0.1"

_SKILLS_DIR = Path(__file__).resolve().parents[2]
_MANAGE_GROUND_STATIONS = (
    _SKILLS_DIR / "ops-ground-stations-catalogue" / "scripts" / "manage_ground_stations.py"
)
_FETCH_TLE = _SKILLS_DIR / "ops-tle-fetcher" / "scripts" / "fetch_tle.py"


class GroundStation(NamedTuple):
    name: str
    lat: float
    lon: float
    elev_m: float

    def __str__(self) -> str:
        return f"{self.name} ({self.lat:.4f}°N, {self.lon:.4f}°E, {self.elev_m:.0f}m)"


def resolve_ground_station(identifier: str) -> GroundStation:
    """Resolve a ground station via the ops-ground-stations-catalogue skill."""
    proc = subprocess.run(
        ["uv", "run", str(_MANAGE_GROUND_STATIONS), "lookup", identifier],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise ValueError(
            proc.stderr.strip().removeprefix("ERROR: ")
            or f"Cannot resolve ground station '{identifier}'."
        )
    data = json.loads(proc.stdout)
    return GroundStation(data["name"], data["lat"], data["lon"], data.get("elev_m", 0.0))


def _fetch_tle_via_skill(spacecraft: str) -> tuple[str, str, str]:
    """Fetch a TLE via the ops-tle-fetcher skill. Returns (tle_line1, tle_line2, object_name)."""
    proc = subprocess.run(
        ["uv", "run", str(_FETCH_TLE), "--spacecraft", spacecraft],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        message = proc.stderr.strip().removeprefix("ERROR ").removeprefix("ERROR:").strip()
        raise RuntimeError(message or f"Could not fetch a TLE for '{spacecraft}'.")
    data = json.loads(proc.stdout)
    return data["tle_line1"], data["tle_line2"], data["object_name"]


# ---------------------------------------------------------------------------
# Pass propagation
# ---------------------------------------------------------------------------


def _parse_iso(text: str) -> datetime:
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fmt_time(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _fmt_date_short(dt: datetime) -> str:
    return dt.strftime("%b %d")


def _fmt_time_short(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def compute_passes(satellite: EarthSatellite, observer, t0, t1) -> list[dict]:
    times, events = satellite.find_events(observer, t0, t1, altitude_degrees=0.0)

    passes: list[dict] = []
    current: Optional[dict] = None
    difference = satellite - observer

    for t, event in zip(times, events):
        if event == 0:  # rise
            current = {"aos": t, "culmination": None, "los": None}
        elif event == 1 and current is not None:  # culminate
            current["culmination"] = t  # pylint: disable=unsupported-assignment-operation
        elif event == 2:  # set
            if current is not None:
                current["los"] = t
                passes.append(current)
                current = None

    for p in passes:
        if p["culmination"] is not None:
            alt, az, _ = difference.at(p["culmination"]).altaz()
            p["max_el"] = round(alt.degrees, 1)
            p["az"] = round(az.degrees, 1)
        else:
            p["max_el"] = None
            p["az"] = None

    return passes


def _find_nearest_5(target_t, candidates, window_s: float = 3600.0):
    best = None
    best_diff = None
    for c_t in candidates:
        diff = abs((c_t.tt - target_t.tt) * 86400.0)
        if diff <= window_s and (best_diff is None or diff < best_diff):
            best, best_diff = c_t, diff
    return best


def propagate(
    tle_line1: str,
    tle_line2: str,
    spacecraft_name: str,
    ground_station: str,
    start_time: Optional[str],
    end_time: Optional[str],
    duration_hours: Optional[float],
    compact: bool = True,
) -> str:
    dt_start = _parse_iso(start_time) if start_time else datetime.now(timezone.utc)
    if end_time:
        dt_end = _parse_iso(end_time)
    else:
        dt_end = dt_start + timedelta(hours=duration_hours if duration_hours is not None else 24.0)

    if dt_end <= dt_start:
        return "ERROR: end_time must be after start_time."

    try:
        gs = resolve_ground_station(ground_station)
    except ValueError as exc:
        return f"ERROR: {exc}"

    ts = load.timescale()
    satellite = EarthSatellite(tle_line1, tle_line2, spacecraft_name, ts)
    observer = wgs84.latlon(gs.lat, gs.lon, gs.elev_m)
    t0 = ts.from_datetime(dt_start)
    t1 = ts.from_datetime(dt_end)

    passes = compute_passes(satellite, observer, t0, t1)
    if not passes:
        return (
            f"No passes found for {spacecraft_name} over {gs.name} between "
            f"{dt_start:%Y-%m-%d %H:%M} and {dt_end:%Y-%m-%d %H:%M} UTC."
        )

    times_5, events_5 = satellite.find_events(observer, t0, t1, altitude_degrees=5.0)
    rises_5 = [t for t, e in zip(times_5, events_5) if e == 0]
    sets_5 = [t for t, e in zip(times_5, events_5) if e == 2]

    rows = []
    for i, p in enumerate(passes, start=1):
        aos, los = p["aos"], p["los"]
        duration_min = round((los.tt - aos.tt) * 1440.0, 1)

        if compact:
            rows.append(
                [
                    i,
                    f"{_fmt_date_short(aos.utc_datetime())} {_fmt_time_short(aos.utc_datetime())}",
                    f"{p['max_el']}°" if p["max_el"] is not None else "—",
                    f"{duration_min}m",
                    _fmt_time_short(los.utc_datetime()),
                ]
            )
        else:
            aos5 = _find_nearest_5(aos, rises_5)
            los5 = _find_nearest_5(los, sets_5)
            rows.append(
                [
                    i,
                    _fmt_time(aos.utc_datetime()),
                    _fmt_time(aos5.utc_datetime()) if aos5 is not None else "—",
                    f"{p['max_el']}" if p["max_el"] is not None else "—",
                    f"{p['az']}" if p["az"] is not None else "—",
                    _fmt_time(los5.utc_datetime()) if los5 is not None else "—",
                    _fmt_time(los.utc_datetime()),
                    duration_min,
                ]
            )

    header = (
        f"## Passes for {spacecraft_name} over {gs}\n"
        f"Period: {dt_start:%Y-%m-%d %H:%M} — {dt_end:%Y-%m-%d %H:%M} UTC\n"
        f"Total passes: {len(rows)}\n\n"
    )

    if compact:
        headers = ["#", "AOS", "El@Max", "Duration", "LOS"]
    else:
        headers = [
            "Pass #",
            "AOS (UTC)",
            "AOS@5° (UTC)",
            "El@Max (°)",
            "Az@Max (°)",
            "LOS@5° (UTC)",
            "LOS (UTC)",
            "Duration (min)",
        ]

    return header + tabulate(rows, headers=headers, tablefmt="simple" if compact else "github")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compute satellite passes over a ground station.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--spacecraft",
        help="Spacecraft name to resolve and fetch a TLE for via space-track.org "
        "(requires SPACETRACK_USER/SPACETRACK_PASS in .env, via the ops-tle-fetcher skill). "
        "Mutually exclusive with --tle-line1/--tle-line2/--spacecraft-name.",
    )
    parser.add_argument(
        "--tle-line1", help="TLE line 1 (use with --tle-line2 and --spacecraft-name)"
    )
    parser.add_argument(
        "--tle-line2", help="TLE line 2 (use with --tle-line1 and --spacecraft-name)"
    )
    parser.add_argument(
        "--spacecraft-name", help="Human-readable spacecraft name for the explicit TLE inputs"
    )
    parser.add_argument(
        "--station",
        required=True,
        help="Ground station name (e.g. 'Madrid', 'Kiruna') or 'lat, lon[, elev_m]'",
    )
    parser.add_argument("--start", help="ISO 8601 UTC start time. Defaults to now.")
    parser.add_argument(
        "--end", help="ISO 8601 UTC end time. Provide either --end or --duration-hours."
    )
    parser.add_argument(
        "--duration-hours",
        type=float,
        default=24.0,
        help="Hours to propagate from --start (default 24)",
    )
    parser.add_argument(
        "--format", choices=["compact", "full"], default="compact", help="Output table format"
    )
    return parser


def resolve_tle(args: argparse.Namespace) -> tuple[str, str, str]:
    explicit = args.tle_line1 or args.tle_line2 or args.spacecraft_name
    if args.spacecraft and explicit:
        print(
            "ERROR: --spacecraft is mutually exclusive with "
            "--tle-line1/--tle-line2/--spacecraft-name.",
            file=sys.stderr,
        )
        sys.exit(2)

    if args.spacecraft:
        try:
            return _fetch_tle_via_skill(args.spacecraft)
        except (RuntimeError, json.JSONDecodeError, KeyError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(1)

    if args.tle_line1 and args.tle_line2 and args.spacecraft_name:
        return args.tle_line1, args.tle_line2, args.spacecraft_name

    print(
        "ERROR: provide either --spacecraft, or all of "
        "--tle-line1/--tle-line2/--spacecraft-name.",
        file=sys.stderr,
    )
    sys.exit(2)


def main() -> None:
    args = build_parser().parse_args()

    try:
        tle_line1, tle_line2, spacecraft_name = resolve_tle(args)
        result = propagate(
            tle_line1,
            tle_line2,
            spacecraft_name,
            args.station,
            args.start,
            args.end,
            args.duration_hours,
            compact=(args.format == "compact"),
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(result)


if __name__ == "__main__":
    main()

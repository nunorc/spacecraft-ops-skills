#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "skyfield",
#     "numpy",
#     "matplotlib",
#     "python-dotenv",
# ]
# ///
"""
Self-contained polar az/el pass plotter and ground-track plotter.

Resolves --station by invoking ops-ground-stations-catalogue's
manage_ground_stations.py as a subprocess, and (when --spacecraft is
given) fetches a TLE by invoking ops-tle-fetcher's fetch_tle.py as a
subprocess — rather than importing anything outside this file.

cartopy is an optional dependency (not declared above): if it's
installed, ground-track plots get coastlines/land/ocean features; if
not, plotting falls back to a plain lat/lon scatter automatically.

Run with:
    uv run skills/ops-orbit-plotter/scripts/plot_orbits.py [args]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
from dotenv import load_dotenv

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # pylint: disable=wrong-import-position
from matplotlib.lines import Line2D  # pylint: disable=wrong-import-position
from skyfield.api import EarthSatellite, load, wgs84  # pylint: disable=wrong-import-position

try:
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature

    _HAS_CARTOPY = True
except ImportError:
    _HAS_CARTOPY = False

__version__ = "0.0.1"

load_dotenv()
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "output"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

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
# Pass finding (0°-elevation rise/culminate/set state machine — duplicated
# here rather than shared with propagate_orbits.py, since each script must
# be self-contained with no cross-script imports)
# ---------------------------------------------------------------------------


def _parse_iso(text: str) -> datetime:
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_passes(satellite: EarthSatellite, observer, t0, t1) -> list[dict]:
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
            alt, _, _ = difference.at(p["culmination"]).altaz()
            p["max_el"] = round(alt.degrees, 1)
        else:
            p["max_el"] = None

    return passes


def _safe_filename(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in name)


def _output_path(spacecraft: str, plot_type: str) -> Path:
    ts_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    fname = f"{_safe_filename(spacecraft)}_{plot_type}_{ts_str}.png"
    return OUTPUT_DIR / fname


def _polar_plot(
    satellite: EarthSatellite,
    observer,
    spacecraft_name: str,
    gs: GroundStation,
    passes: list[dict],
    ts,
) -> Path:
    fig = plt.figure(figsize=(7, 7))
    ax = fig.add_subplot(111, projection="polar")
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    ax.set_ylim(0, 90)
    yticks = [0, 15, 30, 45, 60, 75, 90]
    ax.set_yticks(yticks)
    ax.set_yticklabels([f"{90 - y}°" for y in yticks])
    ax.set_rlabel_position(45)
    ax.set_xticks(np.radians([0, 45, 90, 135, 180, 225, 270, 315]))
    ax.set_xticklabels(["N", "NE", "E", "SE", "S", "SW", "W", "NW"])

    theta_circle = np.linspace(0, 2 * np.pi, 360)
    ax.plot(
        theta_circle,
        np.full_like(theta_circle, 90 - 5),
        linestyle="--",
        color="red",
        linewidth=1,
        alpha=0.6,
    )

    difference = satellite - observer
    colors = matplotlib.colormaps["tab10"](np.linspace(0, 1, max(len(passes), 1)))

    for i, p in enumerate(passes, start=1):
        aos, los = p["aos"], p["los"]
        if aos is None or los is None:
            continue

        n_points = min(120, max(20, int((los.tt - aos.tt) * 86400)))
        t_range = ts.linspace(aos, los, n_points)
        alt, az, _ = difference.at(t_range).altaz()
        mask = alt.degrees >= 0

        theta = np.radians(az.degrees[mask])
        r = 90 - alt.degrees[mask]
        if len(theta) == 0:
            continue

        color = colors[i - 1]
        ax.plot(theta, r, color=color, linewidth=1.5)
        ax.plot(theta[0], r[0], marker="o", color=color, markersize=7)
        ax.plot(theta[-1], r[-1], marker="s", color=color, markersize=7)

        if p["max_el"] is not None:
            cul = p["culmination"]
            alt_c, az_c, _ = difference.at(cul).altaz()
            ax.plot(
                np.radians(az_c.degrees),
                90 - alt_c.degrees,
                marker="^",
                color=color,
                markersize=9,
                label=f"Pass {i} (max {p['max_el']:.1f}°)",
            )

    ax.set_title(f"{spacecraft_name}\nPasses over {gs.name}")

    ax.legend(loc="upper right", fontsize=8)
    marker_legend = [
        Line2D(
            [0], [0],
            marker="o", color="w", markerfacecolor="gray", markeredgecolor="k",
            markersize=8, label="AOS",
        ),
        Line2D(
            [0], [0],
            marker="s", color="w", markerfacecolor="gray", markeredgecolor="k",
            markersize=8, label="LOS",
        ),
        Line2D(
            [0], [0],
            marker="^", color="w", markerfacecolor="gray", markeredgecolor="k",
            markersize=8, label="Max El",
        ),
    ]
    handles, _labels = ax.get_legend_handles_labels()
    ax.legend(handles=marker_legend + handles, loc="upper right", fontsize=8)

    out = _output_path(spacecraft_name, "polar")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def _ground_track_plot(
    satellite: EarthSatellite,
    spacecraft_name: str,
    gs: GroundStation,
    dt_start: datetime,
    dt_end: datetime,
    ts,
) -> Path:
    total_seconds = (dt_end - dt_start).total_seconds()
    n_samples = min(5000, max(2, int(total_seconds / 30)))
    t0 = ts.from_datetime(dt_start)
    t1 = ts.from_datetime(dt_end)
    t_range = ts.linspace(t0, t1, n_samples)

    geocentric = satellite.at(t_range)
    subpoint = wgs84.subpoint_of(geocentric)
    lats = subpoint.latitude.degrees
    lons = subpoint.longitude.degrees

    lon_diff = np.abs(np.diff(lons))
    split_indices = np.where(lon_diff > 180)[0] + 1
    lon_segments = np.split(lons, split_indices)
    lat_segments = np.split(lats, split_indices)

    if _HAS_CARTOPY:
        fig = plt.figure(figsize=(12, 6))
        ax = fig.add_subplot(111, projection=ccrs.PlateCarree())
        ax.add_feature(cfeature.LAND, facecolor="lightgray")
        ax.add_feature(cfeature.OCEAN, facecolor="lightblue")
        ax.add_feature(cfeature.COASTLINE)
        ax.add_feature(cfeature.BORDERS, linestyle=":")
        ax.set_global()
        ax.gridlines(draw_labels=True, linestyle="--", alpha=0.5)
        for lon_seg, lat_seg in zip(lon_segments, lat_segments):
            ax.plot(lon_seg, lat_seg, color="blue", linewidth=1.5, transform=ccrs.Geodetic())
        ax.plot(
            lons[0], lats[0],
            marker="o", color="green", markersize=8, transform=ccrs.PlateCarree(), zorder=5,
        )
        ax.plot(
            lons[-1], lats[-1],
            marker="s", color="red", markersize=8, transform=ccrs.PlateCarree(), zorder=5,
        )
        ax.plot(
            gs.lon, gs.lat,
            marker="^", color="black", markersize=10, transform=ccrs.PlateCarree(), zorder=5,
        )
        ax.text(gs.lon + 2, gs.lat, gs.name, transform=ccrs.PlateCarree(), fontsize=9)
    else:
        fig, ax = plt.subplots(figsize=(12, 6))
        ax.set_xlim(-180, 180)
        ax.set_ylim(-90, 90)
        ax.set_xlabel("Longitude (°)")
        ax.set_ylabel("Latitude (°)")
        ax.grid(True, linestyle="--", alpha=0.5)
        for lon_seg, lat_seg in zip(lon_segments, lat_segments):
            ax.plot(lon_seg, lat_seg, color="blue", linewidth=1.5)
        ax.plot(lons[0], lats[0], marker="o", color="green", markersize=8, zorder=5)
        ax.plot(lons[-1], lats[-1], marker="s", color="red", markersize=8, zorder=5)
        ax.plot(gs.lon, gs.lat, marker="^", color="black", markersize=10, zorder=5)
        ax.text(gs.lon + 2, gs.lat, gs.name, fontsize=9)

    ax.set_title(
        f"{spacecraft_name} — Ground Track\n"
        f"{dt_start:%Y-%m-%d %H:%M} — {dt_end:%Y-%m-%d %H:%M} UTC"
    )

    out = _output_path(spacecraft_name, "ground_track")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_orbit(
    tle_line1: str,
    tle_line2: str,
    spacecraft_name: str,
    ground_station: str,
    plot_type: str,
    start_time: Optional[str],
    end_time: Optional[str],
    duration_hours: Optional[float],
) -> str:
    dt_start = _parse_iso(start_time) if start_time else datetime.now(timezone.utc)
    if end_time:
        dt_end = _parse_iso(end_time)
    else:
        dt_end = dt_start + timedelta(hours=duration_hours if duration_hours is not None else 24.0)

    try:
        gs = resolve_ground_station(ground_station)
    except ValueError as exc:
        return f"ERROR: {exc}"

    ts = load.timescale()
    satellite = EarthSatellite(tle_line1, tle_line2, spacecraft_name, ts)
    observer = wgs84.latlon(gs.lat, gs.lon, gs.elev_m)

    plot_type = plot_type.strip().lower()
    saved_files: list[Path] = []

    if plot_type in ("polar", "both"):
        t0 = ts.from_datetime(dt_start)
        t1 = ts.from_datetime(dt_end)
        passes = _compute_passes(satellite, observer, t0, t1)
        if passes:
            saved_files.append(_polar_plot(satellite, observer, spacecraft_name, gs, passes, ts))

    if plot_type in ("ground_track", "both"):
        saved_files.append(_ground_track_plot(satellite, spacecraft_name, gs, dt_start, dt_end, ts))

    if not saved_files:
        return (
            "No plots were generated. Valid plot_type values are "
            f"'polar', 'ground_track', or 'both'. Received: '{plot_type}'."
        )

    return f"Plots saved ({len(saved_files)} file(s)):\n" + "\n".join(
        f"  • {p}" for p in saved_files
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate polar az/el and/or ground-track plots for a satellite.",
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
    parser.add_argument(
        "--plot-type",
        choices=["polar", "ground_track", "both"],
        default="polar",
        help="Type of plot to generate (default: polar)",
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
        result = plot_orbit(
            tle_line1,
            tle_line2,
            spacecraft_name,
            args.station,
            args.plot_type,
            args.start,
            args.end,
            args.duration_hours,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(result)


if __name__ == "__main__":
    main()

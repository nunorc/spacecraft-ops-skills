#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "requests",
#     "python-dotenv",
# ]
# ///
"""
Self-contained TLE fetcher — queries space-track.org directly.

Resolves a spacecraft name/alias by invoking ops-spacecraft-catalogue's
manage_spacecraft.py as a subprocess (rather than importing anything
outside this file), falling back to the raw name as a fuzzy search term
if that lookup doesn't resolve — matching the original soft-fail behavior.

Run with:
    uv run skills/ops-tle-fetcher/scripts/fetch_tle.py [args]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

import requests
from dotenv import load_dotenv

__version__ = "0.0.1"

load_dotenv()
SPACETRACK_USER = os.getenv("SPACETRACK_USER", "")
SPACETRACK_PASS = os.getenv("SPACETRACK_PASS", "")

_SKILLS_DIR = Path(__file__).resolve().parents[2]
_MANAGE_SPACECRAFT = _SKILLS_DIR / "ops-spacecraft-catalogue" / "scripts" / "manage_spacecraft.py"

_LOGIN_URL = "https://www.space-track.org/ajaxauth/login"


def _resolve_spacecraft_name(spacecraft_name: str) -> tuple[str, int | None]:
    """
    Resolve spacecraft_name to (query_name, norad_id) via the
    ops-spacecraft-catalogue skill. Falls back to the raw name (and no
    NORAD id) on any failure — mirroring the original resolve_spacecraft()
    -> None soft-fail behavior, where an unresolved identifier is just used
    as a raw fuzzy space-track.org OBJECT_NAME search term.
    """
    try:
        proc = subprocess.run(
            ["uv", "run", str(_MANAGE_SPACECRAFT), "lookup", spacecraft_name],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return spacecraft_name.strip(), None

    if proc.returncode != 0:
        return spacecraft_name.strip(), None

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return spacecraft_name.strip(), None

    return data.get("name", spacecraft_name.strip()), data.get("norad_id")


def _get_session() -> requests.Session:
    if not SPACETRACK_USER or not SPACETRACK_PASS:
        raise ValueError(
            "space-track.org credentials are missing. "
            "Set SPACETRACK_USER and SPACETRACK_PASS in your .env file."
        )
    session = requests.Session()
    resp = session.post(
        _LOGIN_URL,
        data={"identity": SPACETRACK_USER, "password": SPACETRACK_PASS},
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.text.strip()
    if "Failed" in body or "incorrect" in body.lower():
        raise ValueError("space-track.org login failed. Check SPACETRACK_USER / SPACETRACK_PASS.")
    return session


def fetch_tle(spacecraft_name: str) -> str:
    query_name, norad_id = _resolve_spacecraft_name(spacecraft_name)

    url = (
        "https://www.space-track.org/basicspacedata/query/class/gp/OBJECT_NAME/~~"
        + urllib.parse.quote(query_name)
        + "/orderby/EPOCH%20desc/limit/1/format/json"
    )
    try:
        session = _get_session()
        resp = session.get(url, timeout=20)
    except (requests.RequestException, ValueError) as exc:
        return f"ERROR fetching TLE: {exc}"

    try:
        records = resp.json()
    except json.JSONDecodeError:
        return f"ERROR: unexpected response from space-track.org: {resp.text[:200]}"

    if not records and norad_id:
        try:
            fallback_url = (
                f"https://www.space-track.org/basicspacedata/query/class/gp/NORAD_CAT_ID/{norad_id}"
                "/orderby/EPOCH%20desc/limit/1/format/json"
            )
            resp2 = session.get(fallback_url, timeout=20)
            records = resp2.json()
        except (requests.RequestException, json.JSONDecodeError):
            pass

    if not records:
        return (
            f"No TLE found for '{spacecraft_name}'. "
            "Try a different name or check the NORAD catalogue."
        )

    rec = records[0]
    result = {
        "object_name": rec.get("OBJECT_NAME", ""),
        "norad_id": rec.get("NORAD_CAT_ID", ""),
        "epoch": rec.get("EPOCH", ""),
        "tle_line1": rec.get("TLE_LINE1", ""),
        "tle_line2": rec.get("TLE_LINE2", ""),
    }
    return json.dumps(result, indent=2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch the latest TLE for a spacecraft from space-track.org.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--spacecraft",
        required=True,
        help=(
            "Full or partial spacecraft name or alias, e.g. "
            "'ISS', 'Sentinel-6', 'PRETTY', 'GOES-18'."
        ),
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()

    result = fetch_tle(args.spacecraft)

    if result.startswith("ERROR") or result.startswith("No TLE found"):
        print(result, file=sys.stderr)
        sys.exit(1)

    print(result)


if __name__ == "__main__":
    main()

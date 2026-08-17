"""
Colocated unit tests for fetch_tle.py.

Mocks the subprocess call to ops-spacecraft-catalogue and the space-track.org
session so these tests run offline with no credentials or network access.

Run with:
    uv run --with pytest --with requests --with python-dotenv \
        pytest skills/ops-tle-fetcher/tests/test_fetch_tle.py -v
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "fetch_tle.py"
_spec = importlib.util.spec_from_file_location("fetch_tle", _SCRIPT_PATH)
fetch_tle = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = fetch_tle
_spec.loader.exec_module(fetch_tle)


def test_resolve_spacecraft_name_uses_catalogue_lookup(monkeypatch):
    completed = subprocess.CompletedProcess(
        args=[], returncode=0, stdout=json.dumps({"name": "ISS (ZARYA)", "norad_id": 25544}), stderr=""
    )
    monkeypatch.setattr(fetch_tle.subprocess, "run", lambda *a, **k: completed)

    name, norad_id = fetch_tle._resolve_spacecraft_name("iss")

    assert name == "ISS (ZARYA)"
    assert norad_id == 25544


def test_resolve_spacecraft_name_falls_back_on_lookup_failure(monkeypatch):
    completed = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="ERROR: not found")
    monkeypatch.setattr(fetch_tle.subprocess, "run", lambda *a, **k: completed)

    name, norad_id = fetch_tle._resolve_spacecraft_name("Unknown Sat 9000")

    assert name == "Unknown Sat 9000"
    assert norad_id is None


def test_get_session_raises_without_credentials(monkeypatch):
    monkeypatch.setattr(fetch_tle, "SPACETRACK_USER", "")
    monkeypatch.setattr(fetch_tle, "SPACETRACK_PASS", "")

    with pytest.raises(ValueError, match="credentials are missing"):
        fetch_tle._get_session()


def test_fetch_tle_reports_session_errors_without_network(monkeypatch):
    monkeypatch.setattr(fetch_tle, "_resolve_spacecraft_name", lambda name: (name, None))

    def _raise_session():
        raise ValueError("space-track.org credentials are missing.")

    monkeypatch.setattr(fetch_tle, "_get_session", _raise_session)

    result = fetch_tle.fetch_tle("ISS")

    assert result.startswith("ERROR fetching TLE")

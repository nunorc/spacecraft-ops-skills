"""
Colocated unit tests for plot_orbits.py.

Run with:
    uv run --with pytest --with skyfield --with numpy --with matplotlib --with python-dotenv \
        pytest skills/ops-orbit-plotter/tests/test_plot_orbits.py -v
"""

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "plot_orbits.py"
_spec = importlib.util.spec_from_file_location("plot_orbits", _SCRIPT_PATH)
plot_orbits = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = plot_orbits
_spec.loader.exec_module(plot_orbits)

# Sample ISS TLE, reused verbatim from ops-orbit-propagator's SKILL.md usage example.
_ISS_TLE_LINE1 = "1 25544U 98067A   26221.52510417  .00016717  00000-0  10270-3 0  9994"
_ISS_TLE_LINE2 = "2 25544  51.6400 208.9163 0006317  69.9862 290.2226 15.50633158000000"


def test_parse_iso_converts_z_suffix_to_utc_datetime():
    result = plot_orbits._parse_iso("2026-08-16T12:00:00Z")

    assert result == datetime(2026, 8, 16, 12, 0, 0, tzinfo=timezone.utc)


def test_safe_filename_replaces_non_alphanumeric_characters():
    assert plot_orbits._safe_filename("NOAA 20!") == "NOAA_20_"


def test_plot_orbit_writes_ground_track_png_with_mocked_station(monkeypatch, tmp_path):
    monkeypatch.setattr(plot_orbits, "OUTPUT_DIR", tmp_path)
    mock_station = plot_orbits.GroundStation("Madrid", 40.4, -3.7, 650.0)
    resolve_mock = MagicMock(return_value=mock_station)
    monkeypatch.setattr(plot_orbits, "resolve_ground_station", resolve_mock)

    result = plot_orbits.plot_orbit(
        tle_line1=_ISS_TLE_LINE1,
        tle_line2=_ISS_TLE_LINE2,
        spacecraft_name="ISS",
        ground_station="Madrid",
        plot_type="ground_track",
        start_time="2026-08-16T00:00:00Z",
        end_time=None,
        duration_hours=24,
    )

    resolve_mock.assert_called_once_with("Madrid")
    assert "Plots saved" in result
    assert len(list(tmp_path.glob("*.png"))) == 1

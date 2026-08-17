"""
Colocated unit tests for propagate_orbits.py.

Run with:
    uv run --with pytest --with skyfield --with tabulate \
        pytest skills/ops-orbit-propagator/tests/test_propagate.py -v
"""

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "propagate_orbits.py"
_spec = importlib.util.spec_from_file_location("propagate_orbits", _SCRIPT_PATH)
propagate_orbits = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = propagate_orbits
_spec.loader.exec_module(propagate_orbits)

# Sample ISS TLE, reused verbatim from this skill's own SKILL.md usage example.
_ISS_TLE_LINE1 = "1 25544U 98067A   26221.52510417  .00016717  00000-0  10270-3 0  9994"
_ISS_TLE_LINE2 = "2 25544  51.6400 208.9163 0006317  69.9862 290.2226 15.50633158000000"


def test_parse_iso_converts_z_suffix_to_utc_datetime():
    result = propagate_orbits._parse_iso("2026-08-16T12:00:00Z")

    assert result == datetime(2026, 8, 16, 12, 0, 0, tzinfo=timezone.utc)


def test_parse_iso_assumes_utc_for_naive_timestamp():
    result = propagate_orbits._parse_iso("2026-08-16T12:00:00")

    assert result.tzinfo == timezone.utc


def test_propagate_reports_passes_using_mocked_ground_station(monkeypatch):
    mock_station = propagate_orbits.GroundStation("Madrid", 40.4, -3.7, 650.0)
    resolve_mock = MagicMock(return_value=mock_station)
    monkeypatch.setattr(propagate_orbits, "resolve_ground_station", resolve_mock)

    result = propagate_orbits.propagate(
        tle_line1=_ISS_TLE_LINE1,
        tle_line2=_ISS_TLE_LINE2,
        spacecraft_name="ISS",
        ground_station="Madrid",
        start_time="2026-08-16T00:00:00Z",
        end_time=None,
        duration_hours=72,
    )

    resolve_mock.assert_called_once_with("Madrid")
    assert "ISS" in result
    assert "AOS" in result
    assert "ERROR" not in result
    assert "No passes found" not in result

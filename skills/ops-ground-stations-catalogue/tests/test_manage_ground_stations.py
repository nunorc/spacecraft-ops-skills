"""
Colocated unit tests for manage_ground_stations.py.

Run with:
    uv run --with pytest pytest skills/ops-ground-stations-catalogue/tests/test_manage_ground_stations.py -v
"""

import importlib.util
import sys
from pathlib import Path

import pytest

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "manage_ground_stations.py"
_spec = importlib.util.spec_from_file_location("manage_ground_stations", _SCRIPT_PATH)
manage_ground_stations = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = manage_ground_stations  # dataclasses needs the module registered before exec
_spec.loader.exec_module(manage_ground_stations)


def test_resolve_ground_station_exact_name():
    station = manage_ground_stations.resolve_ground_station("Kiruna")

    assert station.name == "Kiruna"
    assert station.lat == pytest.approx(67.8600)


def test_resolve_ground_station_by_alias():
    station = manage_ground_stations.resolve_ground_station("dss-14")

    assert station.name == "Goldstone"


def test_resolve_ground_station_unknown_raises():
    with pytest.raises(ValueError, match="Cannot resolve"):
        manage_ground_stations.resolve_ground_station("Nonexistent Station 9000")


def test_resolve_ground_station_parses_coordinates():
    station = manage_ground_stations.resolve_ground_station("40.4, -3.7")

    assert station.lat == pytest.approx(40.4)
    assert station.lon == pytest.approx(-3.7)


def test_add_ground_station_persists_and_rejects_duplicates(monkeypatch, tmp_path):
    monkeypatch.setattr(manage_ground_stations, "GROUND_STATIONS_FILE", tmp_path / "custom_ground_stations.json")

    key = manage_ground_stations._normalise("Test Station XYZ")
    try:
        station = manage_ground_stations.add_ground_station(
            "Test Station XYZ", lat=10.0, lon=20.0, elev_m=5.0, aliases=["tsxyz"]
        )

        assert station.name == "Test Station XYZ"
        assert "Test Station XYZ" in manage_ground_stations.list_known_stations()

        with pytest.raises(ValueError, match="already exists"):
            manage_ground_stations.add_ground_station("Test Station XYZ", lat=1.0, lon=1.0)
    finally:
        manage_ground_stations._CATALOGUE.pop(key, None)
        manage_ground_stations._ALIASES.pop("tsxyz", None)


def test_add_ground_station_rejects_invalid_latitude(monkeypatch, tmp_path):
    monkeypatch.setattr(manage_ground_stations, "GROUND_STATIONS_FILE", tmp_path / "custom_ground_stations.json")

    with pytest.raises(ValueError, match="Invalid latitude"):
        manage_ground_stations.add_ground_station("Bad Station", lat=999.0, lon=0.0)

"""
Colocated unit tests for manage_spacecraft.py.

Run with:
    uv run --with pytest pytest skills/ops-spacecraft-catalogue/tests/test_manage_spacecraft.py -v
"""

import importlib.util
import sys
from pathlib import Path

import pytest

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "manage_spacecraft.py"
_spec = importlib.util.spec_from_file_location("manage_spacecraft", _SCRIPT_PATH)
manage_spacecraft = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = manage_spacecraft  # dataclasses needs the module registered before exec
_spec.loader.exec_module(manage_spacecraft)


def test_resolve_spacecraft_exact_name():
    sc = manage_spacecraft.resolve_spacecraft("ISS (ZARYA)")

    assert sc is not None
    assert sc.norad_id == 25544


def test_resolve_spacecraft_by_alias():
    sc = manage_spacecraft.resolve_spacecraft("iss")

    assert sc is not None
    assert sc.name == "ISS (ZARYA)"


def test_resolve_spacecraft_unknown_returns_none():
    # Soft-fail contract: an unresolved identifier returns None rather than raising,
    # so callers like ops-tle-fetcher can fall back to a fuzzy search term.
    assert manage_spacecraft.resolve_spacecraft("Nonexistent Sat 9000") is None


def test_add_spacecraft_persists_and_rejects_duplicates(monkeypatch, tmp_path):
    monkeypatch.setattr(manage_spacecraft, "SPACECRAFT_FILE", tmp_path / "custom_spacecraft.json")

    key = manage_spacecraft._normalise("TESTSAT 1")
    try:
        sc = manage_spacecraft.add_spacecraft("TESTSAT 1", norad_id=90001, aliases=["testsat1"])

        assert sc.norad_id == 90001
        assert "TESTSAT 1" in [s.name for s in manage_spacecraft.list_known_spacecraft_objects()]

        with pytest.raises(ValueError, match="already exists"):
            manage_spacecraft.add_spacecraft("TESTSAT 1", norad_id=90002)
    finally:
        manage_spacecraft._CATALOGUE.pop(key, None)
        manage_spacecraft._ALIASES.pop("testsat1", None)


def test_add_spacecraft_rejects_non_positive_norad_id(monkeypatch, tmp_path):
    monkeypatch.setattr(manage_spacecraft, "SPACECRAFT_FILE", tmp_path / "custom_spacecraft.json")

    with pytest.raises(ValueError, match="Invalid NORAD ID"):
        manage_spacecraft.add_spacecraft("Bad Sat", norad_id=0)

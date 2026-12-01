from __future__ import annotations

import pytest

from app_desktop import _absolute_pressure_unit, _self_test, _service_key, _unit_key_for_label
from units import PRESSURE_UNITS


def test_unit_key_for_label_maps_labels_and_passthrough():
    assert _unit_key_for_label(PRESSURE_UNITS, PRESSURE_UNITS["kPa_a"]) == "kPa_a"
    assert _unit_key_for_label(PRESSURE_UNITS, "bar_a") == "bar_a"
    assert _unit_key_for_label(PRESSURE_UNITS, "unknown") == "unknown"


def test_service_key_normalization_and_validation():
    assert _service_key("Liquid") == "liquid"
    assert _service_key("GAS") == "gas"
    assert _service_key("steam") == "steam"
    assert _service_key(None) == "liquid"
    with pytest.raises(ValueError, match="Gecersiz servis"):
        _service_key("plasma")


def test_absolute_pressure_unit_maps_all_gauge_units():
    assert _absolute_pressure_unit("bar_g") == "bar_a"
    assert _absolute_pressure_unit("psi_g") == "psi_a"
    assert _absolute_pressure_unit("kPa_g") == "kPa_a"
    assert _absolute_pressure_unit("MPa_g") == "MPa_a"
    assert _absolute_pressure_unit("bar_a") == "bar_a"


def test_desktop_headless_self_test():
    assert _self_test() == 0

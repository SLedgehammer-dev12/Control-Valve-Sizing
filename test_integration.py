import json
from datetime import datetime
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from fluid_properties import evaluate_liquid_preset
from project_io import dump_project_json, load_project_json
from reporting import build_pdf_report, build_report
from units import BAR_TO_PSI, NM3H_TO_SCFH, pressure_from_bar_a, pressure_to_bar_a
from valve_sizing import LiquidSizingInput, size_liquid_valve
from vendor_catalog import get_vendor_definition

APP_FILE = Path(__file__).with_name("app_web.py")


def _switch_service(at, label: str) -> None:
    at.select_slider[0].set_value(label)
    at.run()


def test_project_json_round_trip():
    payload = {
        "service": "Liquid",
        "vendor_key": "fisher_globe_eqpct",
        "liquid_flow_m3h": 25.0,
        "liquid_p1": 8.0,
        "liquid_p2": 5.0,
    }
    dumped = dump_project_json("Liquid", payload)
    loaded = load_project_json(dumped)
    assert loaded["project_type"] == "control_valve_sizing"
    assert loaded["schema_version"] == 1
    assert loaded["service"] == "liquid"
    assert loaded["data"]["liquid_flow_m3h"] == 25.0


def test_load_project_json_accepts_legacy_without_schema_version():
    legacy = '{"project_type":"control_valve_sizing","service":"Liquid","data":{"liquid_flow_m3h":25.0,"liquid_p1":8.0,"liquid_p2":5.0}}'
    loaded = load_project_json(legacy)
    assert loaded["schema_version"] == 1


def test_load_project_json_rejects_newer_schema():
    newer = (
        '{"project_type":"control_valve_sizing","schema_version":999,"service":"Liquid",'
        '"data":{"liquid_flow_m3h":25.0,"liquid_p1":8.0,"liquid_p2":5.0}}'
    )
    with pytest.raises(ValueError, match="daha yeni bir schema"):
        load_project_json(newer)


def test_load_project_json_rejects_missing_required_keys():
    incomplete = (
        '{"project_type":"control_valve_sizing","schema_version":1,"service":"Gas",'
        '"data":{"gas_flow_nm3h":100.0}}'
    )
    with pytest.raises(ValueError, match="eksik alanlar"):
        load_project_json(incomplete)


def test_load_project_json_rejects_invalid_project_type():
    invalid = '{"project_type":"other_project","service":"Liquid","data":{}}'
    with pytest.raises(ValueError, match="control valve sizing proje dosyasi degil"):
        load_project_json(invalid)


def test_load_project_json_rejects_missing_data():
    invalid = '{"project_type":"control_valve_sizing","service":"Gas"}'
    with pytest.raises(ValueError, match="Proje data alanı bir JSON nesnesi olmalidir"):
        load_project_json(invalid)


def test_load_project_json_rejects_non_numeric_required_field():
    invalid = (
        '{"project_type":"control_valve_sizing","schema_version":1,"service":"Liquid",'
        '"data":{"liquid_flow_m3h":"abc","liquid_p1":8.0,"liquid_p2":5.0}}'
    )
    with pytest.raises(ValueError, match="sayisal bir deger"):
        load_project_json(invalid)


def test_load_project_json_rejects_non_finite_required_field():
    invalid = (
        '{"project_type":"control_valve_sizing","schema_version":1,"service":"Liquid",'
        '"data":{"liquid_flow_m3h":NaN,"liquid_p1":8.0,"liquid_p2":5.0}}'
    )
    with pytest.raises(ValueError, match="sayisal bir deger"):
        load_project_json(invalid)


def test_load_project_json_rejects_invalid_unit_key():
    invalid = (
        '{"project_type":"control_valve_sizing","schema_version":1,"service":"Liquid",'
        '"data":{"liquid_flow_m3h":25.0,"liquid_p1":8.0,"liquid_p2":5.0,"liquid_temp_unit":"X"}}'
    )
    with pytest.raises(ValueError, match="gecersiz birim"):
        load_project_json(invalid)


def test_project_json_accepts_and_normalizes_display_unit_labels():
    payload = dump_project_json(
        "Liquid",
        {
            "liquid_flow_m3h": 25.0,
            "liquid_p1": 8.0,
            "liquid_p2": 5.0,
            "liquid_temp_unit": "°F",
            "liquid_pres_unit": "psi(a)",
            "liquid_flow_unit": "US gpm",
        },
    )
    loaded = load_project_json(payload)
    assert loaded["data"]["liquid_temp_unit"] == "F"
    assert loaded["data"]["liquid_pres_unit"] == "psi_a"
    assert loaded["data"]["liquid_flow_unit"] == "gpm"


def test_streamlit_pending_project_load_applies_before_widgets():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    pending = load_project_json(
        dump_project_json(
            "Liquid",
            {
                "liquid_flow_m3h": 110.0717,
                "liquid_p1": 116.0304,
                "liquid_p2": 72.519,
                "liquid_flow_unit": "gpm",
                "liquid_pres_unit": "psi_a",
                "liquid_temp_unit": "F",
                "vendor_key": "fisher_globe_eqpct",
            },
        )
    )
    at.session_state["_pending_project_load"] = pending
    at.run()
    assert not at.exception
    assert at.session_state["liquid_flow_unit"] == "US gpm"
    assert at.session_state["liquid_pres_unit"] == "psi(a)"
    assert at.session_state["liquid_temp_unit"] == "°F"
    assert at.session_state["liquid_flow_m3h"] == pytest.approx(110.0717)
    assert at.session_state["service"] == "Liquid"


def test_load_project_json_rejects_missing_or_null_service():
    payload = json.loads(
        dump_project_json("Liquid", {"liquid_flow_m3h": 25.0, "liquid_p1": 8.0, "liquid_p2": 5.0})
    )
    for service in (None, ""):
        payload["service"] = service
        with pytest.raises(ValueError, match="Project service"):
            load_project_json(json.dumps(payload))


def test_load_project_json_rejects_boolean_schema_and_non_string_units():
    payload = json.loads(
        dump_project_json("Liquid", {"liquid_flow_m3h": 25.0, "liquid_p1": 8.0, "liquid_p2": 5.0})
    )
    payload["schema_version"] = True
    with pytest.raises(ValueError, match="schema_version"):
        load_project_json(json.dumps(payload))

    payload = json.loads(
        dump_project_json("Liquid", {"liquid_flow_m3h": 25.0, "liquid_p1": 8.0, "liquid_p2": 5.0})
    )
    payload["data"]["liquid_temp_unit"] = []
    with pytest.raises(ValueError, match="gecersiz birim"):
        load_project_json(json.dumps(payload))


def test_project_json_preserves_unicode_and_utc_timestamp():
    raw = dump_project_json(
        "Gas",
        {
            "gas_flow_nm3h": 800.0,
            "gas_p1": 8.0,
            "gas_p2": 6.0,
            "liquid_preset_label": "Doğal Gaz",
            "liquid_temp_unit": "°F",
        },
    )
    assert "Doğal Gaz" in raw
    loaded = load_project_json(raw)
    assert loaded["data"]["liquid_preset_label"] == "Doğal Gaz"
    assert loaded["data"]["liquid_temp_unit"] == "F"
    assert loaded["saved_at"].endswith("Z")
    assert datetime.fromisoformat(loaded["saved_at"].replace("Z", "+00:00")).tzinfo is not None


def test_load_project_json_accepts_valid_units():
    valid = (
        '{"project_type":"control_valve_sizing","schema_version":1,"service":"Liquid",'
        '"data":{"liquid_flow_m3h":25.0,"liquid_p1":8.0,"liquid_p2":5.0,'
        '"liquid_temp_unit":"F","liquid_pres_unit":"psi_a","liquid_flow_unit":"gpm"}}'
    )
    loaded = load_project_json(valid)
    assert loaded["data"]["liquid_temp_unit"] == "F"
    assert loaded["data"]["liquid_flow_unit"] == "gpm"


def test_report_contains_result_and_sources():
    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(
            flow_m3h=25.0,
            inlet_pressure_bar_a=8.0,
            outlet_pressure_bar_a=5.0,
            density_kg_m3=998.0,
            vapor_pressure_bar_a=0.03,
            critical_pressure_bar_a=220.64,
            viscosity_pa_s=0.00089,
            fl=vendor.fl or 0.85,
            fd=vendor.fd or 1.0,
            pipe_inlet_diameter_mm=80.0,
            pipe_outlet_diameter_mm=80.0,
        ),
        valve_series=list(vendor.sizes),
        valve_meta={"vendor": vendor.vendor, "source_url": vendor.source_url},
    )
    report = build_report("Liquid", {"Fluid": "Water"}, result)
    assert "Control Valve Sizing Report" in report
    assert "Required Cv" in report
    assert "Sources" in report
    assert vendor.vendor in report


def test_report_flashing_includes_two_phase_velocity():
    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(
            flow_m3h=40.0,
            inlet_pressure_bar_a=10.0,
            outlet_pressure_bar_a=0.2,
            density_kg_m3=950.0,
            vapor_pressure_bar_a=2.5,
            critical_pressure_bar_a=46.0,
            viscosity_pa_s=0.0008,
            fl=vendor.fl or 0.85,
            fd=vendor.fd or 1.0,
            temperature_c=120.0,
        ),
        valve_series=list(vendor.sizes),
    )
    report = build_report("Liquid", None, result)
    assert "Two-phase outlet velocity" in report
    assert "API 14E erosion limit" in report
    assert "Erosion risk" in report


def test_report_scalar_actuator_thrust_branch():
    import dataclasses

    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(25.0, 8.0, 5.0, 998.0, 0.023, 220.64, 0.00089, fl=vendor.fl or 0.85, fd=vendor.fd or 1.0),
        valve_series=list(vendor.sizes),
    )
    modified = dataclasses.replace(result, extra={**result.extra, "actuator_thrust_n": 1234.5})
    report = build_report("Liquid", None, modified)
    assert "Total estimated thrust: 1234.5 N" in report


def test_pdf_report_is_valid():
    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(25.0, 8.0, 5.0, 998.0, 0.023, 220.64, 0.00089, fl=vendor.fl or 0.85, fd=vendor.fd or 1.0),
        valve_series=list(vendor.sizes),
        valve_meta={"vendor": vendor.vendor},
    )
    pdf = build_pdf_report("Liquid", {"Fluid": "Water"}, result)
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 1000


def test_pdf_report_flashing_two_phase_velocity_branch():
    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(
            flow_m3h=40.0,
            inlet_pressure_bar_a=10.0,
            outlet_pressure_bar_a=0.2,
            density_kg_m3=950.0,
            vapor_pressure_bar_a=2.5,
            critical_pressure_bar_a=46.0,
            viscosity_pa_s=0.0008,
            fl=vendor.fl or 0.85,
            fd=vendor.fd or 1.0,
            temperature_c=120.0,
        ),
        valve_series=list(vendor.sizes),
    )
    pdf = build_pdf_report("Liquid", None, result)
    assert pdf[:4] == b"%PDF"


def test_pdf_report_scalar_actuator_thrust_branch():
    import dataclasses

    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(25.0, 8.0, 5.0, 998.0, 0.023, 220.64, 0.00089, fl=vendor.fl or 0.85, fd=vendor.fd or 1.0),
        valve_series=list(vendor.sizes),
    )
    modified = dataclasses.replace(result, extra={**result.extra, "actuator_thrust_n": 1234.5})
    pdf = build_pdf_report("Liquid", None, modified)
    assert pdf[:4] == b"%PDF"


def test_pdf_report_includes_characteristic_curve():
    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(25.0, 8.0, 5.0, 998.0, 0.023, 220.64, 0.00089, fl=vendor.fl or 0.85, fd=vendor.fd or 1.0),
        valve_series=list(vendor.sizes),
        flow_characteristic="linear",
    )
    assert result.get("flow_characteristic") == "linear"
    pdf = build_pdf_report("Liquid", None, result)
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 5000  # chart adds drawing content over the text-only baseline


def test_pdf_report_summary_boxes_without_optional_data():
    import dataclasses

    vendor = get_vendor_definition("fisher_globe_eqpct")
    result = size_liquid_valve(
        LiquidSizingInput(25.0, 8.0, 5.0, 998.0, 0.023, 220.64, 0.00089, fl=vendor.fl or 0.85, fd=vendor.fd or 1.0),
        valve_series=list(vendor.sizes),
    )
    modified = dataclasses.replace(result, extra={**result.extra, "actuator_selection": None, "noise_db": None})
    pdf = build_pdf_report("Liquid", None, modified)
    assert pdf[:4] == b"%PDF"


def test_streamlit_app_loads_and_shows_title():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    assert not at.exception
    assert at.title[0].value == "Control Valve Sizing"
    assert at.select_slider[0].value == "Sıvı"
    assert at.session_state["service"] == "Liquid"


def test_streamlit_liquid_calculation_shows_metrics():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    # Live calculation renders results on first run without clicking a button
    markdown_content = ' '.join([m.value for m in at.markdown if hasattr(m, 'value')])
    assert "Gerekli Cv" in markdown_content
    assert "Gerekli Kv" in markdown_content
    assert "DN40" in markdown_content or "Rated Cv" in markdown_content
    assert at.session_state["last_result"]["service"] == "liquid"


def test_streamlit_unit_selectors_present():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    selector_labels = {sb.label for sb in at.selectbox if sb.label}
    assert "Sicaklik birimi" in selector_labels
    assert "Basinc birimi" in selector_labels
    assert "Debi birimi" in selector_labels


def test_streamlit_liquid_preset_properties_follow_pressure_unit():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.session_state["liquid_pres_unit"] = "psi(a)"
    at.run()
    assert not at.exception
    expected = evaluate_liquid_preset("Water", pressure_to_bar_a(8.0, "psi_a"), 25.0)
    assert at.session_state["liquid_pv"] == pytest.approx(
        pressure_from_bar_a(expected["vapor_pressure_bar_a"], "psi_a")
    )


def test_streamlit_liquid_gpm_unit_live_recalc():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    flow_sb = next(sb for sb in at.selectbox if sb.label == "Debi birimi")
    flow_sb.set_value("US gpm")
    at.run()
    _set_number_input(at, "liquid_flow_m3h", 110.0)
    at.run()
    assert not at.exception
    assert at.session_state["last_result"]["service"] == "liquid"
    assert at.session_state["liquid_flow_unit"] == "US gpm"


def test_streamlit_unit_change_converts_existing_values():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()

    next(sb for sb in at.selectbox if sb.label == "Debi birimi").set_value("US gpm")
    at.run()
    assert at.session_state["liquid_flow_m3h"] == pytest.approx(25.0 * 4.4028675, rel=1e-4)

    next(sb for sb in at.selectbox if sb.label == "Basinc birimi").set_value("psi(a)")
    at.run()
    assert at.session_state["liquid_p1"] == pytest.approx(8.0 * BAR_TO_PSI, rel=1e-4)
    assert at.session_state["liquid_p2"] == pytest.approx(5.0 * BAR_TO_PSI, rel=1e-4)

    next(sb for sb in at.selectbox if sb.label == "Sicaklik birimi").set_value("°F")
    at.run()
    assert at.session_state["liquid_temp_c"] == pytest.approx(77.0, rel=1e-4)

    _switch_service(at, "Gaz")
    next(sb for sb in at.selectbox if sb.label == "Debi birimi").set_value("scfh (60 °F)")
    at.run()
    assert at.session_state["gas_flow_nm3h"] == pytest.approx(800.0 * NM3H_TO_SCFH, rel=1e-4)


def test_streamlit_reset_wins_over_pending_project_load():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    pending = load_project_json(
        dump_project_json(
            "Liquid",
            {
                "liquid_flow_m3h": 110.0,
                "liquid_p1": 8.0,
                "liquid_p2": 5.0,
                "liquid_flow_unit": "gpm",
            },
        )
    )
    at.session_state["_pending_project_load"] = pending
    at.session_state["_reset_defaults"] = True
    at.run()

    assert "_pending_project_load" not in at.session_state
    assert float(at.session_state["liquid_flow_m3h"]) == 25.0
    assert at.session_state["liquid_flow_unit"] == "m³/h"
    assert at.session_state["service"] == "Liquid"


def test_streamlit_pending_load_is_one_shot():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    pending = load_project_json(
        dump_project_json(
            "Gas",
            {
                "gas_flow_nm3h": 800.0,
                "gas_p1": 8.0,
                "gas_p2": 6.0,
                "gas_flow_unit": "scfh",
                "gas_pres_unit": "psi_a",
                "gas_temp_unit": "F",
            },
        )
    )
    at.session_state["_pending_project_load"] = pending
    at.run()
    assert "_pending_project_load" not in at.session_state
    assert at.session_state["service"] == "Gas"
    assert at.session_state["gas_flow_unit"] == "scfh (60 °F)"
    _set_number_input(at, "gas_flow_nm3h", 900.0)
    at.run()
    assert float(at.session_state["gas_flow_nm3h"]) == 900.0


def test_streamlit_can_switch_to_gas_page():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    _switch_service(at, "Gaz")
    assert not at.exception
    assert at.subheader[0].value == "Gaz Akiskan ve Kompozisyon"


def test_streamlit_service_tab_button_and_slider_stay_in_sync():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    next(b for b in at.button if b.key == "service_tab_Gas").click()
    at.run()
    assert not at.exception
    assert at.session_state["service"] == "Gas"
    assert at.select_slider[0].value == "Gaz"
    assert at.subheader[0].value == "Gaz Akiskan ve Kompozisyon"


def test_streamlit_unit_converter_panel():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    next(sb for sb in at.selectbox if sb.label == "Dönüştürücü türü").set_value("Sıcaklık")
    at.run()
    next(n for n in at.number_input if n.label == "Dönüştürülecek değer").set_value(100.0)
    at.run()
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Sonuç"] == "212 °F"


def test_streamlit_gas_validation_rejects_nan(monkeypatch):
    from types import SimpleNamespace

    import app_web

    state = SimpleNamespace(
        gas_rows=[{"component": "Methane", "fraction_pct": float("nan")}],
        gas_valid=True,
    )
    monkeypatch.setattr(app_web, "st", SimpleNamespace(session_state=state))
    app_web.validate_gas_composition()
    assert state.gas_valid is False


def test_streamlit_gas_component_options_include_preset_components():
    from app_web import _gas_component_options
    from config import GAS_PRESETS

    options = set(_gas_component_options())
    for preset in GAS_PRESETS.values():
        for row in preset["components"]:
            assert row["component"] in options


def test_streamlit_gas_preset_selector_present():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    _switch_service(at, "Gaz")
    presets = [sb.options for sb in at.selectbox if "Gaz preset" in (sb.label or "")]
    assert presets, "Gas preset selectbox not found"
    assert any("H2-NG" in name for name in presets[0])
    assert "Sentez Gazi (Syngas)" in presets[0]


def test_streamlit_gas_model_selector_present():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    _switch_service(at, "Gaz")
    model = next(sb for sb in at.selectbox if "Gaz modeli" in (sb.label or ""))
    assert model.value == "auto"
    assert "Peng-Robinson (PR-EOS)" in model.options and "Soave-Redlich-Kwong (SRK-EOS)" in model.options
    model.set_value("ideal")
    at.run()
    assert not at.exception
    assert at.session_state["last_result"]["service"] == "gas"


def test_streamlit_gas_preset_loads_rows():
    from config import GAS_PRESETS

    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    _switch_service(at, "Gaz")
    sb = next(sb for sb in at.selectbox if "Gaz preset" in (sb.label or ""))
    sb.set_value("Sentez Gazi (Syngas)")
    at.run()
    assert not at.exception
    loaded = at.session_state["gas_rows"]
    assert len(loaded) == len(GAS_PRESETS["Sentez Gazi (Syngas)"]["components"])
    assert sum(float(r["fraction_pct"]) for r in loaded) == pytest.approx(100.0)


def _set_number_input(at, key: str, value: float) -> None:
    at.run()
    next(n for n in at.number_input if n.key == key).set_value(value)


def test_streamlit_custom_composition_normalizes_to_100():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    _switch_service(at, "Gaz")
    at.session_state["gas_preset"] = "Özel (Custom)"
    at.session_state["gas_rows"] = [
        {"component": "Methane", "fraction_pct": 45.0},
        {"component": "Ethane", "fraction_pct": 45.0},
    ]
    at.run()
    assert at.session_state["gas_valid"] is False
    assert any("normalize" in (b.label or "") for b in at.button)
    next(b for b in at.button if "normalize" in (b.label or "")).click()
    at.run()
    assert at.session_state["gas_valid"] is True
    assert sum(float(row["fraction_pct"]) for row in at.session_state["gas_rows"]) == pytest.approx(100.0)
    assert at.session_state["last_result"]["service"] == "gas"


def test_streamlit_gas_preset_calculation_shows_result():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    _switch_service(at, "Gaz")
    sb = next(sb for sb in at.selectbox if "Gaz preset" in (sb.label or ""))
    sb.set_value("Doğal Gaz")
    at.run()
    for key, val in [("gas_flow_nm3h", 800.0), ("gas_p1", 8.0), ("gas_p2", 6.0), ("gas_temp_c", 20.0)]:
        _set_number_input(at, key, val)
    at.run()
    assert not at.exception
    markdown = " ".join([m.value for m in at.markdown if hasattr(m, "value")])
    assert "Gerekli Cv" in markdown
    assert at.session_state["last_result"]["service"] == "gas"


def test_streamlit_gas_invalid_composition_shows_error():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    _switch_service(at, "Gaz")
    at.session_state["gas_rows"] = [{"component": "Methane", "fraction_pct": 50.0}]
    at.run()
    assert at.session_state["gas_valid"] is False
    errors = [e.value for e in at.error]
    assert any("kompozisyonu geçersiz" in e for e in errors)
    assert at.session_state["last_result"] is None


def test_streamlit_steam_calculation_shows_metrics():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    _switch_service(at, "Buhar")
    for key, val in [("steam_flow_kgh", 1000.0), ("steam_p1", 8.0), ("steam_p2", 6.0), ("steam_temp_c", 170.0)]:
        _set_number_input(at, key, val)
    at.run()
    assert not at.exception
    markdown = " ".join([m.value for m in at.markdown if hasattr(m, "value")])
    assert "Gerekli Cv" in markdown
    assert at.session_state["last_result"]["service"] == "steam"


def test_streamlit_gas_scfh_unit_live_recalc():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    _switch_service(at, "Gaz")
    flow_sb = next(sb for sb in at.selectbox if sb.label == "Debi birimi")
    flow_sb.set_value("scfh (60 °F)")
    at.run()
    _set_number_input(at, "gas_flow_nm3h", 28300.0)
    at.run()
    assert not at.exception
    assert at.session_state["last_result"]["service"] == "gas"
    assert at.session_state["gas_flow_unit"] == "scfh (60 °F)"


def test_streamlit_thermal_expansion_section():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    next(b for b in at.button if "Termal genlesme" in (b.label or "")).click()
    at.run()
    metric_labels = [m.label for m in at.metric]
    assert any("Uzama" in label for label in metric_labels)
    assert any("Termal gerilme" in label for label in metric_labels)


def test_streamlit_gauge_units_keep_pv_absolute():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.session_state["liquid_pres_unit"] = "bar(g)"
    at.session_state["liquid_p1"] = 0.98675
    at.session_state["liquid_p2"] = 0.18675
    at.session_state["liquid_pv"] = 0.0317
    at.session_state["liquid_pc"] = 220.64
    at.session_state["liquid_source"] = "Custom"
    at.run()
    assert not at.exception

    cav_pv = next(n for n in at.number_input if n.key == "cav_pv_in")
    assert cav_pv.value == pytest.approx(0.0317, abs=1e-4)

    next(b for b in at.button if "Coklu Durum Boyutlandirma" in (b.label or "")).click()
    at.run()
    assert not at.exception
    multicase = at.session_state["last_multicase"]
    case = multicase.cases[1]
    assert case.p1_bar_a == pytest.approx(2.0, rel=1e-3)
    assert case.p2_bar_a == pytest.approx(1.2, rel=1e-3)
    detail = multicase.recommended.case_details["Normal"] if multicase.recommended else multicase.candidates[0].case_details["Normal"]
    assert detail.is_choked is False


def test_streamlit_preset_properties_refresh_on_temperature():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    pv_25 = float(at.session_state["liquid_pv"])
    _set_number_input(at, "liquid_temp_c", 150.0)
    at.run()
    assert not at.exception
    assert float(at.session_state["liquid_pv"]) > pv_25 * 10
    assert float(at.session_state["liquid_density"]) < 950.0


def test_streamlit_multicase_section():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    btn = next((b for b in at.button if "Coklu Durum Boyutlandirma" in (b.label or "")), None)
    assert btn is not None
    btn.click()
    at.run()
    assert not at.exception
    metric_labels = [m.label for m in at.metric]
    assert any("Turndown" in label for label in metric_labels)
    assert len(at.dataframe) > 0
    assert len(at.get("plotly_chart")) >= 2


def test_streamlit_multicase_liquid_uses_selected_units():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    next(sb for sb in at.selectbox if sb.label == "Basinc birimi").set_value("psi(a)")
    next(sb for sb in at.selectbox if sb.label == "Sicaklik birimi").set_value("°F")
    next(sb for sb in at.selectbox if sb.label == "Debi birimi").set_value("US gpm")
    at.run()
    for key, value in [
        ("liquid_p1", 116.0304),
        ("liquid_p2", 72.5190),
        ("liquid_temp_c", 77.0),
        ("liquid_flow_m3h", 110.0),
    ]:
        _set_number_input(at, key, value)
    for key, value in [("mc_norm_q", 110.0), ("mc_norm_p1", 116.0304), ("mc_norm_p2", 72.5190)]:
        _set_number_input(at, key, value)
    next(b for b in at.button if "Coklu Durum Boyutlandirma" in (b.label or "")).click()
    at.run()
    assert not at.exception
    case = at.session_state["last_multicase"].cases[1]
    assert case.flow == pytest.approx(24.98, rel=1e-3)
    assert case.p1_bar_a == pytest.approx(8.0, rel=1e-3)
    assert case.p2_bar_a == pytest.approx(5.0, rel=1e-3)
    assert case.temperature_c == pytest.approx(25.0, rel=1e-3)


def test_build_joule_thomson_report():
    from joule_thomson import calc_joule_thomson_drop
    from reporting import build_joule_thomson_report

    res = calc_joule_thomson_drop("Methane", 50.0, 10.0, 20.0)
    rep = build_joule_thomson_report(res)
    assert "Joule-Thomson & Gaz Hidrat Raporu" in rep
    assert "Methane" in rep
    assert "T1" in rep


def test_build_multicase_report():
    from multi_case import OperatingCase, size_multicase
    from reporting import build_multicase_report

    cases = [
        OperatingCase("Min", 15.0, 6.0, 4.0, 25.0),
        OperatingCase("Normal", 50.0, 6.0, 4.0, 25.0),
        OperatingCase("Max", 80.0, 5.8, 4.0, 25.0),
    ]
    fluid_data = {
        "density_kg_m3": 998.0,
        "vapor_pressure_bar_a": 0.023,
        "critical_pressure_bar_a": 220.64,
        "viscosity_pa_s": 0.001,
        "fl": 0.9,
    }
    res = size_multicase("liquid", cases, fluid_data)
    rep = build_multicase_report(res)
    assert "Multi-Case" in rep
    assert "Turndown" in rep
    assert "DN" in rep


def test_project_io_invalid_schema_version():
    import pytest

    from project_io import migrate_project_payload

    with pytest.raises(ValueError, match="gecersiz bir schema_version"):
        migrate_project_payload({"schema_version": 0})

    with pytest.raises(ValueError, match="gecersiz bir schema_version"):
        migrate_project_payload({"schema_version": "v1"})


def test_streamlit_advanced_sections_and_metrics():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    assert not at.exception

    metric_labels = [m.label for m in at.metric]
    assert "Emisyon Sınıfı" in metric_labels
    assert "Sızdırmazlık Sınırı" in metric_labels
    assert "Yangın Emniyeti" in metric_labels
    assert "PSV Arıza Tahliye Debisi" in metric_labels
    assert "Gövde Malzemesi" in metric_labels
    assert "Trim Malzemesi" in metric_labels
    assert "Mil Malzemesi" in metric_labels
    assert "Çalışma Açıklığı" in metric_labels
    assert "Kontrol Bölgesi" in metric_labels
    assert "Kazanç dCv/dh" in metric_labels
    assert "Otorite Değerlendirmesi" in metric_labels
    assert "Kazanç Oranı (Kmax/Kmin)" in metric_labels
    assert "Doğrusallık Durumu" in metric_labels
    assert "Dinamik Kazanç dQ/dh" in metric_labels
    assert "Kavitasyon İndeksi (σ)" in metric_labels
    assert "Kademe Sayısı" in metric_labels
    assert "Kavitasyon Durumu" in metric_labels
    assert "Gürültü Azaltma" in metric_labels
    assert "Açılma Süresi (t_open)" in metric_labels
    assert "Kapanma Süresi (t_close)" in metric_labels
    assert "Oda Hacmi" in metric_labels
    assert "Toplam Hava Tüketimi" in metric_labels

    _switch_service(at, "Gaz")
    assert not at.exception
    metric_labels_gas = [m.label for m in at.metric]
    assert "Cikis T2 (JT)" in metric_labels_gas
    assert "JT Katsayisi" in metric_labels_gas
    assert "Hidrat Sicakligi" in metric_labels_gas


def test_streamlit_gauge_pressure_caption():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    pres_sb = next(sb for sb in at.selectbox if sb.label == "Basinc birimi")
    pres_sb.set_value("bar(g)")
    at.run()
    assert not at.exception
    captions = [c.value for c in at.caption if hasattr(c, "value")]
    assert any("atmosfer basinciyla mutlak degere" in c for c in captions)


def test_streamlit_high_noise_shows_acoustic_mitigation():
    at = AppTest.from_file(str(APP_FILE), default_timeout=15)
    at.run()
    for key, val in [("liquid_p1", 50.0), ("liquid_p2", 1.0), ("liquid_flow_m3h", 100.0)]:
        _set_number_input(at, key, val)
    at.run()
    assert not at.exception
    warnings = [w.value for w in at.warning]
    assert any("85 dBA" in w for w in warnings)
    metric_labels = [m.label for m in at.metric]
    assert "Whisper Trim (-18 dBA)" in metric_labels
    assert "Boru Ceketi (-10 dBA)" in metric_labels


def test_streamlit_propane_severe_cavitation_shows_multistage():
    at = AppTest.from_file(str(APP_FILE), default_timeout=15)
    at.run()
    for key, val in [
        ("liquid_density", 500.0),
        ("liquid_pv", 8.5),
        ("liquid_pc", 42.5),
        ("liquid_mu", 0.00011),
        ("liquid_p1", 15.0),
        ("liquid_p2", 2.0),
        ("liquid_flow_m3h", 30.0),
    ]:
        _set_number_input(at, key, val)
    at.run()
    assert not at.exception
    info = " ".join(i.value for i in at.info if hasattr(i, "value"))
    assert "Önerilen Trim" in info
    markdown = " ".join(m.value for m in at.markdown if hasattr(m, "value"))
    assert "Kademe Başına Maks İzin Verilen" in markdown


def test_streamlit_liquid_coolprop_source():
    at = AppTest.from_file(str(APP_FILE), default_timeout=15)
    at.run()
    src = next(sb for sb in at.selectbox if sb.label == "Akiskan tanimi")
    src.set_value("CoolProp pure fluid")
    at.run()
    assert not at.exception
    captions = [c.value for c in at.caption if hasattr(c, "value")]
    assert any("Oto ozellikler" in c for c in captions)


def test_streamlit_reset_button_restores_defaults():
    at = AppTest.from_file(str(APP_FILE), default_timeout=10)
    at.run()
    next(sb for sb in at.selectbox if sb.label == "Debi birimi").set_value("US gpm")
    at.run()
    _set_number_input(at, "liquid_flow_m3h", 77.0)
    at.run()
    assert float(at.session_state["liquid_flow_m3h"]) == 77.0
    next(b for b in at.button if "Varsayılana Sıfırla" in (b.label or "")).click()
    at.run()
    assert not at.exception
    assert float(at.session_state["liquid_flow_m3h"]) == 25.0
    assert at.session_state["service"] == "Liquid"


def test_streamlit_history_deduplicates_identical_results():
    at = AppTest.from_file(str(APP_FILE), default_timeout=15)
    at.run()
    assert len(at.session_state["result_history"]) == 1
    at.run()
    assert len(at.session_state["result_history"]) == 1
    _set_number_input(at, "liquid_flow_m3h", 100.0)
    at.run()
    history = at.session_state["result_history"]
    assert len(history) == 2
    assert history[0]["p1"] == 8.0
    assert history[0]["flow"] == 100.0


def test_streamlit_3d_installed_characteristic_renders():
    at = AppTest.from_file(str(APP_FILE), default_timeout=15)
    at.run()
    assert not at.exception
    plotly_charts = at.get("plotly_chart")
    assert len(plotly_charts) >= 1


def test_streamlit_multicase_gas():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    _switch_service(at, "Gaz")
    next(b for b in at.button if "Coklu Durum Boyutlandirma" in (b.label or "")).click()
    at.run()
    assert not at.exception
    assert "last_multicase" in at.session_state
    assert len(at.get("plotly_chart")) >= 2


def test_streamlit_multicase_gas_kgh_uses_case_density():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    _switch_service(at, "Gaz")
    next(sb for sb in at.selectbox if sb.label == "Debi birimi").set_value("kg/h")
    at.run()
    for key, value in [
        ("mc_min_q", 1000.0),
        ("mc_norm_q", 1000.0),
        ("mc_max_q", 1000.0),
        ("mc_min_p1", 10.0),
        ("mc_max_p1", 6.0),
    ]:
        _set_number_input(at, key, value)
    next(b for b in at.button if "Coklu Durum Boyutlandirma" in (b.label or "")).click()
    at.run()
    assert not at.exception
    flows = [case.flow for case in at.session_state["last_multicase"].cases]
    assert len(flows) == 3
    assert max(flows) / min(flows) < 1.02


def test_streamlit_multicase_steam():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    _switch_service(at, "Buhar")
    next(b for b in at.button if "Coklu Durum Boyutlandirma" in (b.label or "")).click()
    at.run()
    assert not at.exception
    assert "last_multicase" in at.session_state
    assert len(at.get("plotly_chart")) >= 2


def test_streamlit_gas_z_sensitivity_panel():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    _switch_service(at, "Gaz")
    next(c for c in at.checkbox if c.key == "z_sens_enabled").set_value(True)
    at.run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "Cv (Z-0.05)" in labels
    assert "Cv (Z+0.05)" in labels


def test_streamlit_gas_joule_thomson_hydrate_risk():
    at = AppTest.from_file(str(APP_FILE), default_timeout=20)
    at.run()
    _switch_service(at, "Gaz")
    for key, val in [("gas_p1", 100.0), ("gas_p2", 20.0), ("gas_temp_c", 20.0)]:
        _set_number_input(at, key, val)
    at.run()
    assert not at.exception
    errors = [e.value for e in at.error]
    assert any("hidrat" in e.lower() for e in errors)


def test_build_valve_3d_figure_has_mesh_traces():
    from valve_3d import build_valve_figure

    fig = build_valve_figure(50.0)
    assert len(fig.data) >= 4
    assert all(trace.type == "mesh3d" for trace in fig.data)
    assert all(trace.x and trace.i for trace in fig.data)


def test_build_valve_3d_figure_cutaway_xray_and_flow_modes():
    from valve_3d import build_valve_figure

    solid = build_valve_figure(100.0, "globe")
    cutaway = build_valve_figure(100.0, "globe", view_mode="cutaway", opening_pct=65.0, show_flow=True, flow_regime="danger")
    xray = build_valve_figure(100.0, "ball", view_mode="xray", opening_pct=80.0, show_flow=True)

    solid_body = next(tr for tr in solid.data if tr.name == "Gövde")
    cut_body = next(tr for tr in cutaway.data if tr.name == "Gövde")
    assert len(cut_body.i) < len(solid_body.i)
    assert any(tr.name == "İç Klape" for tr in cutaway.data)
    assert any(tr.type == "scatter3d" for tr in cutaway.data)

    xray_body = next(tr for tr in xray.data if tr.name == "Gövde")
    assert xray_body.opacity == pytest.approx(0.24)
    for vtype in ("butterfly", "angle_cage"):
        fig = build_valve_figure(80.0, vtype, view_mode="cutaway", opening_pct=50.0, show_flow=True)
        assert any(tr.type == "scatter3d" for tr in fig.data)



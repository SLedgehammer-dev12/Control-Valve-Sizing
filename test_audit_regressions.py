import math

from fastapi.testclient import TestClient

from actuator_sizing import ACTUATOR_CATALOG, select_actuator
from api import app
from joule_thomson import calc_joule_thomson_drop
from reporting import _pdf_safe, build_pdf_report
from safety_piping import calc_wide_open_relief_capacity
from valve_sizing import LiquidSizingInput, size_liquid_valve
from vendor_catalog import find_catalog_matches

client = TestClient(app)


def test_psv_relief_steam_and_gas_constants():
    steam_res = calc_wide_open_relief_capacity(
        "steam", 100.0, 12.0, 8.0, {"density_kg_m3": 5.591, "xt": 0.72, "specific_heat_ratio": 1.3},
    )
    assert 8000.0 < steam_res.wide_open_flow_rate < 12500.0

    gas_res = calc_wide_open_relief_capacity(
        "gas", 100.0, 10.0, 8.0,
        {"molecular_weight": 28.96, "temperature_c": 20.0, "z": 1.0, "specific_heat_ratio": 1.4, "xt": 0.72},
    )
    assert 8500.0 < gas_res.wide_open_flow_rate < 10000.0


def test_joule_thomson_turkish_natural_gas_alias():
    res = calc_joule_thomson_drop("Doğal Gaz", 80.0, 15.0, 15.0)
    assert res.hydrate_risk is True
    assert res.t2_c < 0.0


def test_actuator_selection_uses_min_open_close_thrust():
    first_key = next(iter(ACTUATOR_CATALOG))
    act = ACTUATOR_CATALOG[first_key]
    low = min(act.thrust_open_n, act.thrust_close_n)
    high = max(act.thrust_open_n, act.thrust_close_n)
    if high > low:
        res = select_actuator((low + high) / 2.0, valve_stroke_mm=10.0, actuator_key=first_key)
        assert res["selected"] is False


def test_quick_opening_catalog_match_inverse():
    matches = find_catalog_matches(50.0, design_margin_pct=0.0, flow_characteristic="quick_opening")
    assert matches
    m = matches[0]
    expected = ((50.0 / m.rated_cv) ** 2) * 100.0
    assert math.isclose(m.opening_pct, expected, rel_tol=1e-3)


def test_pdf_safe_handles_symbols_and_build_pdf():
    cleaned = _pdf_safe("⚠️ ΔP=2.0 σ=1.5 ρ=998 ≥1 ≤2 — ok")
    assert "[!]" in cleaned
    res = size_liquid_valve(
        LiquidSizingInput(
            flow_m3h=25.0,
            inlet_pressure_bar_a=8.0,
            outlet_pressure_bar_a=5.0,
            density_kg_m3=998.0,
            vapor_pressure_bar_a=0.023,
            critical_pressure_bar_a=220.64,
            viscosity_pa_s=0.00089,
            fl=0.9,
            fd=1.0,
            temperature_c=45.0,
        )
    )
    pdf_bytes = build_pdf_report("liquid", {"Fluid": "Water"}, res)
    assert pdf_bytes[:4] == b"%PDF"


def test_api_isa20_uses_actual_sizing_values():
    sizing_resp = client.post(
        "/api/size/liquid",
        json={
            "flow_value": 42.5,
            "flow_unit": "m3h",
            "p1_value": 14.0,
            "p2_value": 6.0,
            "pressure_unit": "bar_a",
            "temperature_value": 65.0,
            "temperature_unit": "C",
            "density_kg_m3": 980.0,
            "vapor_pressure_value": 0.25,
            "critical_pressure_value": 220.64,
            "viscosity_pa_s": 0.00043,
            "vendor": "fisher_globe_eqpct",
            "characteristic": "equal_percentage",
        },
    )
    assert sizing_resp.status_code == 200
    sizing_data = sizing_resp.json()

    isa_resp = client.post(
        "/api/report/isa20",
        json={
            "service_type": "Liquid",
            "fluid_name": "Water",
            "sizing_result": sizing_data,
        },
    )
    assert isa_resp.status_code == 200
    md = isa_resp.json()["markdown"]
    assert "42.5" in md
    assert "14.00" in md
    assert "6.00" in md
    assert "65.0" in md


def test_api_bounds_and_large_dn_mesh():
    assert client.get("/api/valve-mesh?dn=500").status_code == 200
    assert client.post("/api/flow-simulation-2d", json={"nx": 5000, "ny": 5000}).status_code in {400, 422}
    assert client.post(
        "/api/flow-simulation-2d",
        content='{"p1_bar": NaN}',
        headers={"Content-Type": "application/json"},
    ).status_code in {400, 422}
    gas_ovf = client.post(
        "/api/size/gas",
        json={
            "flow_value": 1e308,
            "flow_unit": "nm3h",
            "p1_value": 10.0,
            "p2_value": 5.0,
            "pressure_unit": "bar_a",
            "temperature_value": 20.0,
            "temperature_unit": "C",
            "gas_preset": "Air",
            "vendor": "fisher_globe_eqpct",
            "characteristic": "equal_percentage",
        },
    )
    assert gas_ovf.status_code == 400

import math

import pytest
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


def test_isa20_psv_uses_actual_gas_mw_and_steam_density():
    from datasheet_isa20 import build_isa20_datasheet
    from valve_sizing import GasSizingInput, SteamSizingInput, size_gas_valve, size_steam_valve

    h2_res = size_gas_valve(
        GasSizingInput(
            flow_nm3h=5000.0,
            inlet_pressure_bar_a=20.0,
            outlet_pressure_bar_a=10.0,
            temperature_c=25.0,
            molecular_weight=2.016,
            specific_heat_ratio=1.41,
            z=1.01,
            viscosity_pa_s=8.9e-6,
        )
    )
    air_res = size_gas_valve(
        GasSizingInput(
            flow_nm3h=5000.0,
            inlet_pressure_bar_a=20.0,
            outlet_pressure_bar_a=10.0,
            temperature_c=25.0,
            molecular_weight=28.96,
            specific_heat_ratio=1.40,
            z=1.0,
            viscosity_pa_s=1.8e-5,
        )
    )
    h2_sheet = build_isa20_datasheet("FCV-1", "H2", "2-P-1", "PID-1", service_type="gas", fluid_name="Hydrogen", sizing_result=h2_res)
    air_sheet = build_isa20_datasheet("FCV-2", "Air", "2-P-2", "PID-1", service_type="gas", fluid_name="Air", sizing_result=air_res)
    h2_psv_line = next(n for n in h2_sheet.engineering_notes if "PSV Load" in n)
    air_psv_line = next(n for n in air_sheet.engineering_notes if "PSV Load" in n)
    assert h2_psv_line != air_psv_line

    steam_res = size_steam_valve(
        SteamSizingInput(
            flow_kg_h=5000.0,
            inlet_pressure_bar_a=100.0,
            outlet_pressure_bar_a=50.0,
            temperature_c=450.0,
        )
    )
    steam_sheet = build_isa20_datasheet("FCV-3", "Steam", "4-P-3", "PID-1", service_type="steam", fluid_name="Steam", sizing_result=steam_res)
    steam_psv = next(n for n in steam_sheet.engineering_notes if "PSV Load" in n)
    assert "kg/h" in steam_psv


def test_steam_subcooled_and_supercritical_stability():
    from valve_sizing import SteamSizingInput, size_steam_valve

    sub_res = size_steam_valve(
        SteamSizingInput(flow_kg_h=1000.0, inlet_pressure_bar_a=10.0, outlet_pressure_bar_a=5.0, temperature_c=150.0)
    )
    assert sub_res.required_cv > 1.0
    assert sub_res.extra["density"] < 20.0

    sc_res = size_steam_valve(
        SteamSizingInput(flow_kg_h=5000.0, inlet_pressure_bar_a=250.0, outlet_pressure_bar_a=180.0, temperature_c=374.0)
    )
    assert sc_res.required_cv > 0.0

    with pytest.raises(ValueError):
        size_steam_valve(
            SteamSizingInput(
                flow_kg_h=1000.0,
                inlet_pressure_bar_a=10.0,
                outlet_pressure_bar_a=5.0,
                temperature_c=200.0,
                fp=0.0,
            )
        )


def test_sphere_and_cylinder_3d_normals_and_manifold():
    from valve_3d import _cylinder, _sphere

    x, y, z, i, j, k = _sphere((0.0, 0.0, 0.0), 1.0, rings=10, segments=16)
    assert len(i) == len(j) == len(k)
    for a, b, c in zip(i, j, k, strict=True):
        ax, ay, az = x[a], y[a], z[a]
        bx, by, bz = x[b], y[b], z[b]
        cx, cy, cz = x[c], y[c], z[c]
        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        area2 = (nx * nx + ny * ny + nz * nz) ** 0.5
        assert area2 > 1e-8
        mx, my, mz = (ax + bx + cx) / 3.0, (ay + by + cy) / 3.0, (az + bz + cz) / 3.0
        assert nx * mx + ny * my + nz * mz > 0.0

    cx_l, cy_l, cz_l, ci, cj, ck = _cylinder((0.0, 0.0, 0.0), (0.0, 0.0, 2.0), 0.5, segments=12)
    assert len(ci) > 0
    last_a, last_b, last_c = ci[-1], cj[-1], ck[-1]
    u1x, u1y = cx_l[last_b] - cx_l[last_a], cy_l[last_b] - cy_l[last_a]
    v1x, v1y = cx_l[last_c] - cx_l[last_a], cy_l[last_c] - cy_l[last_a]
    assert (u1x * v1y - u1y * v1x) > 0.0


def test_project_io_rejects_nested_nan_and_api_report_400():
    from project_io import load_project_json

    bad_json = (
        '{"schema_version": 2, "service": "gas", "data": {'
        '"gas_flow_nm3h": 100, "gas_p1": 10, "gas_p2": 5, "gas_temp_c": 20, '
        '"gas_rows": [{"component": "Methane", "fraction_pct": NaN}]}}'
    )
    with pytest.raises(ValueError):
        load_project_json(bad_json)

    resp = client.post("/api/report/markdown", json={"service": "liquid", "sizing_result": {"bad": 1}})
    assert resp.status_code == 400


def test_valve_selection_derating_and_pure_state_cache_isolation():
    from fluid_properties import get_pure_fluid_state
    from valve_selection import build_valve_spec

    spec_hot = build_valve_spec("steam", 10.0, temperature_c=460.0, material_group="WCB")
    assert spec_hot["rating_adequate"] is False
    assert spec_hot["rating_warnings"]

    spec_cryo = build_valve_spec("gas", 10.0, temperature_c=-100.0, material_group="WCB")
    assert spec_cryo["rating_adequate"] is False

    s1 = get_pure_fluid_state("Water", 10.0, 25.0)
    orig_d = s1["density_kg_m3"]
    s1["density_kg_m3"] = -999.0
    s2 = get_pure_fluid_state("Water", 10.0, 25.0)
    assert s2["density_kg_m3"] == orig_d


def test_coverage_for_audit_branches():
    from app_web import _cv_margin_surface, _pressure_min_value
    from two_phase import two_phase_density_homogeneous
    from valve_sizing import SteamSizingInput, size_steam_valve
    from vendor_catalog import get_vendor_definition

    assert _pressure_min_value("psi_g") == pytest.approx(-14.69)
    assert _pressure_min_value("kPa_g") == pytest.approx(-101.325)
    assert _pressure_min_value("MPa_g") == pytest.approx(-0.1013)
    assert _pressure_min_value("bar_g") == pytest.approx(-1.013)
    assert _pressure_min_value("bar_a") == pytest.approx(0.001)

    openings, margins, grid = _cv_margin_surface(
        25.0, 10.0, 5.0, 998.0, 0.023, 220.64, 0.00089, 0.9, 1.0, 50.0, 50.0, "equal_percentage", base_flow_m3h=20.0
    )
    assert len(openings) == 21 and len(margins) == 6 and len(grid) == 6
    _, _, grid_default = _cv_margin_surface(
        25.0, 10.0, 5.0, 998.0, 0.023, 220.64, 0.00089, 0.9, 1.0, 50.0, 50.0, "equal_percentage"
    )
    assert len(grid_default) == 6

    vdef = get_vendor_definition("fisher_globe_eqpct")
    assert "xT" in vdef.to_meta("steam")
    assert "FL" in vdef.to_meta("liquid")
    assert "xT" in vdef.to_meta("gas")

    assert two_phase_density_homogeneous(0.5, 900.0, 0.0) == 900.0
    assert two_phase_density_homogeneous(0.5, 0.0, 5.0) == 5.0

    with pytest.raises(ValueError):
        size_liquid_valve(
            LiquidSizingInput(
                flow_m3h=10.0,
                inlet_pressure_bar_a=10.0,
                outlet_pressure_bar_a=5.0,
                density_kg_m3=998.0,
                vapor_pressure_bar_a=0.023,
                critical_pressure_bar_a=220.64,
                viscosity_pa_s=0.001,
                fl=1.2,
            )
        )
    with pytest.raises(ValueError):
        size_steam_valve(
            SteamSizingInput(flow_kg_h=1000.0, inlet_pressure_bar_a=10.0, outlet_pressure_bar_a=5.0, temperature_c=200.0, fl=1.2)
        )
    jt_pr = calc_joule_thomson_drop("Methane", 50.0, 10.0, 25.0, gas_model="pr")
    assert jt_pr.t2_c < 25.0
    jt_h2 = calc_joule_thomson_drop("Sentez-Unknown-H2", 50.0, 10.0, 25.0)
    assert jt_h2.t2_c >= 25.0


def test_audit_phase1_phase2_api_and_thermodynamics():
    from api import _evaluate_two_phase_gas, _evaluate_two_phase_liquid, _evaluate_two_phase_steam
    from valve_3d import build_valve_figure
    from vendor_catalog import get_vendor_options

    f2d = client.post(
        "/api/flow-simulation-2d",
        json={
            "d1_mm": 50.0,
            "d2_mm": 50.0,
            "dn_mm": 50.0,
            "p1_bar": 10.0,
            "p2_bar": 5.0,
            "pv_bar": 0.023,
            "density_kg_m3": 998.0,
            "flow_rate_m3_h": 25.0,
            "opening_pct": 65.0,
            "valve_type": "angle_cage",
        },
    )
    assert f2d.status_code == 200
    assert f2d.json()["summary"]["valve_type"] == "angle_cage"

    tp_liq = _evaluate_two_phase_liquid(
        p1_bar=10.0,
        p2_bar=4.5,
        pv_bar=0.023,
        temperature_c=25.0,
        density_kg_m3=998.0,
        flow_m3h=20.0,
        required_cv=15.0,
        valve_dn_mm=50.0,
        fl=0.90,
    )
    assert not tp_liq["is_flashing"]
    assert "Flashing" not in tp_liq["regime"]

    tp_stm = _evaluate_two_phase_steam(p1_bar=10.0, p2_bar=5.0, temperature_c=179.0)
    assert tp_stm["quality_x"] > 0.95

    h2_res = client.post(
        "/api/size/gas",
        json={
            "flow_value": 500.0,
            "flow_unit": "nm3h",
            "pressure_unit": "bar_a",
            "p1_value": 20.0,
            "p2_value": 5.0,
            "temperature_value": 25.0,
            "temperature_unit": "C",
            "gas_preset": "Hidrojen",
            "gas_model": "auto",
        },
    )
    assert h2_res.status_code == 200
    assert h2_res.json()["temperature_outlet_c"] > 25.0

    nh3_res = client.post(
        "/api/size/gas",
        json={
            "flow_value": 300.0,
            "flow_unit": "nm3h",
            "pressure_unit": "bar_a",
            "p1_value": 6.0,
            "p2_value": 4.0,
            "temperature_value": 35.0,
            "temperature_unit": "C",
            "gas_preset": "Amonyak",
            "gas_model": "ideal",
        },
    )
    assert nh3_res.status_code == 200
    assert "AH" in nh3_res.json()["valve_spec"]["packing_standard"]

    bfly_vendor = next(k for k in get_vendor_options() if "bfly" in k or "butterfly" in k)
    mc_payload = {
        "service": "liquid",
        "cases": [
            {"name": "Min", "flow": 5.0, "p1_bar_a": 10.0, "p2_bar_a": 2.0, "temperature_c": 25.0},
            {"name": "Max", "flow": 40.0, "p1_bar_a": 10.0, "p2_bar_a": 2.0, "temperature_c": 25.0},
        ],
        "base_fluid_data": {"density_kg_m3": 998.0, "vapor_pressure_bar_a": 0.023, "critical_pressure_bar_a": 220.64},
        "vendor": bfly_vendor,
    }
    mc_bfly = client.post("/api/size/multi-case", json=mc_payload)
    assert mc_bfly.status_code == 200
    mc_globe = client.post("/api/size/multi-case", json={**mc_payload, "vendor": "fisher_globe_eqpct"})
    assert mc_globe.status_code == 200
    assert mc_bfly.json()["candidates"][0]["valve"]["cv_rated"] != mc_globe.json()["candidates"][0]["valve"]["cv_rated"]
    assert (
        mc_bfly.json()["candidates"][0]["case_details"]["Max"]["required_cv"]
        != mc_globe.json()["candidates"][0]["case_details"]["Max"]["required_cv"]
    )

    mesh_bfly = client.get("/api/valve-mesh?dn=100&valve_type=butterfly")
    assert mesh_bfly.status_code == 200
    assert "Klape/Disk" in {p["name"] for p in mesh_bfly.json()["parts"]}
    mesh_ball = client.get("/api/valve-mesh?dn=100&valve_type=ball")
    assert mesh_ball.status_code == 200
    assert "Küresel Klape" in {p["name"] for p in mesh_ball.json()["parts"]}
    mesh_angle = client.get("/api/valve-mesh?dn=100&valve_type=angle_cage")
    assert mesh_angle.status_code == 200
    assert "Kafes" in {p["name"] for p in mesh_angle.json()["parts"]}
    assert len(build_valve_figure(100.0, valve_type="butterfly").data) == len(mesh_bfly.json()["parts"])

    tp_meth = _evaluate_two_phase_liquid(
        p1_bar=8.0,
        p2_bar=0.5,
        pv_bar=1.5,
        temperature_c=65.0,
        density_kg_m3=750.0,
        flow_m3h=25.0,
        required_cv=20.0,
        valve_dn_mm=50.0,
        fl=0.90,
        fluid_name="Methanol",
    )
    assert tp_meth["is_flashing"]
    tp_inlet = _evaluate_two_phase_liquid(
        p1_bar=8.0,
        p2_bar=2.0,
        pv_bar=1.5,
        temperature_c=65.0,
        density_kg_m3=750.0,
        flow_m3h=25.0,
        required_cv=20.0,
        valve_dn_mm=50.0,
        fl=0.90,
        fluid_name="Methanol",
        inlet_quality_x=0.1,
    )
    assert tp_inlet["quality_x"] == 0.1
    tp_cav = _evaluate_two_phase_liquid(
        p1_bar=10.0,
        p2_bar=2.0,
        pv_bar=1.0,
        temperature_c=25.0,
        density_kg_m3=998.0,
        flow_m3h=25.0,
        required_cv=20.0,
        valve_dn_mm=50.0,
        fl=0.90,
    )
    assert tp_cav["sigma"] < 1.5
    tp_gas_dry = _evaluate_two_phase_gas(5.0, 4.0, 25.0, "Air", {"average_molecular_weight": 28.97}, gas_model="ideal")
    assert tp_gas_dry["is_condensing"] is False
    tp_gas_hyd = _evaluate_two_phase_gas(
        80.0,
        15.0,
        5.0,
        "Doğal Gaz",
        {"specific_gravity": 0.65},
        composition=[{"component": "Methane", "fraction_pct": 85.0}, {"component": "Propane", "fraction_pct": 15.0}],
        composition_basis="mass",
    )
    assert tp_gas_hyd["enabled"] is True


def test_audit_phase2_engine_and_reporting():
    from datasheet_isa20 import build_isa20_datasheet
    from fluid_properties import evaluate_gas_phase_state, evaluate_liquid_preset
    from packing_emissions import recommend_packing_system
    from two_phase import cavitation_severity
    from valve_selection import derated_mawp_bar, recommend_alloy_material

    sample = {
        "required_cv": 35.0,
        "required_kv": 30.2,
        "valve_dn_mm": 50,
        "valve_inch": '2"',
        "rated_cv": 55.0,
        "rated_kv": 47.6,
        "delta_p_bar": 3.0,
        "opening_percent": 65.0,
        "is_choked": False,
        "design_margin_pct": 15.0,
        "flow_characteristic": "equal_percentage",
        "velocity": {"pipe_out_m_s": 2.1},
        "intermediate_values": {"FL_valve_only": 0.9, "Pv_bar": 0.023, "Pc_bar": 220.64, "Z": 0.95, "k": 1.3},
        "extra": {"p1": 10.0, "p2": 7.0, "flow": 25.0, "density": 998.0, "temperature_c": 25.0},
        "valve_spec": {"pressure_class_recommended": "CL300"},
    }
    for lower_srv, upper_srv in (("gas", "Gas"), ("liquid", "Liquid"), ("steam", "Steam")):
        low_notes = build_isa20_datasheet("CV-1", "Test", "L-1", "PID-1", lower_srv, "Water", sample).engineering_notes
        up_notes = build_isa20_datasheet("CV-1", "Test", "L-1", "PID-1", upper_srv, "Water", sample).engineering_notes
        assert low_notes == up_notes

    liq_res = size_liquid_valve(
        LiquidSizingInput(
            flow_m3h=25.0,
            inlet_pressure_bar_a=8.0,
            outlet_pressure_bar_a=5.0,
            density_kg_m3=998.0,
            vapor_pressure_bar_a=0.023,
            critical_pressure_bar_a=220.64,
            viscosity_pa_s=0.00089,
            fl=0.90,
        )
    )
    pdf_bytes = build_pdf_report("liquid", {"density_kg_m3": 998.0}, liq_res)
    assert pdf_bytes.startswith(b"%PDF")

    assert derated_mawp_bar("CL300", 435.0, material_group="WCB") == 0.0
    assert derated_mawp_bar("CL300", 700.0, material_group="WC6") == 0.0
    assert recommend_alloy_material("liquid", "Hydrochloric Acid", 40.0).nace_compliant is False
    assert recommend_packing_system("liquid", "Hydrochloric Acid", 40.0, 5.0).nace_mr0175_compliant is False

    assert cavitation_severity(1.80, fl=0.60) != "Flashing / tam kavitasyon"
    assert evaluate_gas_phase_state("Karbondioksit", 80.0, 31.0)["is_condensed"] is False
    assert evaluate_liquid_preset("Water", 1.0, 400.0)["phase_diagnostic"]["is_boiled_at_inlet"] is True


def test_audit_phase3_launcher_and_project_io(monkeypatch):
    import sys

    import app_web_launcher
    from project_io import validate_project_payload

    port = app_web_launcher._find_free_port(start_port=18501, max_tries=5)
    assert isinstance(port, int) and port > 0

    monkeypatch.setitem(sys.modules, "tkinter", None)
    assert app_web_launcher._run_mini_gui("http://127.0.0.1:8501", lambda: None) is False

    bad_payload = {
        "project_type": "control_valve_sizing",
        "service": "gas",
        "data": {
            "gas_flow_nm3h": 800.0,
            "gas_p1": 8.0,
            "gas_p2": 6.0,
            "gas_rows": [{"component": "Methane", "fraction_pct": float("nan")}],
        },
    }
    with pytest.raises(ValueError, match="sonlu"):
        validate_project_payload(bad_payload)

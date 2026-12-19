"""Tests for flow_2d_model module."""

from flow_2d_model import Flow2DSimulationResult, simulate_flow_2d


def test_simulate_flow_2d_nominal_liquid():
    res = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=8.0,
        p2_bar=5.0,
        pv_bar=0.023,
        density_kg_m3=998.0,
        flow_rate_m3_h=25.0,
        opening_pct=70.0,
        fl=0.90,
    )
    assert isinstance(res, Flow2DSimulationResult)
    # Check physical velocities
    assert 2.0 < res.summary.inlet_velocity_m_s < 5.0
    assert res.summary.vena_contracta_velocity_m_s > res.summary.inlet_velocity_m_s
    assert res.summary.outlet_velocity_m_s == res.summary.inlet_velocity_m_s
    # Pressures
    assert res.summary.p1_bar == 8.0
    assert res.summary.p2_bar == 5.0
    assert res.summary.p_vc_bar < 5.0
    assert not res.summary.is_cavitating
    assert not res.summary.is_flashing
    # Geometry
    assert len(res.geometry.top_wall) >= 5
    assert len(res.geometry.plug) >= 4
    # Grid
    assert res.grid.nx == 140
    assert res.grid.ny == 50
    assert len(res.grid.u) == 50
    assert len(res.grid.u[0]) == 140
    # Streamline seeds
    assert len(res.streamline_seeds) == 13


def test_simulate_flow_2d_cavitation_detection():
    # Severe pressure drop below vapor pressure
    res = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=6.0,
        p2_bar=1.2,
        pv_bar=1.0,
        density_kg_m3=998.0,
        flow_rate_m3_h=30.0,
        opening_pct=85.0,
        fl=0.85,
    )
    assert res.summary.is_cavitating is True
    # Verify cavitation cells exist in the grid (cell_type == 3)
    found_cav_cell = any(3 in row for row in res.grid.cell_type)
    assert found_cav_cell is True


def test_simulate_flow_2d_flashing():
    # Outlet pressure below vapor pressure
    res = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=5.0,
        p2_bar=0.8,
        pv_bar=1.0,
        density_kg_m3=998.0,
        flow_rate_m3_h=25.0,
        opening_pct=60.0,
        fl=0.90,
    )
    assert res.summary.is_flashing is True


def test_simulate_flow_2d_gas_choked_mach():
    # Gas service under choked conditions
    res = simulate_flow_2d(
        d1_mm=80.0,
        d2_mm=80.0,
        dn_mm=80.0,
        p1_bar=10.0,
        p2_bar=2.0,
        pv_bar=0.0,
        density_kg_m3=15.0,
        flow_rate_m3_h=2000.0,
        opening_pct=90.0,
        fl=0.85,
        is_choked=True,
        fluid_type="gas",
        sonic_velocity_m_s=340.0,
    )
    assert res.summary.is_choked is True
    assert res.summary.max_mach >= 0.5


def test_simulate_flow_2d_plug_opening_effect():
    # At 20% opening, throat velocity is higher than at 90% opening for same flow
    res_low = simulate_flow_2d(
        d1_mm=50.0, d2_mm=50.0, dn_mm=50.0,
        p1_bar=8.0, p2_bar=5.0, pv_bar=0.02, density_kg_m3=1000.0,
        flow_rate_m3_h=20.0, opening_pct=20.0, fl=0.90,
    )
    res_high = simulate_flow_2d(
        d1_mm=50.0, d2_mm=50.0, dn_mm=50.0,
        p1_bar=8.0, p2_bar=5.0, pv_bar=0.02, density_kg_m3=1000.0,
        flow_rate_m3_h=20.0, opening_pct=90.0, fl=0.90,
    )
    assert res_low.summary.throat_velocity_m_s > res_high.summary.throat_velocity_m_s


def test_simulate_flow_2d_different_pipe_sizes():
    # D1 = 80mm, D2 = 50mm (contraction)
    res = simulate_flow_2d(
        d1_mm=80.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=6.0,
        p2_bar=4.0,
        pv_bar=0.02,
        density_kg_m3=1000.0,
        flow_rate_m3_h=30.0,
        opening_pct=60.0,
    )
    assert res.summary.outlet_velocity_m_s > res.summary.inlet_velocity_m_s


def test_simulate_flow_2d_edge_cases():
    # Handles near-zero or extreme inputs gracefully without ZeroDivisionError
    res = simulate_flow_2d(
        d1_mm=0.0,
        d2_mm=0.0,
        dn_mm=0.0,
        p1_bar=0.0,
        p2_bar=10.0,
        pv_bar=-5.0,
        density_kg_m3=0.0,
        flow_rate_m3_h=0.0,
        opening_pct=0.0,
    )
    assert res.summary.inlet_velocity_m_s >= 0.0
    assert res.summary.p1_bar >= 0.01


def test_simulate_flow_2d_butterfly():
    res = simulate_flow_2d(
        d1_mm=80.0,
        d2_mm=80.0,
        dn_mm=80.0,
        p1_bar=6.0,
        p2_bar=4.5,
        pv_bar=0.02,
        density_kg_m3=1000.0,
        flow_rate_m3_h=50.0,
        opening_pct=65.0,
        valve_type="butterfly",
    )
    assert res.summary.valve_type == "butterfly"
    assert len(res.geometry.plug) == 4
    assert res.summary.vena_contracta_velocity_m_s > res.summary.inlet_velocity_m_s


def test_simulate_flow_2d_ball():
    res = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=8.0,
        p2_bar=5.0,
        pv_bar=0.02,
        density_kg_m3=1000.0,
        flow_rate_m3_h=25.0,
        opening_pct=45.0,
        valve_type="ball",
    )
    assert res.summary.valve_type == "ball"
    assert len(res.geometry.plug) == 5


def test_simulate_flow_2d_angle_cage():
    res = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=12.0,
        p2_bar=4.0,
        pv_bar=0.02,
        density_kg_m3=1000.0,
        flow_rate_m3_h=30.0,
        opening_pct=75.0,
        valve_type="angle_cage",
    )
    assert res.summary.valve_type == "angle_cage"
    assert res.summary.is_cavitating is False


def test_flow_2d_plug_kinematics_monotonic_and_flange_coords():
    for vtype in ("globe", "angle_cage"):
        tips = []
        for op in (10.0, 50.0, 90.0):
            res = simulate_flow_2d(
                d1_mm=50.0,
                d2_mm=50.0,
                dn_mm=50.0,
                p1_bar=10.0,
                p2_bar=5.0,
                pv_bar=0.023,
                density_kg_m3=998.0,
                flow_rate_m3_h=20.0,
                opening_pct=op,
                valve_type=vtype,
            )
            tips.append(res.geometry.plug[2][1])
            assert res.geometry.x_flange_in_mm < 0.0
            assert res.geometry.x_flange_out_mm > 0.0
        assert tips[0] < tips[1] < tips[2]


def test_flow_2d_gas_choked_physics_and_aliases():
    res_gas = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=20.0,
        p2_bar=4.0,
        pv_bar=0.0,
        density_kg_m3=15.0,
        flow_rate_m3_h=80.0,
        opening_pct=70.0,
        fl=0.90,
        is_choked=True,
        fluid_type="gas",
        sonic_velocity_m_s=420.0,
    )
    assert res_gas.summary.p_vc_bar > 1.0
    assert res_gas.summary.outlet_velocity_m_s > res_gas.summary.inlet_velocity_m_s
    assert not res_gas.summary.is_cavitating
    assert not res_gas.summary.is_flashing
    assert res_gas.summary.fluid_type == "gas"
    assert res_gas.summary.pv_bar == 0.0

    for raw, canonical in (("vport", "ball"), ("eccentric", "ball"), ("angle", "angle_cage")):
        res_alias = simulate_flow_2d(
            d1_mm=50.0,
            d2_mm=50.0,
            dn_mm=50.0,
            p1_bar=8.0,
            p2_bar=5.0,
            pv_bar=0.02,
            density_kg_m3=998.0,
            flow_rate_m3_h=20.0,
            opening_pct=60.0,
            valve_type=raw,
        )
        assert res_alias.summary.valve_type == canonical
        assert res_alias.summary.fluid_type == "liquid"
        assert res_alias.summary.pv_bar == 0.02


def test_flow_2d_smooth_transitions_across_flanges():
    for vtype in ("globe", "butterfly", "ball", "angle_cage"):
        res = simulate_flow_2d(
            d1_mm=80.0,
            d2_mm=80.0,
            dn_mm=50.0,
            p1_bar=8.0,
            p2_bar=5.0,
            pv_bar=0.023,
            density_kg_m3=998.0,
            flow_rate_m3_h=25.0,
            opening_pct=65.0,
            valve_type=vtype,
        )
        xs = res.grid.xs
        flange_indices = []
        for x_target in (res.geometry.x_flange_in_mm, res.geometry.x_flange_out_mm):
            nearest_i = min(range(len(xs)), key=lambda idx: abs(xs[idx] - x_target))
            flange_indices.extend([max(1, nearest_i - 1), nearest_i, min(len(xs) - 1, nearest_i + 1)])

        v_scale = max(1.0, res.summary.vena_contracta_velocity_m_s)
        p_span = max(0.1, res.summary.p1_bar - res.summary.min_pressure_bar)
        for i in set(flange_indices):
            for j in range(res.grid.ny):
                if res.grid.cell_type[j][i] != 0 and res.grid.cell_type[j][i - 1] != 0:
                    dv = abs(res.grid.v_mag[j][i] - res.grid.v_mag[j][i - 1])
                    dp = abs(res.grid.p[j][i] - res.grid.p[j][i - 1])
                    assert dv / v_scale < 0.22
                    assert dp / p_span < 0.18

    res_steam = simulate_flow_2d(
        d1_mm=80.0,
        d2_mm=100.0,
        dn_mm=50.0,
        p1_bar=15.0,
        p2_bar=4.0,
        pv_bar=0.0,
        density_kg_m3=7.5,
        flow_rate_m3_h=120.0,
        opening_pct=70.0,
        is_choked=True,
        fluid_type="steam",
        sonic_velocity_m_s=480.0,
    )
    assert res_steam.summary.fluid_type == "steam"
    assert res_steam.summary.outlet_velocity_m_s > res_steam.summary.inlet_velocity_m_s


def test_flow_2d_vortex_rotation_and_cores():
    for vtype in ("globe", "ball"):
        res = simulate_flow_2d(
            d1_mm=50.0,
            d2_mm=50.0,
            dn_mm=50.0,
            p1_bar=8.0,
            p2_bar=5.0,
            pv_bar=0.02,
            density_kg_m3=998.0,
            flow_rate_m3_h=25.0,
            opening_pct=50.0,
            valve_type=vtype,
        )
        assert len(res.geometry.vortex_cores) == 1
        xv, yv, _ax, ay, gamma, _strength = res.geometry.vortex_cores[0]
        assert gamma > 0.0
        assert any(2 in row for row in res.grid.cell_type)
        i_eye = min(range(res.grid.nx), key=lambda idx: abs(res.grid.xs[idx] - xv))
        j_above = [j for j in range(res.grid.ny) if res.grid.cell_type[j][i_eye] != 0 and res.grid.ys[j] > yv + 0.2 * ay]
        j_below = [j for j in range(res.grid.ny) if res.grid.cell_type[j][i_eye] != 0 and res.grid.ys[j] < yv - 0.5 * ay]
        assert j_above and min(res.grid.u[j][i_eye] for j in j_above) < 0.0
        assert j_below and max(res.grid.u[j][i_eye] for j in j_below) > 0.0

    res_bfly = simulate_flow_2d(
        d1_mm=80.0,
        d2_mm=80.0,
        dn_mm=80.0,
        p1_bar=6.0,
        p2_bar=4.5,
        pv_bar=0.02,
        density_kg_m3=998.0,
        flow_rate_m3_h=50.0,
        opening_pct=45.0,
        valve_type="butterfly",
    )
    assert len(res_bfly.geometry.vortex_cores) == 2
    assert res_bfly.geometry.vortex_cores[0][4] < 0.0
    assert res_bfly.geometry.vortex_cores[1][4] > 0.0
    i_bf = min(range(res_bfly.grid.nx), key=lambda idx: abs(res_bfly.grid.xs[idx] - res_bfly.geometry.vortex_cores[0][0]))
    j_mid = res_bfly.grid.ny // 2
    assert res_bfly.grid.u[j_mid][i_bf] < 0.0

    res_cage = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=10.0,
        p2_bar=5.0,
        pv_bar=0.02,
        density_kg_m3=998.0,
        flow_rate_m3_h=25.0,
        opening_pct=65.0,
        valve_type="angle_cage",
    )
    assert res_cage.geometry.vortex_cores == []

    res_diff = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=100.0,
        dn_mm=50.0,
        p1_bar=10.0,
        p2_bar=5.0,
        pv_bar=0.02,
        density_kg_m3=998.0,
        flow_rate_m3_h=25.0,
        opening_pct=65.0,
        valve_type="angle_cage",
    )
    assert len(res_diff.geometry.vortex_cores) >= 2


def test_flow_2d_choked_gas_shock_diamonds():
    res_choked_gas = simulate_flow_2d(
        d1_mm=80.0,
        d2_mm=80.0,
        dn_mm=80.0,
        p1_bar=20.0,
        p2_bar=3.0,
        pv_bar=0.0,
        density_kg_m3=15.0,
        flow_rate_m3_h=1500.0,
        opening_pct=70.0,
        is_choked=True,
        fluid_type="gas",
        sonic_velocity_m_s=380.0,
    )
    nodes = res_choked_gas.geometry.shock_nodes
    assert len(nodes) >= 2
    assert all(n[0] > res_choked_gas.geometry.x_vc_mm for n in nodes)
    for idx in range(len(nodes) - 1):
        assert nodes[idx + 1][0] > nodes[idx][0]
        assert nodes[idx + 1][2] <= nodes[idx][2]

    res_subsonic_gas = simulate_flow_2d(
        d1_mm=80.0,
        d2_mm=80.0,
        dn_mm=80.0,
        p1_bar=8.0,
        p2_bar=6.5,
        pv_bar=0.0,
        density_kg_m3=8.0,
        flow_rate_m3_h=500.0,
        opening_pct=70.0,
        is_choked=False,
        fluid_type="gas",
        sonic_velocity_m_s=380.0,
    )
    assert res_subsonic_gas.geometry.shock_nodes == []

    res_choked_liq = simulate_flow_2d(
        d1_mm=50.0,
        d2_mm=50.0,
        dn_mm=50.0,
        p1_bar=10.0,
        p2_bar=2.0,
        pv_bar=0.5,
        density_kg_m3=998.0,
        flow_rate_m3_h=30.0,
        opening_pct=70.0,
        is_choked=True,
        fluid_type="liquid",
    )
    assert res_choked_liq.geometry.shock_nodes == []

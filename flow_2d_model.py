"""2D axial (axisymmetric) flow simulation model for control valves and piping.

Calculates geometric cross-sections, streamlines, velocity field (u, v, |V|),
static pressure field P(x, y), vena contracta contraction, recirculation eddies,
and cavitation/Mach inception zones per IEC 60534 / ISA-75 principles.
Supports multiple valve trims: Globe, Butterfly, Segment/Ball, and Anti-Cavitation Cage,
with fully dynamic geometric scaling from 1/2" (DN15) up to 40" (DN1000).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Flow2DPoint:
    """A 2D coordinate point (x in mm, y in mm)."""
    x: float
    y: float


@dataclass(frozen=True)
class Flow2DSummary:
    """High-level physical parameters of the 2D cross-section flow."""
    inlet_velocity_m_s: float
    throat_velocity_m_s: float
    vena_contracta_velocity_m_s: float
    outlet_velocity_m_s: float
    p1_bar: float
    p2_bar: float
    p_vc_bar: float
    min_pressure_bar: float
    max_mach: float
    is_cavitating: bool
    is_flashing: bool
    is_choked: bool
    contraction_coef: float
    reynolds_inlet: float
    valve_type: str = "globe"
    pv_bar: float = 0.0
    fluid_type: str = "liquid"


@dataclass(frozen=True)
class Flow2DGeometry:
    """Parametric boundaries of the valve and piping cross-section."""
    d1_mm: float
    d2_mm: float
    dn_mm: float
    opening_pct: float
    x_inlet_mm: float
    x_seat_mm: float
    x_vc_mm: float
    x_outlet_mm: float
    top_wall: list[list[float]]
    bottom_wall: list[list[float]]
    seat_top: list[list[float]]
    seat_bottom: list[list[float]]
    plug: list[list[float]]
    centerline: list[list[float]]
    valve_type: str = "globe"
    x_flange_in_mm: float = 0.0
    x_flange_out_mm: float = 0.0
    vortex_cores: list[list[float]] = field(default_factory=list)
    shock_nodes: list[list[float]] = field(default_factory=list)


@dataclass(frozen=True)
class Flow2DGrid:
    """2D Cartesian grid field values."""
    nx: int
    ny: int
    xs: list[float]
    ys: list[float]
    u: list[list[float]]
    v: list[list[float]]
    v_mag: list[list[float]]
    p: list[list[float]]
    mach: list[list[float]]
    cell_type: list[list[int]]


@dataclass(frozen=True)
class Flow2DSimulationResult:
    """Complete output payload for 2D axial flow visualization."""
    summary: Flow2DSummary
    geometry: Flow2DGeometry
    grid: Flow2DGrid
    streamline_seeds: list[list[float]]


def simulate_flow_2d(
    d1_mm: float,
    d2_mm: float,
    dn_mm: float,
    p1_bar: float,
    p2_bar: float,
    pv_bar: float,
    density_kg_m3: float,
    flow_rate_m3_h: float,
    opening_pct: float,
    fl: float = 0.90,
    is_choked: bool = False,
    fluid_type: str = "liquid",
    viscosity_pa_s: float = 0.001,
    sonic_velocity_m_s: float = 1480.0,
    nx: int = 140,
    ny: int = 50,
    valve_type: str = "globe",
) -> Flow2DSimulationResult:
    """Compute 2D axial flow geometry, velocity vectors, and pressure field scaled to actual dimensions."""
    # shortcut: 2D planar axisymmetry used instead of full 3D RANS, upgrade when GPU-WASM solver integrated
    nx = max(20, min(int(nx), 300))
    ny = max(10, min(int(ny), 120))
    d1 = max(10.0, float(d1_mm))
    d2 = max(10.0, float(d2_mm))
    dn = max(10.0, float(dn_mm))
    p1 = max(0.01, float(p1_bar))
    p2 = max(0.005, min(p1, float(p2_bar)))
    pv = max(0.0, float(pv_bar))
    rho = max(0.05, float(density_kg_m3))
    q_m3_h = max(0.001, float(flow_rate_m3_h))
    op = max(5.0, min(100.0, float(opening_pct)))
    c_sound = max(100.0, float(sonic_velocity_m_s))
    mu = max(1e-6, float(viscosity_pa_s))

    vtype_raw = str(valve_type).lower().strip()
    valve_aliases = {
        "globe": "globe",
        "butterfly": "butterfly",
        "wafer": "butterfly",
        "lug": "butterfly",
        "high_performance_butterfly": "butterfly",
        "ball": "ball",
        "vport": "ball",
        "v_ball": "ball",
        "v-ball": "ball",
        "eccentric": "ball",
        "segment_ball": "ball",
        "segmented_ball": "ball",
        "angle_cage": "angle_cage",
        "angle": "angle_cage",
        "cage": "angle_cage",
        "anti_cavitation": "angle_cage",
        "anti-cavitation": "angle_cage",
    }
    vtype = valve_aliases.get(vtype_raw, "globe")

    # Adjust default recovery factor FL per valve trim intrinsic hydraulics
    fl_val = max(0.50, min(0.98, float(fl)))
    if vtype == "butterfly" and fl == 0.90:
        fl_val = 0.70
    elif vtype == "ball" and fl == 0.90:
        fl_val = 0.65
    elif vtype == "angle_cage" and fl == 0.90:
        fl_val = 0.96

    r1 = d1 / 2.0
    r2 = d2 / 2.0
    r_dn = dn / 2.0
    r_seat = r_dn * 0.85

    # Dynamically scale axial geometry milestones to actual pipe & valve diameters
    x_seat = 0.0
    x_flange_in = -0.45 * dn
    x_flange_out = 0.55 * dn
    x_vc = dn * (0.28 if vtype == "butterfly" else 0.42)

    l_red = max(0.40 * dn, 1.25 * abs(r1 - r_dn)) if abs(r1 - r_dn) > 0.5 else 0.20 * dn
    x_red_start = x_flange_in - l_red
    l_pipe_in = max(0.80 * d1, 1.0 * dn)
    x_in = x_red_start - l_pipe_in

    l_exp = max(0.50 * dn, 1.40 * abs(r2 - r_dn)) if abs(r2 - r_dn) > 0.5 else 0.25 * dn
    x_exp_end = x_flange_out + l_exp
    l_pipe_out = max(1.0 * d2, 1.3 * dn)
    x_out = x_exp_end + l_pipe_out

    dp = max(0.001, p1 - p2)
    fl_sq = fl_val * fl_val
    fluid_key = str(fluid_type).lower().strip()
    is_compressible = fluid_key in ("gas", "steam")
    p_vc = p1 - (dp / fl_sq)
    if is_compressible:
        p_floor = max(0.005, p1 * 0.25)
        p_vc = max(p_floor, min(p_vc, p1 * 0.528)) if is_choked else max(p_floor, p_vc)
    elif is_choked or p_vc <= pv:
        p_vc = max(0.005, pv * 0.95)

    is_cav = (p_vc <= pv) and (not is_compressible)
    is_flash = (p2 <= pv) and (not is_compressible)

    q_m3_s = q_m3_h / 3600.0
    a1_m2 = math.pi * ((d1 / 2000.0) ** 2)
    a2_m2 = math.pi * ((d2 / 2000.0) ** 2)
    v1 = q_m3_s / a1_m2
    if is_compressible:
        p_ratio_out = p1 / max(0.05 * p1, p2)
        p_ratio_vc = p1 / max(0.05 * p1, p_vc)
        v2 = (q_m3_s / a2_m2) * p_ratio_out
        rho_eff = max(0.05, rho * 0.5 * (1.0 + p_vc / p1))
    else:
        p_ratio_vc = 1.0
        v2 = q_m3_s / a2_m2
        rho_eff = rho

    cc = max(0.61, min(0.95, 0.55 + 0.40 * fl_val))
    plug_lift_ratio = op / 100.0
    throat_area_m2 = math.pi * ((r_seat / 1000.0) ** 2) * (0.15 + 0.85 * plug_lift_ratio)
    v_throat = q_m3_s / max(1e-7, throat_area_m2)

    dp_vc_pa = max(0.0, (p1 - p_vc) * 1e5)
    v_vc = math.sqrt(v1 * v1 + 2.0 * dp_vc_pa / rho_eff)
    v_vc = max(v_throat * (1.0 / cc) * p_ratio_vc, v_vc)
    if is_compressible:
        v_vc = min(c_sound * (1.25 if is_choked else 0.98), v_vc)

    re_inlet = (rho * v1 * (d1 / 1000.0)) / mu

    vortex_cores = _compute_vortex_cores(vtype, dn, r_seat, r2, op, x_vc, x_flange_out, x_exp_end)
    shock_nodes, shock_cell_len = _compute_shock_nodes(
        is_compressible, is_choked, p1, p2, dn, r_seat, x_vc, x_out
    )

    geom = _build_geometry(
        x_in, x_red_start, x_flange_in, x_seat, x_vc, x_flange_out, x_exp_end, x_out,
        r1, r2, r_dn, r_seat, dn, op, vtype, vortex_cores, shock_nodes,
    )

    grid = _compute_grid(
        nx, ny, x_in, x_red_start, x_flange_in, x_vc, x_flange_out, x_exp_end, x_out,
        r1, r2, r_dn, r_seat, dn, op,
        v1, v_vc, p1, p2, p_vc, pv, c_sound, is_cav, is_compressible, vtype, vortex_cores, shock_cell_len,
    )

    max_m = 0.0
    min_p = p_vc
    found_fluid = False
    for j_idx, row in enumerate(grid.mach):
        for i_idx, m_val in enumerate(row):
            if m_val > max_m:
                max_m = m_val
            if grid.cell_type[j_idx][i_idx] != 0:
                p_cell = grid.p[j_idx][i_idx]
                if not found_fluid or p_cell < min_p:
                    min_p = p_cell
                    found_fluid = True

    summary = Flow2DSummary(
        inlet_velocity_m_s=round(v1, 2),
        throat_velocity_m_s=round(v_throat, 2),
        vena_contracta_velocity_m_s=round(v_vc, 2),
        outlet_velocity_m_s=round(v2, 2),
        p1_bar=round(p1, 3),
        p2_bar=round(p2, 3),
        p_vc_bar=round(p_vc, 3),
        min_pressure_bar=round(min_p, 3),
        max_mach=round(max_m, 2),
        is_cavitating=is_cav,
        is_flashing=is_flash,
        is_choked=is_choked,
        contraction_coef=round(cc, 3),
        reynolds_inlet=round(re_inlet, 0),
        valve_type=vtype,
        pv_bar=round(pv, 3),
        fluid_type="gas" if fluid_key == "gas" else ("steam" if fluid_key == "steam" else "liquid"),
    )

    seeds = _generate_streamline_seeds(r1, x_in, count=13)

    return Flow2DSimulationResult(
        summary=summary,
        geometry=geom,
        grid=grid,
        streamline_seeds=seeds,
    )


def _compute_vortex_cores(
    vtype: str,
    dn: float,
    r_seat: float,
    r2: float,
    op: float,
    x_vc: float,
    x_flange_out: float,
    x_exp_end: float,
) -> list[list[float]]:
    """Compute physical Lamb-Oseen recirculation vortex cores for valve wake and diffuser."""
    op_frac = max(0.05, min(1.0, op / 100.0))
    cores: list[list[float]] = []

    if vtype == "butterfly":
        yv = 0.28 * r_seat
        xv = x_vc + 0.48 * dn
        ax = 0.54 * dn
        ay = 0.24 * r_seat
        strength = max(0.20, min(0.92, 1.00 - 0.68 * op_frac))
        cores.append([round(xv, 2), round(yv, 2), round(ax, 2), round(ay, 2), -1.0, round(strength, 3)])
        cores.append([round(xv, 2), round(-yv, 2), round(ax, 2), round(ay, 2), 1.0, round(strength, 3)])
    elif vtype == "ball":
        y_notch = -r_seat * 0.85 + (1.70 * r_seat) * op_frac
        yv = min(0.66 * r_seat, max(0.36 * r_seat, 0.5 * (y_notch + r_seat)))
        xv = x_vc + 0.56 * dn
        ax = 0.62 * dn
        ay = 0.30 * r_seat
        strength = max(0.25, min(0.95, 1.05 - 0.60 * op_frac))
        cores.append([round(xv, 2), round(yv, 2), round(ax, 2), round(ay, 2), 1.0, round(strength, 3)])
    elif vtype != "angle_cage":
        plug_tip_y = -r_seat * 0.80 + (1.75 * r_seat) * op_frac
        yv = min(0.66 * r_seat, max(0.38 * r_seat, 0.5 * (plug_tip_y + r_seat)))
        xv = x_vc + 0.52 * dn
        ax = 0.58 * dn
        ay = 0.30 * r_seat
        strength = max(0.22, min(0.95, 1.02 - 0.62 * op_frac))
        cores.append([round(xv, 2), round(yv, 2), round(ax, 2), round(ay, 2), 1.0, round(strength, 3)])

    r_dn = dn / 2.0
    if r2 > r_dn * 1.22:
        exp_span = max(0.5 * dn, x_exp_end - x_flange_out)
        xd = x_flange_out + 0.52 * exp_span
        yd = 0.62 * r2
        ax_d = 0.45 * max(dn, exp_span)
        ay_d = 0.22 * r2
        st_d = min(0.65, 0.35 + 0.40 * (r2 / max(1.0, r_dn) - 1.22))
        cores.append([round(xd, 2), round(-yd, 2), round(ax_d, 2), round(ay_d, 2), -1.0, round(st_d, 3)])
        if vtype in ("butterfly", "angle_cage"):
            cores.append([round(xd, 2), round(yd, 2), round(ax_d, 2), round(ay_d, 2), 1.0, round(st_d, 3)])

    return cores


def _compute_shock_nodes(
    is_compressible: bool,
    is_choked: bool,
    p1: float,
    p2: float,
    dn: float,
    r_seat: float,
    x_vc: float,
    x_out: float,
) -> tuple[list[list[float]], float]:
    """Compute Prandtl-Pack shock-diamond stations and cell spacing for choked gas or steam."""
    if not (is_compressible and is_choked):
        return [], 0.0
    pr_ratio = p1 / max(0.05 * p1, p2)
    cell_len = max(0.32 * dn, 0.45 * dn * min(1.8, math.sqrt(max(0.25, pr_ratio / 1.89 - 0.5))))
    nodes: list[list[float]] = []
    for k in range(4):
        x_s = x_vc + (k + 0.5) * cell_len
        if x_s >= x_out - 0.30 * dn:
            break
        h_s = min(r_seat * 0.85, max(0.22 * r_seat, r_seat * (0.48 + 0.08 * k)))
        amp = max(0.20, 0.90 * (0.68 ** k))
        nodes.append([round(x_s, 2), round(h_s, 2), round(amp, 3)])
    return nodes, cell_len


def _build_geometry(
    x_in: float,
    x_red_start: float,
    x_flange_in: float,
    x_seat: float,
    x_vc: float,
    x_flange_out: float,
    x_exp_end: float,
    x_out: float,
    r1: float,
    r2: float,
    r_dn: float,
    r_seat: float,
    dn: float,
    op: float,
    vtype: str = "globe",
    vortex_cores: list[list[float]] | None = None,
    shock_nodes: list[list[float]] | None = None,
) -> Flow2DGeometry:
    """Build upper/lower pipe walls, seat ring, and specific valve trim polygon coordinates."""
    # Build smoothly curved wall coordinates using _pipe_radius
    xs_wall: list[float] = [x_in, x_red_start]
    if abs(r1 - r_dn) > 0.5:
        for k in range(1, 4):
            xs_wall.append(x_red_start + (x_flange_in - x_red_start) * (k / 4.0))
    xs_wall.extend([x_flange_in, x_seat - dn * 0.12, x_seat, x_vc, x_flange_out])
    if abs(r2 - r_dn) > 0.5:
        for k in range(1, 5):
            xs_wall.append(x_flange_out + (x_exp_end - x_flange_out) * (k / 5.0))
    xs_wall.extend([x_exp_end, x_out])

    top_wall: list[list[float]] = []
    bottom_wall: list[list[float]] = []
    for xw in xs_wall:
        rw = _pipe_radius(xw, x_red_start, x_flange_in, x_flange_out, x_exp_end, r1, r2, r_dn, r_seat)
        top_wall.append([round(xw, 1), round(rw, 1)])
        bottom_wall.append([round(xw, 1), round(-rw, 1)])

    if vtype == "butterfly":
        # Tilted disk rotating around central shaft (0, 0)
        theta_deg = 15.0 + (op / 100.0) * 70.0
        theta_rad = theta_deg * math.pi / 180.0
        length_disk = r_seat * 0.96
        th = r_seat * 0.10
        dx = length_disk * math.sin(theta_rad)
        dy = length_disk * math.cos(theta_rad)
        nx_val = -math.cos(theta_rad) * th
        ny_val = math.sin(theta_rad) * th

        plug = [
            [round(dx + nx_val, 1), round(dy + ny_val, 1)],
            [round(dx - nx_val, 1), round(dy - ny_val, 1)],
            [round(-dx - nx_val, 1), round(-dy - ny_val, 1)],
            [round(-dx + nx_val, 1), round(-dy + ny_val, 1)],
        ]
        seat_w = dn * 0.08
        seat_top = [[-seat_w, r_dn], [-seat_w, r_seat], [seat_w, r_seat], [seat_w, r_dn]]
        seat_bottom = [[-seat_w, -r_dn], [-seat_w, -r_seat], [seat_w, -r_seat], [seat_w, -r_dn]]

    elif vtype == "ball":
        # Segment / V-port ball: rotating circular segment blocking upper bore
        y_notch = -r_seat * 0.85 + (1.7 * r_seat) * (op / 100.0)
        bw = dn * 0.28
        plug = [
            [round(-bw, 1), round(r_dn * 1.05, 1)],
            [round(-bw * 0.85, 1), round(y_notch, 1)],
            [0.0, round(y_notch - 0.02 * dn, 1)],
            [round(bw * 0.85, 1), round(y_notch, 1)],
            [round(bw, 1), round(r_dn * 1.05, 1)],
        ]
        seat_top = [[-bw * 0.9, r_dn], [-bw * 0.9, r_seat], [bw * 0.9, r_seat], [bw * 0.9, r_dn]]
        seat_bottom = [[-bw * 0.9, -r_dn], [-bw * 0.9, -r_seat], [bw * 0.9, -r_seat], [bw * 0.9, -r_dn]]

    elif vtype == "angle_cage":
        cw = dn * 0.30
        plug_tip_y = min(r_dn * 1.02, -r_seat * 0.80 + (1.75 * r_seat) * (op / 100.0))
        plug = [
            [round(-cw * 0.45, 1), round(r_dn * 1.05, 1)],
            [round(-cw * 0.4, 1), round(plug_tip_y, 1)],
            [0.0, round(plug_tip_y, 1)],
            [round(cw * 0.4, 1), round(plug_tip_y, 1)],
            [round(cw * 0.45, 1), round(r_dn * 1.05, 1)],
        ]
        seat_top = [[-cw, r_dn], [-cw, r_seat], [cw, r_seat], [cw, r_dn]]
        seat_bottom = [[-cw, -r_dn], [-cw, -r_seat], [cw, -r_seat], [cw, -r_dn]]

    else:
        plug_top_y = r_dn * 1.08
        plug_tip_y = min(plug_top_y * 0.96, -r_seat * 0.80 + (1.75 * r_seat) * (op / 100.0))
        plug_shoulder_y = min(plug_top_y, plug_tip_y + r_seat * 0.18)
        plug_width = dn * 0.35
        plug = [
            [round(x_seat - plug_width * 0.4, 1), round(plug_top_y, 1)],
            [round(x_seat - plug_width * 0.3, 1), round(plug_shoulder_y, 1)],
            [round(x_seat, 1), round(plug_tip_y, 1)],
            [round(x_seat + plug_width * 0.3, 1), round(plug_shoulder_y, 1)],
            [round(x_seat + plug_width * 0.4, 1), round(plug_top_y, 1)],
        ]
        seat_top = [
            [round(x_seat - dn * 0.15, 1), round(r_dn, 1)],
            [round(x_seat - dn * 0.15, 1), round(r_seat, 1)],
            [round(x_seat + dn * 0.15, 1), round(r_seat, 1)],
            [round(x_seat + dn * 0.15, 1), round(r_dn, 1)],
        ]
        seat_bottom = [
            [round(x_seat - dn * 0.15, 1), round(-r_dn, 1)],
            [round(x_seat - dn * 0.15, 1), round(-r_seat, 1)],
            [round(x_seat + dn * 0.15, 1), round(-r_seat, 1)],
            [round(x_seat + dn * 0.15, 1), round(-r_dn, 1)],
        ]

    centerline = [[round(x_in, 1), 0.0], [round(x_out, 1), 0.0]]

    return Flow2DGeometry(
        d1_mm=round(r1 * 2, 1),
        d2_mm=round(r2 * 2, 1),
        dn_mm=round(dn, 1),
        opening_pct=round(op, 1),
        x_inlet_mm=round(x_in, 1),
        x_seat_mm=round(x_seat, 1),
        x_vc_mm=round(x_vc, 1),
        x_outlet_mm=round(x_out, 1),
        top_wall=top_wall,
        bottom_wall=bottom_wall,
        seat_top=seat_top,
        seat_bottom=seat_bottom,
        plug=plug,
        centerline=centerline,
        valve_type=vtype,
        x_flange_in_mm=round(x_flange_in, 1),
        x_flange_out_mm=round(x_flange_out, 1),
        vortex_cores=list(vortex_cores or []),
        shock_nodes=list(shock_nodes or []),
    )


def _compute_grid(
    nx: int,
    ny: int,
    x_in: float,
    x_red_start: float,
    x_flange_in: float,
    x_vc: float,
    x_flange_out: float,
    x_exp_end: float,
    x_out: float,
    r1: float,
    r2: float,
    r_dn: float,
    r_seat: float,
    dn: float,
    op: float,
    v1: float,
    v_vc: float,
    p1: float,
    p2: float,
    p_vc: float,
    pv: float,
    c_sound: float,
    is_cav: bool,
    is_compressible: bool = False,
    vtype: str = "globe",
    vortex_cores: list[list[float]] | None = None,
    shock_cell_len: float = 0.0,
) -> Flow2DGrid:
    """Generate velocity vectors, pressure, and cell classifications on Cartesian grid."""
    xs = [x_in + (x_out - x_in) * i / max(1, nx - 1) for i in range(nx)]
    max_r = max(r1, r2, r_dn) * 1.08
    ys = [-max_r + (2.0 * max_r) * j / max(1, ny - 1) for j in range(ny)]

    u_field: list[list[float]] = []
    v_field: list[list[float]] = []
    vmag_field: list[list[float]] = []
    p_field: list[list[float]] = []
    mach_field: list[list[float]] = []
    cell_field: list[list[int]] = []

    plug_tip_y = -r_seat * 0.80 + (1.75 * r_seat) * (op / 100.0)

    # Butterfly parameters
    theta_rad = (15.0 + (op / 100.0) * 70.0) * math.pi / 180.0
    cos_th = math.cos(theta_rad)
    sin_th = math.sin(theta_rad)
    bf_th = r_seat * 0.10
    bf_len = r_seat * 0.96

    # Ball notch height
    ball_y_notch = -r_seat * 0.85 + (1.7 * r_seat) * (op / 100.0)

    for _j, y in enumerate(ys):
        u_row: list[float] = []
        v_row: list[float] = []
        vmag_row: list[float] = []
        p_row: list[float] = []
        mach_row: list[float] = []
        c_row: list[int] = []

        for _i, x in enumerate(xs):
            r_pipe, dr_dx = _pipe_radius_and_slope(x, x_red_start, x_flange_in, x_flange_out, x_exp_end, r1, r2, r_dn, r_seat)

            # Check solid walls
            if abs(y) >= r_pipe:
                u_row.append(0.0)
                v_row.append(0.0)
                vmag_row.append(0.0)
                p_row.append(round(p1 if x < 0 else p2, 3))
                mach_row.append(0.0)
                c_row.append(0)
                continue

            # Check trim-specific solid obstacles
            is_solid = False
            if vtype == "butterfly":
                # Central shaft
                if (x * x + y * y) <= ((r_seat * 0.16) ** 2):
                    is_solid = True
                else:
                    # Rotated disk coords
                    x_rot = x * cos_th - y * sin_th
                    y_rot = x * sin_th + y * cos_th
                    if (abs(x_rot) <= bf_th and abs(y_rot) <= bf_len) or (abs(x) <= dn * 0.05 and abs(y) >= r_seat):
                        is_solid = True

            elif vtype == "ball":
                if (abs(x) <= dn * 0.28 and y >= ball_y_notch) or (abs(x) <= dn * 0.28 and abs(y) >= r_seat):
                    is_solid = True

            elif vtype == "angle_cage":
                cage_slot_pitch = max(4.0, dn * 0.08)
                if (abs(x) <= dn * 0.15 and y >= plug_tip_y) or (
                    abs(x) <= dn * 0.26 and abs(y) >= r_seat and (int(abs(x) / cage_slot_pitch) % 2 == 0)
                ):
                    is_solid = True

            else:
                # Globe valve plug & seat
                plug_w = dn * 0.35
                if abs(x) <= plug_w * 0.4 and y >= plug_tip_y or abs(x) <= dn * 0.15 and abs(y) >= r_seat:
                    is_solid = True

            if is_solid:
                u_row.append(0.0)
                v_row.append(0.0)
                vmag_row.append(0.0)
                p_row.append(round(p1 if x < 0 else p2, 3))
                mach_row.append(0.0)
                c_row.append(0)
                continue

            u_pt, v_pt, vm_pt, p_pt, c_pt = _point_physics(
                x, y, r_pipe, dr_dx, x_flange_in, x_vc, x_flange_out, x_exp_end,
                r1, r2, r_seat, dn, op, v1, v_vc, p1, p2, p_vc, pv, is_cav, is_compressible, vtype, vortex_cores, shock_cell_len,
            )

            mach = vm_pt / c_sound
            u_row.append(round(u_pt, 2))
            v_row.append(round(v_pt, 2))
            vmag_row.append(round(vm_pt, 2))
            p_row.append(round(p_pt, 3))
            mach_row.append(round(mach, 3))
            c_row.append(c_pt)

        u_field.append(u_row)
        v_field.append(v_row)
        vmag_field.append(vmag_row)
        p_field.append(p_row)
        mach_field.append(mach_row)
        cell_field.append(c_row)

    return Flow2DGrid(
        nx=nx,
        ny=ny,
        xs=[round(x, 1) for x in xs],
        ys=[round(y, 1) for y in ys],
        u=u_field,
        v=v_field,
        v_mag=vmag_field,
        p=p_field,
        mach=mach_field,
        cell_type=cell_field,
    )


def _pipe_radius_and_slope(
    x: float,
    x_red_start: float,
    x_flange_in: float,
    x_flange_out: float,
    x_exp_end: float,
    r1: float,
    r2: float,
    r_dn: float,
    r_seat: float,
) -> tuple[float, float]:
    """Compute local pipe radius and analytical axial slope dr/dx along the duct."""
    if x <= x_red_start:
        return r1, 0.0
    if x < x_flange_in:
        span = max(0.1, x_flange_in - x_red_start)
        t = (x - x_red_start) / span
        s = 0.5 * (1.0 - math.cos(math.pi * t))
        ds = 0.5 * (math.pi / span) * math.sin(math.pi * t)
        return r1 * (1.0 - s) + r_dn * s, (r_dn - r1) * ds
    if x < 0.0:
        span = max(0.1, -x_flange_in)
        t = (x - x_flange_in) / span
        s = 0.5 * (1.0 - math.cos(math.pi * t))
        ds = 0.5 * (math.pi / span) * math.sin(math.pi * t)
        return r_dn * (1.0 - s) + r_seat * s, (r_seat - r_dn) * ds
    if x <= x_flange_out:
        span = max(0.1, x_flange_out)
        t = x / span
        s = 0.5 * (1.0 - math.cos(math.pi * t))
        ds = 0.5 * (math.pi / span) * math.sin(math.pi * t)
        return r_seat * (1.0 - s) + r_dn * s, (r_dn - r_seat) * ds
    if x < x_exp_end:
        span = max(0.1, x_exp_end - x_flange_out)
        t = (x - x_flange_out) / span
        s = 0.5 * (1.0 - math.cos(math.pi * t))
        ds = 0.5 * (math.pi / span) * math.sin(math.pi * t)
        return r_dn * (1.0 - s) + r2 * s, (r2 - r_dn) * ds
    return r2, 0.0


def _pipe_radius(
    x: float,
    x_red_start: float,
    x_flange_in: float,
    x_flange_out: float,
    x_exp_end: float,
    r1: float,
    r2: float,
    r_dn: float,
    r_seat: float,
) -> float:
    """Compute local pipe radius smoothly transitioning between inlet, reducer, throat, expander, and outlet."""
    return _pipe_radius_and_slope(x, x_red_start, x_flange_in, x_flange_out, x_exp_end, r1, r2, r_dn, r_seat)[0]


def _point_physics(
    x: float,
    y: float,
    r_pipe: float,
    dr_dx: float,
    x_flange_in: float,
    x_vc: float,
    x_flange_out: float,
    x_exp_end: float,
    r1: float,
    r2: float,
    r_seat: float,
    dn: float,
    op: float,
    v1: float,
    v_vc: float,
    p1: float,
    p2: float,
    p_vc: float,
    pv: float,
    is_cav: bool,
    is_compressible: bool = False,
    vtype: str = "globe",
    vortex_cores: list[list[float]] | None = None,
    shock_cell_len: float = 0.0,
) -> tuple[float, float, float, float, int]:
    """Calculate C1-continuous local (u, v, |V|, P, cell_type) across inlet, valve body, and outlet."""
    r_rel = min(1.0, abs(y) / max(0.1, r_pipe))
    op_frac = max(0.05, min(1.0, op / 100.0))

    if x <= x_vc:
        x_drop_start = x_flange_in - 0.55 * dn
        xi_d = min(1.0, max(0.0, (x - x_drop_start) / max(1.0, x_vc - x_drop_start)))
        s_drop = (xi_d * xi_d * (3.0 - 2.0 * xi_d)) ** 2
        p_axis = p1 - (p1 - p_vc) * s_drop
    else:
        l_recov = max(2.2 * dn, (x_exp_end - x_vc) + 1.1 * r2)
        xi_r = min(1.0, max(0.0, (x - x_vc) / l_recov))
        s_rec = 0.5 * (1.0 - math.cos(math.pi * xi_r))
        p_axis = p_vc + (p2 - p_vc) * s_rec

    p_comp_scale = (p1 / max(0.05 * p1, p_axis)) if is_compressible else 1.0
    v_bulk = v1 * ((r1 / max(0.1, r_pipe)) ** 2) * p_comp_scale

    sigma_up = max(1.0, 0.38 * dn)
    sigma_dn = max(1.0, 0.65 * dn + 0.30 * max(0.0, x_exp_end - x_flange_out))
    sigma_x = sigma_up if x <= x_vc else sigma_dn
    e_vc = math.exp(-((x - x_vc) ** 2) / (2.0 * sigma_x * sigma_x))
    v_env = (v_bulk * 1.15) * (1.0 - e_vc) + max(v_vc, v_bulk * 1.15) * e_vc

    if x < 0.0:
        sig_w_up = max(1.0, 0.45 * dn)
        w_trim = math.exp(-(x * x) / (2.0 * sig_w_up * sig_w_up))
    elif x <= x_vc:
        w_trim = 1.0
    else:
        sig_w_dn = max(1.0, 0.80 * dn + 0.35 * max(0.0, x_exp_end - x_flange_out))
        w_trim = math.exp(-((x - x_vc) ** 2) / (2.0 * sig_w_dn * sig_w_dn))

    f_pipe = max(0.0, 1.0 - (r_rel ** 4))
    wall_fade = max(0.0, 1.0 - (r_rel ** 6))

    if vtype == "butterfly":
        twin = math.exp(-0.5 * ((abs(y) - 0.56 * r_seat) / max(0.1, 0.27 * r_seat)) ** 2)
        f_trim = (0.28 * op_frac * f_pipe + (1.0 - 0.28 * op_frac) * twin) * wall_fade
        steer_y = (1.0 if y >= 0.0 else -1.0) * math.exp(-((y / max(0.1, r_seat)) ** 2))
    elif vtype == "ball":
        y_notch = -r_seat * 0.85 + (1.7 * r_seat) * op_frac
        y_c = 0.5 * (-r_seat + min(r_seat, y_notch))
        h_w = max(0.25 * r_seat, 0.52 * (min(r_seat, y_notch) + r_seat))
        f_trim = math.exp(-0.5 * ((y - y_c) / max(0.1, h_w)) ** 2) * wall_fade
        steer_y = -0.75 * math.exp(-0.5 * (((y - y_c) / max(0.1, r_seat)) ** 2))
    elif vtype == "angle_cage":
        f_trim = (0.92 - 0.14 * math.cos(6.0 * math.pi * y / max(0.1, r_seat))) * f_pipe
        steer_y = 0.25 * (y / max(0.1, r_seat))
    else:
        plug_tip_y = -r_seat * 0.80 + (1.75 * r_seat) * op_frac
        y_c = 0.5 * (-r_seat + min(r_seat, plug_tip_y))
        h_w = max(0.28 * r_seat, 0.55 * (min(r_seat, plug_tip_y) + r_seat))
        f_trim = math.exp(-0.5 * ((y - y_c) / max(0.1, h_w)) ** 2) * wall_fade
        steer_y = -0.70 * math.exp(-0.5 * (((y - y_c) / max(0.1, r_seat)) ** 2))

    f_rad = (1.0 - w_trim) * f_pipe + w_trim * f_trim
    u_fwd = v_env * f_rad

    v_wall = u_fwd * (y / max(0.1, r_pipe)) * dr_dx
    steer_len = max(1.0, 0.45 * dn)
    steer_ax = (x / steer_len) * math.exp(-((x / steer_len) ** 2))
    v_fwd = v_wall - 0.26 * v_env * steer_ax * steer_y

    p_fwd = p_axis + 0.10 * max(0.0, p1 - p_axis) * w_trim * (1.0 - f_rad)

    if shock_cell_len > 0.0 and x >= x_vc - 0.25 * dn:
        g_s_t = min(1.0, max(0.0, (x - (x_vc - 0.20 * dn)) / max(1.0, 0.35 * dn)))
        g_sh = g_s_t * g_s_t * (3.0 - 2.0 * g_s_t)
        env_sh = math.exp(-max(0.0, x - x_vc) / max(1.0, 2.0 * shock_cell_len))
        wave = math.cos(2.0 * math.pi * (x - x_vc) / max(1.0, shock_cell_len))
        u_fwd = u_fwd * (1.0 + 0.14 * g_sh * env_sh * f_trim * wall_fade * wave)
        p_fwd = p_fwd * (1.0 - 0.12 * g_sh * env_sh * f_trim * wall_fade * wave)

    cores = vortex_cores if vortex_cores is not None else ()
    if x > 0.02 * dn and cores:
        g_t = min(1.0, max(0.0, (x - 0.02 * dn) / max(1.0, 0.25 * dn)))
        gate_x = g_t * g_t * (3.0 - 2.0 * g_t)
        u_rot_sum = 0.0
        v_rot_sum = 0.0
        core_w = 0.0
        for xv, yv, ax, ay, gamma, strength in cores:
            dx_v = (x - xv) / max(1.0, ax)
            dy_v = (y - yv) / max(1.0, ay)
            g_v = math.exp(-0.5 * (dx_v * dx_v + dy_v * dy_v))
            u_rot_sum += strength * (-gamma * dy_v * g_v)
            v_rot_sum += strength * (gamma * dx_v * (ay / max(1.0, ax)) * g_v)
            core_w = max(core_w, strength * gate_x * g_v * wall_fade)
        rot_scale = 0.92 * v_env * gate_x * wall_fade
        u_axial = (1.0 - 0.95 * core_w) * u_fwd + rot_scale * u_rot_sum
        v_rad = (1.0 - 0.75 * core_w) * v_fwd + rot_scale * v_rot_sum
        p_local = p_fwd * (1.0 - 0.06 * core_w)
        c_type = 2 if core_w > 0.24 else 1
    else:
        u_axial = u_fwd
        v_rad = v_fwd
        p_local = p_fwd
        c_type = 1

    if is_cav and p_local <= pv:
        c_type = 3
        p_local = min(p_local, pv)

    vm = math.sqrt(u_axial * u_axial + v_rad * v_rad)
    p_local = max(0.005, min(p1, p_local))

    return u_axial, v_rad, vm, p_local, c_type


def _generate_streamline_seeds(r1: float, x_in: float, count: int = 13) -> list[list[float]]:
    """Generate starting seed points for particle streakline advection."""
    seeds: list[list[float]] = []
    for k in range(count):
        frac = (k + 0.5) / count
        y_val = -r1 * 0.88 + (1.76 * r1) * frac
        seeds.append([round(x_in + 2.0, 1), round(y_val, 1)])
    return seeds

"""Parametric 3D control valve geometry rendered with plotly Mesh3d and Three.js."""

from __future__ import annotations

import math
from typing import Any

import plotly.graph_objects as go

_BODY = "#94a3b8"
_BONNET = "#64748b"
_STEM = "#475569"
_WHEEL = "#ef4444"
_FLANGE = "#2563eb"
_DISC = "#f59e0b"
_ARROW = "#10b981"
_OUTER_CASING_PARTS = {"Gövde", "Giriş", "Çıkış", "Giriş flanşı", "Çıkış flanşı", "Bonnet", "Aktüatör"}
_REGIME_COLORS = {"normal": "#22d3ee", "warn": "#f59e0b", "danger": "#ef4444"}

_VALVE_TYPE_ALIASES = {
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

MeshData = tuple[list[float], list[float], list[float], list[int], list[int], list[int]]


def _mesh(
    x: list[float],
    y: list[float],
    z: list[float],
    i: list[int],
    j: list[int],
    k: list[int],
    color: str,
    name: str,
    opacity: float = 1.0,
) -> go.Mesh3d:
    return go.Mesh3d(
        x=x,
        y=y,
        z=z,
        i=i,
        j=j,
        k=k,
        color=color,
        name=name,
        opacity=opacity,
        showlegend=False,
        flatshading=False,
        lighting=dict(ambient=0.45, diffuse=0.85, specular=0.55, roughness=0.35, fresnel=0.35),
        lightposition=dict(x=120, y=140, z=200),
    )


def _cylinder(p0: tuple[float, float, float], p1: tuple[float, float, float], radius: float, segments: int = 32) -> MeshData:
    dx, dy, dz = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length <= 0.0:
        return [], [], [], [], [], []
    u = (dx / length, dy / length, dz / length)
    a = (0.0, 0.0, 1.0) if abs(u[2]) < 0.9 else (1.0, 0.0, 0.0)
    v1 = (u[1] * a[2] - u[2] * a[1], u[2] * a[0] - u[0] * a[2], u[0] * a[1] - u[1] * a[0])
    n1 = math.sqrt(v1[0] ** 2 + v1[1] ** 2 + v1[2] ** 2)
    v1 = (v1[0] / n1, v1[1] / n1, v1[2] / n1)
    v2 = (u[1] * v1[2] - u[2] * v1[1], u[2] * v1[0] - u[0] * v1[2], u[0] * v1[1] - u[1] * v1[0])
    x, y, z = [], [], []
    for end in (p0, p1):
        for s in range(segments):
            ang = 2.0 * math.pi * s / segments
            c, sn = math.cos(ang), math.sin(ang)
            x.append(end[0] + radius * (c * v1[0] + sn * v2[0]))
            y.append(end[1] + radius * (c * v1[1] + sn * v2[1]))
            z.append(end[2] + radius * (c * v1[2] + sn * v2[2]))
    i, j, k = [], [], []
    for s in range(segments):
        a_i = s
        b_i = (s + 1) % segments
        c_i = s + segments
        d_i = (s + 1) % segments + segments
        i.extend([a_i, b_i])
        j.extend([b_i, d_i])
        k.extend([c_i, c_i])
    for center, base, flip in ((p0, 0, False), (p1, segments, True)):
        x.append(center[0])
        y.append(center[1])
        z.append(center[2])
        c_i = len(x) - 1
        for s in range(segments):
            a_i = base + s
            b_i = base + (s + 1) % segments
            if flip:
                i.append(c_i)
                j.append(a_i)
                k.append(b_i)
            else:
                i.append(c_i)
                j.append(b_i)
                k.append(a_i)
    return x, y, z, i, j, k


def _sphere(center: tuple[float, float, float], radius: float, rings: int = 20, segments: int = 32) -> MeshData:
    x, y, z = [], [], []
    for r in range(rings + 1):
        phi = math.pi * r / rings
        sz = math.cos(phi)
        sr = math.sin(phi)
        for s in range(segments):
            ang = 2.0 * math.pi * s / segments
            x.append(center[0] + radius * sr * math.cos(ang))
            y.append(center[1] + radius * sr * math.sin(ang))
            z.append(center[2] + radius * sz)
    i, j, k = [], [], []
    for r in range(rings):
        for s in range(segments):
            a_i = r * segments + s
            b_i = r * segments + (s + 1) % segments
            c_i = (r + 1) * segments + s
            d_i = (r + 1) * segments + (s + 1) % segments
            if r > 0:
                i.append(a_i)
                j.append(c_i)
                k.append(b_i)
            if r < rings - 1:
                i.append(b_i)
                j.append(c_i)
                k.append(d_i)
    return x, y, z, i, j, k


def _frustum(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    segments: int = 24,
) -> MeshData:
    dx, dy, dz = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length <= 0.0:
        return [], [], [], [], [], []
    u = (dx / length, dy / length, dz / length)
    a = (0.0, 0.0, 1.0) if abs(u[2]) < 0.9 else (1.0, 0.0, 0.0)
    v1 = (u[1] * a[2] - u[2] * a[1], u[2] * a[0] - u[0] * a[2], u[0] * a[1] - u[1] * a[0])
    n1 = math.sqrt(v1[0] ** 2 + v1[1] ** 2 + v1[2] ** 2)
    v1 = (v1[0] / n1, v1[1] / n1, v1[2] / n1)
    v2 = (u[1] * v1[2] - u[2] * v1[1], u[2] * v1[0] - u[0] * v1[2], u[0] * v1[1] - u[1] * v1[0])
    x, y, z = [], [], []
    for end, rad in ((p0, r0), (p1, r1)):
        for s_idx in range(segments):
            ang = 2.0 * math.pi * s_idx / segments
            c, sn = math.cos(ang), math.sin(ang)
            x.append(end[0] + rad * (c * v1[0] + sn * v2[0]))
            y.append(end[1] + rad * (c * v1[1] + sn * v2[1]))
            z.append(end[2] + rad * (c * v1[2] + sn * v2[2]))
    i, j, k = [], [], []
    for s_idx in range(segments):
        a_i = s_idx
        b_i = (s_idx + 1) % segments
        c_i = s_idx + segments
        d_i = (s_idx + 1) % segments + segments
        i.extend([a_i, b_i])
        j.extend([b_i, d_i])
        k.extend([c_i, c_i])
    for center, base, flip in ((p0, 0, False), (p1, segments, True)):
        x.append(center[0])
        y.append(center[1])
        z.append(center[2])
        c_i = len(x) - 1
        for s_idx in range(segments):
            a_i = base + s_idx
            b_i = base + (s_idx + 1) % segments
            if flip:
                i.append(c_i)
                j.append(a_i)
                k.append(b_i)
            else:
                i.append(c_i)
                j.append(b_i)
                k.append(a_i)
    return x, y, z, i, j, k


def build_valve_parts(dn_mm: float = 50.0, valve_type: str = "globe") -> list[tuple[MeshData, str, str]]:
    """Build raw parametric control valve mesh parts sized by DN and valve style."""
    s = max(0.4, min(2.5, float(dn_mm) / 100.0))
    vtype = _VALVE_TYPE_ALIASES.get(str(valve_type).lower().strip(), "globe")
    arrow_shaft = (_cylinder((-1.55 * s, 0.0, -0.95 * s), (0.85 * s, 0.0, -0.95 * s), 0.06 * s, segments=16), _ARROW, "Akış yönü")
    arrow_head = (_frustum((0.85 * s, 0.0, -0.95 * s), (1.45 * s, 0.0, -0.95 * s), 0.22 * s, 0.01 * s, segments=16), _ARROW, "Akış yönü")

    if vtype == "butterfly":
        return [
            (_cylinder((-0.34 * s, 0.0, 0.0), (0.34 * s, 0.0, 0.0), 0.88 * s), _BODY, "Gövde"),
            (_cylinder((-0.44 * s, 0.0, 0.0), (-0.34 * s, 0.0, 0.0), 1.02 * s), _FLANGE, "Giriş flanşı"),
            (_cylinder((0.34 * s, 0.0, 0.0), (0.44 * s, 0.0, 0.0), 1.02 * s), _FLANGE, "Çıkış flanşı"),
            (_cylinder((-1.4 * s, 0.0, 0.0), (-0.44 * s, 0.0, 0.0), 0.56 * s), _BODY, "Giriş"),
            (_cylinder((0.44 * s, 0.0, 0.0), (1.4 * s, 0.0, 0.0), 0.56 * s), _BODY, "Çıkış"),
            (_cylinder((-0.07 * s, 0.0, 0.0), (0.07 * s, 0.0, 0.0), 0.52 * s), _DISC, "Klape/Disk"),
            (_cylinder((0.0, 0.0, 0.85 * s), (0.0, 0.0, 1.55 * s), 0.24 * s), _BONNET, "Aktüatör"),
            (_cylinder((0.0, 0.0, -0.85 * s), (0.0, 0.0, 2.25 * s), 0.09 * s), _STEM, "Mil"),
            (_cylinder((0.0, 0.0, 2.25 * s), (0.0, 0.0, 2.42 * s), 0.68 * s), _WHEEL, "El çarkı"),
            arrow_shaft,
            arrow_head,
        ]

    if vtype == "ball":
        return [
            (_sphere((0.0, 0.0, 0.0), 0.88 * s), _BODY, "Gövde"),
            (_cylinder((-1.8 * s, 0.0, 0.0), (-0.5 * s, 0.0, 0.0), 0.46 * s), _BODY, "Giriş"),
            (_cylinder((0.5 * s, 0.0, 0.0), (1.8 * s, 0.0, 0.0), 0.46 * s), _BODY, "Çıkış"),
            (_cylinder((-1.88 * s, 0.0, 0.0), (-1.7 * s, 0.0, 0.0), 0.68 * s), _FLANGE, "Giriş flanşı"),
            (_cylinder((1.7 * s, 0.0, 0.0), (1.88 * s, 0.0, 0.0), 0.68 * s), _FLANGE, "Çıkış flanşı"),
            (_sphere((0.0, 0.0, 0.0), 0.50 * s), _DISC, "Küresel Klape"),
            (_cylinder((0.0, 0.0, 0.80 * s), (0.0, 0.0, 1.45 * s), 0.28 * s), _BONNET, "Aktüatör"),
            (_cylinder((0.0, 0.0, 1.15 * s), (0.0, 0.0, 2.25 * s), 0.10 * s), _STEM, "Mil"),
            (_cylinder((0.0, 0.0, 2.25 * s), (0.0, 0.0, 2.38 * s), 0.72 * s), _WHEEL, "El çarkı"),
            arrow_shaft,
            arrow_head,
        ]

    if vtype == "angle_cage":
        return [
            (_sphere((0.0, 0.0, 0.0), 0.96 * s), _BODY, "Gövde"),
            (_cylinder((0.0, 0.0, 0.0), (0.0, 0.0, 0.95 * s), 0.58 * s), _DISC, "Kafes"),
            (_cylinder((-2.0 * s, 0.0, 0.0), (-0.5 * s, 0.0, 0.0), 0.42 * s), _BODY, "Giriş"),
            (_cylinder((0.5 * s, 0.0, 0.0), (2.0 * s, 0.0, 0.0), 0.42 * s), _BODY, "Çıkış"),
            (_cylinder((-2.08 * s, 0.0, 0.0), (-1.9 * s, 0.0, 0.0), 0.64 * s), _FLANGE, "Giriş flanşı"),
            (_cylinder((1.9 * s, 0.0, 0.0), (2.08 * s, 0.0, 0.0), 0.64 * s), _FLANGE, "Çıkış flanşı"),
            (_cylinder((0.0, 0.0, 0.92 * s), (0.0, 0.0, 2.05 * s), 0.42 * s), _BONNET, "Bonnet"),
            (_cylinder((0.0, 0.0, 1.50 * s), (0.0, 0.0, 2.80 * s), 0.09 * s), _STEM, "Mil"),
            (_cylinder((0.0, 0.0, 2.80 * s), (0.0, 0.0, 2.94 * s), 0.88 * s), _WHEEL, "El çarkı"),
            arrow_shaft,
            arrow_head,
        ]

    return [
        (_sphere((0.0, 0.0, 0.0), s), _BODY, "Gövde"),
        (_cylinder((-2.0 * s, 0.0, 0.0), (-0.5 * s, 0.0, 0.0), 0.42 * s), _BODY, "Giriş"),
        (_cylinder((0.5 * s, 0.0, 0.0), (2.0 * s, 0.0, 0.0), 0.42 * s), _BODY, "Çıkış"),
        (_cylinder((-2.08 * s, 0.0, 0.0), (-1.9 * s, 0.0, 0.0), 0.62 * s), _FLANGE, "Giriş flanşı"),
        (_cylinder((1.9 * s, 0.0, 0.0), (2.08 * s, 0.0, 0.0), 0.62 * s), _FLANGE, "Çıkış flanşı"),
        (_cylinder((0.0, 0.0, 0.9 * s), (0.0, 0.0, 1.8 * s), 0.38 * s), _BONNET, "Bonnet"),
        (_cylinder((0.0, 0.0, 1.3 * s), (0.0, 0.0, 2.6 * s), 0.08 * s), _STEM, "Mil"),
        (_cylinder((0.0, 0.0, 2.6 * s), (0.0, 0.0, 2.72 * s), 0.85 * s), _WHEEL, "El çarkı"),
    ]


def _clip_front_half(mesh: MeshData, y_cut: float = 0.015) -> MeshData:
    x, y, z, i, j, k = mesh
    if not x or not i:
        return mesh
    ni, nj, nk = [], [], []
    for a, b, c in zip(i, j, k, strict=False):
        if (y[a] + y[b] + y[c]) / 3.0 <= y_cut:
            ni.append(a)
            nj.append(b)
            nk.append(c)
    return x, y, z, ni, nj, nk


def _transform_part(mesh: MeshData, name: str, travel_z: float, disc_angle: float) -> MeshData:
    x, y, z, i, j, k = mesh
    if not x:
        return mesh
    if name in {"Mil", "El çarkı", "İç Klape"} and travel_z:
        return list(x), list(y), [zv + travel_z for zv in z], list(i), list(j), list(k)
    if name in {"Klape/Disk", "Küresel Klape"} and disc_angle:
        ca, sa = math.cos(disc_angle), math.sin(disc_angle)
        nx = [xv * ca - yv * sa for xv, yv in zip(x, y, strict=False)]
        ny = [xv * sa + yv * ca for xv, yv in zip(x, y, strict=False)]
        return nx, ny, list(z), list(i), list(j), list(k)
    return mesh


def _internal_trim_parts(s: float, vtype: str, opening_frac: float) -> list[tuple[MeshData, str, str]]:
    if vtype == "globe":
        lift = 0.30 * s * opening_frac
        seat = _cylinder((0.0, 0.0, -0.08 * s), (0.0, 0.0, 0.02 * s), 0.34 * s, segments=24)
        plug = _frustum((0.0, 0.0, -0.14 * s + lift), (0.0, 0.0, 0.24 * s + lift), 0.12 * s, 0.28 * s, segments=24)
        lower_stem = _cylinder((0.0, 0.0, 0.22 * s + lift), (0.0, 0.0, 1.32 * s + lift), 0.065 * s, segments=16)
        return [(seat, _DISC, "Sit Halkası"), (plug, _DISC, "İç Klape"), (lower_stem, _STEM, "İç Mil")]
    if vtype == "angle_cage":
        lift = 0.48 * s * opening_frac
        seat = _cylinder((0.0, 0.0, -0.08 * s), (0.0, 0.0, 0.02 * s), 0.40 * s, segments=24)
        piston = _cylinder((0.0, 0.0, -0.02 * s + lift), (0.0, 0.0, 0.38 * s + lift), 0.36 * s, segments=24)
        return [(seat, _DISC, "Sit Halkası"), (piston, _DISC, "İç Klape")]
    return []


def _flow_streamline_traces(s: float, vtype: str, opening_frac: float, flow_regime: str) -> list[go.Scatter3d]:
    color = _REGIME_COLORS.get(flow_regime, _REGIME_COLORS["normal"])
    op = max(0.05, min(1.0, opening_frac))
    traces: list[go.Scatter3d] = []
    for lane_idx in range(5):
        rel = (lane_idx / 4.0) * 2.0 - 1.0
        ang = rel * 2.0
        rad = 0.2 + 0.65 * abs(rel)
        y0 = math.sin(ang) * rad
        z0 = math.cos(ang) * rad * (0.0 if rel == 0.0 else 0.7)
        if vtype == "butterfly":
            r_pipe = 0.44 * s
            deflect = (1.0 if lane_idx % 2 == 0 else -1.0) * (0.14 + 0.24 * (1.0 - op)) * s
            pts = [
                (-1.55 * s, y0 * r_pipe, z0 * r_pipe),
                (-0.65 * s, y0 * r_pipe * 0.9, z0 * r_pipe * 0.9),
                (0.0, y0 * r_pipe * 0.7 + deflect, z0 * r_pipe * 0.7),
                (0.65 * s, y0 * r_pipe * 0.8 + deflect * 0.3, z0 * r_pipe * 0.8),
                (1.55 * s, y0 * r_pipe, z0 * r_pipe),
            ]
        elif vtype == "ball":
            r_pipe = 0.36 * s
            throat = 0.20 + 0.65 * op
            pts = [
                (-1.90 * s, y0 * r_pipe, z0 * r_pipe),
                (-0.78 * s, y0 * r_pipe * 0.78, z0 * r_pipe * 0.78),
                (0.0, y0 * r_pipe * throat, z0 * r_pipe * throat),
                (0.78 * s, y0 * r_pipe * 0.75, z0 * r_pipe * 0.75),
                (1.90 * s, y0 * r_pipe, z0 * r_pipe),
            ]
        elif vtype == "angle_cage":
            r_pipe = 0.34 * s
            z_port = (0.14 + 0.48 * op) * s
            pts = [
                (-2.0 * s, y0 * r_pipe, z0 * r_pipe),
                (-0.75 * s, y0 * r_pipe * 0.8, -0.08 * s),
                (0.0, y0 * 0.24 * s, z_port),
                (0.75 * s, y0 * r_pipe * 0.8, 0.10 * s),
                (2.0 * s, y0 * r_pipe, z0 * r_pipe),
            ]
        else:
            r_pipe = 0.34 * s
            z_throat = (0.04 + 0.26 * op) * s
            y_byp = (1.0 if lane_idx % 2 == 0 else -1.0) * (0.16 + 0.10 * abs(rel)) * s
            pts = [
                (-2.0 * s, y0 * r_pipe, z0 * r_pipe),
                (-0.75 * s, y0 * r_pipe * 0.78, -0.14 * s),
                (0.0, y_byp, z_throat),
                (0.75 * s, y0 * r_pipe * 0.78, 0.12 * s),
                (2.0 * s, y0 * r_pipe, z0 * r_pipe),
            ]
        traces.append(
            go.Scatter3d(
                x=[p[0] for p in pts],
                y=[p[1] for p in pts],
                z=[p[2] for p in pts],
                mode="lines",
                line=dict(color=color, width=5),
                opacity=0.85,
                showlegend=False,
                hoverinfo="skip",
            )
        )
    return traces


def build_valve_figure(
    dn_mm: float = 50.0,
    valve_type: str = "globe",
    *,
    view_mode: str = "solid",
    opening_pct: float = 70.0,
    show_flow: bool = False,
    flow_regime: str = "normal",
) -> go.Figure:
    """Build a parametric control valve 3D figure with optional cutaway/x-ray and internal flow."""
    s = max(0.4, min(2.5, float(dn_mm) / 100.0))
    vtype = _VALVE_TYPE_ALIASES.get(str(valve_type).lower().strip(), "globe")
    mode = view_mode if view_mode in {"cutaway", "xray", "solid"} else "solid"
    op_frac = max(0.05, min(1.0, float(opening_pct) / 100.0))
    travel_z = 0.25 * s * op_frac
    disc_angle = op_frac * (math.pi / 2.0)

    raw_parts = build_valve_parts(dn_mm, valve_type=valve_type)
    traces: list[Any] = []
    for mesh, color, name in raw_parts:
        is_casing = name in _OUTER_CASING_PARTS
        clip_cutaway = is_casing or (vtype == "angle_cage" and name == "Kafes")
        if mode != "solid":
            mesh = _transform_part(mesh, name, travel_z, disc_angle)
        opacity = 1.0
        if mode == "cutaway" and clip_cutaway:
            mesh = _clip_front_half(mesh, y_cut=0.015 * s)
        elif mode == "xray" and is_casing:
            opacity = 0.24
        if mesh[3]:
            traces.append(_mesh(*mesh, color, name, opacity=opacity))

    if mode != "solid":
        for mesh, color, name in _internal_trim_parts(s, vtype, op_frac):
            traces.append(_mesh(*mesh, color, name, opacity=1.0))

    if show_flow:
        traces.extend(_flow_streamline_traces(s, vtype, op_frac, flow_regime))

    fig = go.Figure(data=traces)
    scene_cfg: dict[str, Any] = dict(
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        zaxis=dict(visible=False),
        aspectmode="data",
        camera=dict(eye=dict(x=1.45, y=1.75, z=1.1)),
    )
    if mode != "solid" or show_flow:
        scene_cfg["bgcolor"] = "#071321"
    fig.update_layout(
        title=f"3D Vana Modeli — DN{int(round(float(dn_mm)))}",
        scene=scene_cfg,
        height=520,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    return fig

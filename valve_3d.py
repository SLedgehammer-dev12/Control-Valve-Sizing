"""Parametric 3D control valve geometry rendered with plotly Mesh3d and Three.js."""

from __future__ import annotations

import math

import plotly.graph_objects as go

_BODY = "#94a3b8"
_BONNET = "#64748b"
_STEM = "#475569"
_WHEEL = "#ef4444"
_FLANGE = "#2563eb"
_DISC = "#f59e0b"
_ARROW = "#10b981"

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


def _mesh(x: list[float], y: list[float], z: list[float], i: list[int], j: list[int], k: list[int], color: str, name: str) -> go.Mesh3d:
    return go.Mesh3d(
        x=x, y=y, z=z, i=i, j=j, k=k,
        color=color, name=name, showlegend=False, flatshading=True,
        lighting=dict(ambient=0.6, diffuse=0.8, specular=0.2, roughness=0.6),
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


def build_valve_figure(dn_mm: float = 50.0, valve_type: str = "globe") -> go.Figure:
    """Build a stylized parametric control valve figure sized by DN and valve style."""
    fig = go.Figure(data=[_mesh(*mesh, color, name) for mesh, color, name in build_valve_parts(dn_mm, valve_type=valve_type)])
    fig.update_layout(
        title=f"3D Vana Modeli — DN{int(round(float(dn_mm)))}",
        scene=dict(
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
            zaxis=dict(visible=False),
            aspectmode="data",
            camera=dict(eye=dict(x=1.6, y=1.6, z=1.2)),
        ),
        height=520,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    return fig

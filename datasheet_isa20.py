"""ISA Form 20 (ISA-S20.50) Control Valve Specification Sheet generator.

Produces engineering procurement datasheets compliant with ISA-20,
IEC 60534, ASME B16.34, and ISO 15848-1 standards in Markdown and HTML/Excel formats.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class ProcessConditionRow:
    """Operating condition metrics for a single operational state in ISA-20."""

    case_name: str
    flow: float
    flow_unit: str
    p1_bar_a: float
    p2_bar_a: float
    delta_p_bar: float
    temperature_c: float
    density_or_mw: float
    viscosity_cp: float
    calculated_cv: float
    opening_percent: float
    noise_dba: float | None
    velocity_m_s: float | None


@dataclass(frozen=True)
class ISA20Datasheet:
    """Universal ISA-20 Control Valve Specification Sheet."""

    tag_number: str
    service_description: str
    line_number: str
    pid_number: str
    date_iso: str
    service_type: str
    fluid_name: str
    valve_dn_mm: int
    valve_inch: str
    valve_style: str
    pressure_class: str
    end_connections: str
    body_material: str
    bonnet_type: str
    packing_type: str
    emission_standard: str
    trim_type: str
    trim_characteristic: str
    rated_cv: float
    leakage_class: str
    plug_material: str
    seat_material: str
    stem_material: str
    actuator_type: str
    actuator_model: str
    fail_action: str
    actuator_thrust_n: float
    air_supply_bar: float
    positioner: str
    cases: list[ProcessConditionRow] = field(default_factory=list)
    engineering_notes: list[str] = field(default_factory=list)


def build_isa20_datasheet(
    tag_number: str,
    service_description: str,
    line_number: str,
    pid_number: str,
    service_type: str,
    fluid_name: str,
    sizing_result: dict[str, Any],
    multicase_cases: list[dict[str, Any]] | None = None,
    vendor_key: str = "fisher_globe_eqpct",
    body_material: str = "WCB",
    bonnet_type: str = "Standard",
    end_connections: str = "Flanged ASME B16.5 RF",
    packing_guidance: Any = None,
) -> ISA20Datasheet:
    """Construct an ISA-20 datasheet data object from sizing results and metadata."""
    from vendor_catalog import get_vendor_definition

    vendor = get_vendor_definition(vendor_key)
    spec = sizing_result.get("valve_spec", {})
    act_sel = sizing_result.get("actuator_selection") or {}

    p_class = spec.get("pressure_class_recommended", "CL150")
    if "derated_mawp_bar" in spec:
        p_class = f"{p_class} (MAWP {spec['derated_mawp_bar']:.1f} bar)"

    leak_cls = spec.get("leakage_class_recommended", "IV")
    fail_safe = spec.get("fail_safe_recommended", "Fail-Closed")

    trim_notes = sizing_result.get("trim_guidance", [])
    severe_type = trim_notes[0] if trim_notes else "Standard Equal-Percentage"

    packing_name = packing_guidance.packing_type if packing_guidance else "Canl\u0131 Y\u00fcklemeli PTFE V-Halka"
    emiss_std = packing_guidance.emission_class if packing_guidance else "ISO 15848-1 Class BH / API 641"

    thrust_val = 0.0
    act_t = sizing_result.get("actuator_thrust_n")
    if isinstance(act_t, dict):
        thrust_val = float(act_t.get("total_n", 0.0))
    elif act_t is not None:
        thrust_val = float(act_t)

    act_model = act_sel.get("model", "Pn\u00f6matik Diyafram / Yay D\u00f6n\u00fc\u015fl\u00fc")

    case_rows: list[ProcessConditionRow] = []
    if multicase_cases:
        for c in multicase_cases:
            case_rows.append(
                ProcessConditionRow(
                    case_name=c.get("name", "Normal"),
                    flow=float(c.get("flow", 0.0)),
                    flow_unit=c.get("flow_unit", "m3/h"),
                    p1_bar_a=float(c.get("p1_bar_a", 0.0)),
                    p2_bar_a=float(c.get("p2_bar_a", 0.0)),
                    delta_p_bar=float(c.get("p1_bar_a", 0.0) - c.get("p2_bar_a", 0.0)),
                    temperature_c=float(c.get("temperature_c", 25.0)),
                    density_or_mw=float(c.get("density", 998.0)),
                    viscosity_cp=float(c.get("viscosity_cp", 1.0)),
                    calculated_cv=float(c.get("required_cv", sizing_result.get("required_cv", 0.0))),
                    opening_percent=float(c.get("opening_percent", sizing_result.get("opening_percent", 0.0))),
                    noise_dba=c.get("noise_dba"),
                    velocity_m_s=c.get("velocity_m_s"),
                )
            )
    else:
        vel = sizing_result.get("velocity", {})
        extra = sizing_result.get("extra") or sizing_result
        case_rows.append(
            ProcessConditionRow(
                case_name="Normal (Duty)",
                flow=float(extra.get("flow", 100.0)),
                flow_unit="m3/h" if service_type.lower() == "liquid" else ("Nm3/h" if service_type.lower() == "gas" else "kg/h"),
                p1_bar_a=float(extra.get("p1", 5.0)),
                p2_bar_a=float(extra.get("p2", 3.0)),
                delta_p_bar=float(sizing_result.get("delta_p_bar", 2.0)),
                temperature_c=float(extra.get("temperature_c", 25.0)),
                density_or_mw=float(extra.get("density", 998.0)),
                viscosity_cp=float(extra.get("viscosity_cp", 1.0)),
                calculated_cv=float(sizing_result.get("required_cv", 0.0)),
                opening_percent=float(sizing_result.get("opening_percent", 0.0)),
                noise_dba=sizing_result.get("noise_db"),
                velocity_m_s=vel.get("pipe_out_m_s"),
            )
        )

    notes = [
        "Vana boyutlandırması IEC 60534 ve ISA-75.01 standartlarına göre yapılmıştır.",
        "Basınç-sıcaklık (P-T) de-rating dayanımı ASME B16.34 standardına uygundur.",
        "Sit kaçak sınıfı ANSI FCI 70-2 / IEC 60534-4 uyarınca test edilecektir.",
    ]
    try:
        from vendor_catalog import find_catalog_matches

        req_cv = float(sizing_result.get("required_cv", 0.0))
        if req_cv > 0:
            top_m = find_catalog_matches(req_cv)
            if top_m:
                v_names = ", ".join(
                    f"{m['manufacturer']} {m['model_name']} (DN{m['dn_mm']}, %{m['opening_percent']:.0f})" for m in top_m[:3]
                )
                notes.append(f"Uyumlu Global Modeller: {v_names}.")
    except Exception:
        pass
    if packing_guidance and packing_guidance.nace_mr0175_compliant:
        notes.append("Ekşi gaz servisi için tüm ıslak parçalar NACE MR0175 / ISO 15156 standardına uygun olmalıdır.")

    extra = sizing_result.get("extra") or sizing_result
    if bonnet_type in ("Standard", "Standart"):
        from valve_selection import recommend_bonnet_type

        temp_val = float(extra.get("temperature_c", 25.0))
        bonnet_type = recommend_bonnet_type(temp_val, service_type, fluid_name)

    inter = sizing_result.get("intermediate_values", {}) or {}
    p1_val = float(extra.get("p1", 5.0))
    p2_val = float(extra.get("p2", 3.0))

    vel_dict = sizing_result.get("velocity", {}) or {}
    flashing_info = extra.get("flashing") if isinstance(extra.get("flashing"), dict) else None
    srv = service_type.strip().lower()
    if srv == "liquid" and flashing_info and vel_dict.get("two_phase_out_m_s"):
        vel_val = vel_dict.get("two_phase_out_m_s")
        dens_val = float(flashing_info.get("rho_tp_kg_m3", extra.get("density", 1000.0)))
    else:
        vel_val = vel_dict.get("pipe_out_m_s")
        dens_in = float(extra.get("density", 1000.0))
        dens_val = (
            max(dens_in * (p2_val / p1_val), 0.01)
            if srv in ("gas", "steam") and p1_val > 0 and p2_val > 0
            else dens_in
        )
    if vel_val:
        from safety_piping import check_erosional_velocity

        eros_check = check_erosional_velocity(float(vel_val), dens_val)
        if eros_check.is_velocity_exceeded:
            notes.append(
                f"API 14E Uyarısı: Boru hızı ({float(vel_val):.2f} m/s) erozyonel limiti "
                f"({eros_check.erosional_limit_m_s:.2f} m/s) aşıyor! Çıkış borusu genişletilmelidir."
            )

    rated_cv = float(sizing_result.get("rated_cv", 0.0))
    if rated_cv > 0:
        from safety_piping import calc_wide_open_relief_capacity

        valve_meta = sizing_result.get("valve_meta", {}) or {}
        relief_fluid_data: dict[str, Any] = dict(extra)
        if srv == "gas":
            if "molecular_weight" not in relief_fluid_data and "density_or_mw" in extra:
                relief_fluid_data["molecular_weight"] = extra["density_or_mw"]
            if "z" not in relief_fluid_data and "Z" in inter:
                relief_fluid_data["z"] = inter["Z"]
            if "specific_heat_ratio" not in relief_fluid_data and "k" in inter:
                relief_fluid_data["specific_heat_ratio"] = inter["k"]
            if "xt" not in relief_fluid_data or relief_fluid_data["xt"] is None:
                relief_fluid_data["xt"] = extra.get("xtp") or inter.get("xTP") or inter.get("xT") or valve_meta.get("xT") or 0.70
        elif srv == "steam":
            if "density_kg_m3" not in relief_fluid_data and "density" in extra:
                relief_fluid_data["density_kg_m3"] = extra["density"]
            if "specific_heat_ratio" not in relief_fluid_data and "k" in inter:
                relief_fluid_data["specific_heat_ratio"] = inter["k"]
            if "xt" not in relief_fluid_data or relief_fluid_data["xt"] is None:
                relief_fluid_data["xt"] = extra.get("xtp") or inter.get("xTP") or inter.get("xT") or valve_meta.get("xT") or 0.70
        else:
            if "vapor_pressure_bar_a" not in relief_fluid_data and "Pv_bar" in inter:
                relief_fluid_data["vapor_pressure_bar_a"] = inter["Pv_bar"]
            if "critical_pressure_bar_a" not in relief_fluid_data and "Pc_bar" in inter:
                relief_fluid_data["critical_pressure_bar_a"] = inter["Pc_bar"]
            if "fl" not in relief_fluid_data:
                fl_inter = inter.get("FL") or inter.get("FL_valve_only") or valve_meta.get("FL")
                if fl_inter is not None:
                    relief_fluid_data["fl"] = fl_inter

        relief_analysis = calc_wide_open_relief_capacity(
            service=srv,
            rated_cv=rated_cv,
            inlet_pressure_bar_a=p1_val,
            relief_pressure_bar_a=p2_val * 1.1,
            fluid_data=relief_fluid_data,
        )
        notes.append(
            f"API 520 Wide-Open Arıza Tahliye Kapasitesi (PSV Load): "
            f"{relief_analysis.wide_open_flow_rate:.1f} {relief_analysis.flow_unit}."
        )

    noise_db = sizing_result.get("noise_db")
    if noise_db and float(noise_db) > 85.0:
        from valve_noise import evaluate_noise_attenuation

        dp_val = float(sizing_result.get("delta_p_bar", 1.0))
        att = evaluate_noise_attenuation(float(noise_db), service_type, dp_val)
        notes.append(f"Akustik İyileştirme ({float(noise_db):.1f} dBA): {att.recommended_treatment}.")

    return ISA20Datasheet(
        tag_number=tag_number or "CV-101",
        service_description=service_description or "Proses Kontrol Vanas\u0131",
        line_number=line_number or "4\"-P-101-CS",
        pid_number=pid_number or "PID-001",
        date_iso=datetime.now(UTC).strftime("%Y-%m-%d"),
        service_type=service_type.upper(),
        fluid_name=fluid_name,
        valve_dn_mm=int(sizing_result.get("valve_dn_mm", 50)),
        valve_inch=str(sizing_result.get("valve_inch", '2"')),
        valve_style=vendor.style,
        pressure_class=p_class,
        end_connections=end_connections,
        body_material=body_material,
        bonnet_type=bonnet_type,
        packing_type=packing_name,
        emission_standard=emiss_std,
        trim_type=severe_type,
        trim_characteristic=str(
            extra.get("flow_characteristic")
            or sizing_result.get("flow_characteristic")
            or sizing_result.get("valve_meta", {}).get("characteristic")
            or "Equal Percentage"
        ),
        rated_cv=float(sizing_result.get("rated_cv", 0.0)),
        leakage_class=f"Class {leak_cls}",
        plug_material="316SS + Stellite 6 Kaplama",
        seat_material="Stellite 6 / CoCr",
        stem_material="17-4PH / Inconel 718",
        actuator_type="Pn\u00f6matik Diyafram",
        actuator_model=act_model,
        fail_action=fail_safe,
        actuator_thrust_n=thrust_val,
        air_supply_bar=float(
            getattr(act_sel.get("details"), "supply_bar", 4.0)
            if isinstance(act_sel, dict)
            else 4.0
        ),
        positioner="Ak\u0131ll\u0131 Pozisyoner (Smart HART 4-20 mA)",
        cases=case_rows,
        engineering_notes=notes,
    )


def generate_isa20_markdown(sheet: ISA20Datasheet) -> str:
    """Generate an ISA-20 datasheet formatted in Markdown."""
    lines = [
        f"# ISA-20 KONTROL VANASI VER\u0130 SAYFASI (DATASHEET) — {sheet.tag_number}",
        "",
        f"**Tarih:** {sheet.date_iso} | **Hizmet:** {sheet.service_description} | **Hat No:** {sheet.line_number} | **P&ID:** {sheet.pid_number}",
        "",
        "## 1. Genel Bilgiler",
        f"- **Tag No:** {sheet.tag_number}",
        f"- **Ak\u0131\u015fkan:** {sheet.fluid_name} ({sheet.service_type})",
        f"- **Vana \u00c7ap\u0131:** DN{sheet.valve_dn_mm} ({sheet.valve_inch})",
        f"- **G\u00f6vde Tipi:** {sheet.valve_style}",
        f"- **Bas\u0131n\u00e7 S\u0131n\u0131f\u0131 (Rating):** {sheet.pressure_class}",
        f"- **Ba\u011flant\u0131 Tipi:** {sheet.end_connections}",
        f"- **G\u00f6vde Malzemesi:** {sheet.body_material}",
        f"- **Bonnet Tipi:** {sheet.bonnet_type}",
        f"- **Salmastra Tipi:** {sheet.packing_type}",
        f"- **Ka\u00e7ak Emisyon Standard\u0131:** {sheet.emission_standard}",
        "",
        "## 2. Trim Bilgileri",
        f"- **Trim Tipi:** {sheet.trim_type}",
        f"- **Ak\u0131\u015f Karakteristi\u011fi:** {sheet.trim_characteristic}",
        f"- **Nominal Kapasite (Rated Cv):** {sheet.rated_cv:.1f}",
        f"- **Sit Ka\u00e7ak S\u0131n\u0131f\u0131:** {sheet.leakage_class}",
        f"- **Klape (Plug) Malzemesi:** {sheet.plug_material}",
        f"- **Sit Malzemesi:** {sheet.seat_material}",
        f"- **Mil (Stem) Malzemesi:** {sheet.stem_material}",
        "",
        "## 3. Akt\u00fcat\u00f6r ve Enstr\u00fcman",
        f"- **Akt\u00fcat\u00f6r Modeli:** {sheet.actuator_model}",
        f"- **Ar\u0131za Konumu (Fail Action):** {sheet.fail_action}",
        f"- **Gereken Kapatma Kuvveti:** {sheet.actuator_thrust_n:.1f} N",
        f"- **Hava Besleme Bas\u0131nc\u0131:** {sheet.air_supply_bar:.1f} bar(g)",
        f"- **Pozisyoner:** {sheet.positioner}",
        "",
        "## 4. \u00c7al\u0131\u015fma Ko\u015fullar\u0131 Tablosu (Process Operating Conditions)",
        "",
        "| Parametre | " + " | ".join(c.case_name for c in sheet.cases) + " |",
        "| :--- | " + " | ".join(":---:" for _ in sheet.cases) + " |",
        "| Debi | " + " | ".join(f"{c.flow:.1f} {c.flow_unit}" for c in sheet.cases) + " |",
        "| Giri\u015f Bas\u0131nc\u0131 P1 [bar(a)] | " + " | ".join(f"{c.p1_bar_a:.2f}" for c in sheet.cases) + " |",
        "| \u00c7\u0131k\u0131\u015f Bas\u0131nc\u0131 P2 [bar(a)] | " + " | ".join(f"{c.p2_bar_a:.2f}" for c in sheet.cases) + " |",
        "| Fark Bas\u0131n\u00e7 DeltaP [bar] | " + " | ".join(f"{c.delta_p_bar:.2f}" for c in sheet.cases) + " |",
        "| S\u0131cakl\u0131k [\u00b0C] | " + " | ".join(f"{c.temperature_c:.1f}" for c in sheet.cases) + " |",
        "| Hesaplanan Gerekli Cv | " + " | ".join(f"{c.calculated_cv:.2f}" for c in sheet.cases) + " |",
        "| Vana A\u00e7\u0131kl\u0131\u011f\u0131 | " + " | ".join(f"%{c.opening_percent:.1f}" for c in sheet.cases) + " |",
    ]
    if any(c.noise_dba is not None for c in sheet.cases):
        lines.append(
            "| G\u00fcr\u00fclt\u00fc dB(A) | " + " | ".join(f"{c.noise_dba:.1f}" if c.noise_dba else "-" for c in sheet.cases) + " |"
        )
    if any(c.velocity_m_s is not None for c in sheet.cases):
        vel_cells = " | ".join(f"{c.velocity_m_s:.2f}" if c.velocity_m_s else "-" for c in sheet.cases)
        lines.append(f"| Boru Çıkış Hızı [m/s] | {vel_cells} |")

    lines.extend(["", "## 5. M\u00fchendislik Notlar\u0131 ve Standartlar"])
    for n in sheet.engineering_notes:
        lines.append(f"- {n}")

    return "\n".join(lines) + "\n"


def _excel_safe(value: str) -> str:
    text = str(value)
    if text and text[0] in ("=", "+", "@", "\t", "\r"):
        return f"'{text}"
    if text.startswith("-") and len(text) > 1:
        try:
            float(text)
        except ValueError:
            return f"'{text}"
    return text


def _html_cell_escape(value: str) -> str:
    return html.escape(_excel_safe(value))


def generate_isa20_html(sheet: ISA20Datasheet) -> str:
    """Generate a cleanly styled HTML / Excel-compatible table for ISA-20 datasheet."""
    cases_th = "".join(
        f"<th style='border:1px solid #999;padding:6px;background:#f2f5f8;'>{_html_cell_escape(c.case_name)}</th>"
        for c in sheet.cases
    )
    flow_td = "".join(
        f"<td style='border:1px solid #999;padding:6px;text-align:center;'>{c.flow:.1f} {_html_cell_escape(c.flow_unit)}</td>"
        for c in sheet.cases
    )
    p1_td = "".join(f"<td style='border:1px solid #999;padding:6px;text-align:center;'>{c.p1_bar_a:.2f}</td>" for c in sheet.cases)
    p2_td = "".join(f"<td style='border:1px solid #999;padding:6px;text-align:center;'>{c.p2_bar_a:.2f}</td>" for c in sheet.cases)
    dp_td = "".join(f"<td style='border:1px solid #999;padding:6px;text-align:center;'>{c.delta_p_bar:.2f}</td>" for c in sheet.cases)
    t_td = "".join(f"<td style='border:1px solid #999;padding:6px;text-align:center;'>{c.temperature_c:.1f}</td>" for c in sheet.cases)
    cv_td = "".join(f"<td style='border:1px solid #999;padding:6px;text-align:center;'><b>{c.calculated_cv:.2f}</b></td>" for c in sheet.cases)
    open_td = "".join(f"<td style='border:1px solid #999;padding:6px;text-align:center;'><b>%{c.opening_percent:.1f}</b></td>" for c in sheet.cases)

    notes_html = "".join(f"<li>{_html_cell_escape(n)}</li>" for n in sheet.engineering_notes)

    tag_number = _html_cell_escape(sheet.tag_number)
    date_iso = _html_cell_escape(sheet.date_iso)
    service_description = _html_cell_escape(sheet.service_description)
    fluid_name = _html_cell_escape(sheet.fluid_name)
    service_type = _html_cell_escape(sheet.service_type)
    line_number = _html_cell_escape(sheet.line_number)
    pid_number = _html_cell_escape(sheet.pid_number)
    valve_inch = _html_cell_escape(sheet.valve_inch)
    valve_style = _html_cell_escape(sheet.valve_style)
    pressure_class = _html_cell_escape(sheet.pressure_class)
    end_connections = _html_cell_escape(sheet.end_connections)
    body_material = _html_cell_escape(sheet.body_material)
    bonnet_type = _html_cell_escape(sheet.bonnet_type)
    packing_type = _html_cell_escape(sheet.packing_type)
    emission_standard = _html_cell_escape(sheet.emission_standard)
    trim_type = _html_cell_escape(sheet.trim_type)
    trim_characteristic = _html_cell_escape(sheet.trim_characteristic)
    leakage_class = _html_cell_escape(sheet.leakage_class)
    plug_material = _html_cell_escape(sheet.plug_material)
    seat_material = _html_cell_escape(sheet.seat_material)
    stem_material = _html_cell_escape(sheet.stem_material)
    actuator_type = _html_cell_escape(sheet.actuator_type)
    actuator_model = _html_cell_escape(sheet.actuator_model)
    fail_action = _html_cell_escape(sheet.fail_action)
    positioner = _html_cell_escape(sheet.positioner)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>ISA-20 Datasheet - {tag_number}</title>
<style>
body {{ font-family: Arial, sans-serif; font-size: 13px; color: #333; margin: 20px; }}
table {{ border-collapse: collapse; width: 100%; margin-bottom: 20px; }}
th, td {{ border: 1px solid #bbb; padding: 6px 10px; }}
th {{ background-color: #12344d; color: white; text-align: left; }}
.section-title {{ background-color: #e2eaf0; font-weight: bold; color: #12344d; }}
</style>
</head>
<body>
<h2>ISA FORM 20 — KONTROL VANASI SPESİFİKASYON VERİ SAYFASI</h2>
<table>
  <tr><th colspan="4" style="background:#12344d;color:white;">PROJE VE GENEL BİLGİLER</th></tr>
  <tr><td><b>Vana Tag No:</b></td><td>{tag_number}</td><td><b>Tarih:</b></td><td>{date_iso}</td></tr>
  <tr>
    <td><b>Hizmet Tanımı:</b></td><td>{service_description}</td>
    <td><b>Akışkan:</b></td><td>{fluid_name} ({service_type})</td>
  </tr>
  <tr><td><b>Hat No:</b></td><td>{line_number}</td><td><b>P&ID No:</b></td><td>{pid_number}</td></tr>
</table>

<table>
  <tr><th colspan="4">VANA GÖVDE VE BAĞLANTI SPESİFİKASYONU</th></tr>
  <tr>
    <td><b>Anma Çapı:</b></td><td>DN{sheet.valve_dn_mm} ({valve_inch})</td>
    <td><b>Gövde Tipi:</b></td><td>{valve_style}</td>
  </tr>
  <tr>
    <td><b>Basınç Sınıfı:</b></td><td>{pressure_class}</td>
    <td><b>Bağlantı Tipi:</b></td><td>{end_connections}</td>
  </tr>
  <tr>
    <td><b>Gövde Malzemesi:</b></td><td>{body_material}</td>
    <td><b>Bonnet Tipi:</b></td><td>{bonnet_type}</td>
  </tr>
  <tr>
    <td><b>Salmastra:</b></td><td>{packing_type}</td>
    <td><b>Kaçak Standardı:</b></td><td>{emission_standard}</td>
  </tr>
</table>

<table>
  <tr><th colspan="4">TRİM VE SIZDIRMAZLIK SPESİFİKASYONU</th></tr>
  <tr>
    <td><b>Trim Tipi:</b></td><td>{trim_type}</td>
    <td><b>Akış Karakteristiği:</b></td><td>{trim_characteristic}</td>
  </tr>
  <tr>
    <td><b>Nominal Kapasite (Rated Cv):</b></td><td>{sheet.rated_cv:.1f}</td>
    <td><b>Sit Kaçak Sınıfı:</b></td><td>{leakage_class}</td>
  </tr>
  <tr>
    <td><b>Klape Malzemesi:</b></td><td>{plug_material}</td>
    <td><b>Sit Malzemesi:</b></td><td>{seat_material}</td>
  </tr>
  <tr><td><b>Mil Malzemesi:</b></td><td>{stem_material}</td><td><b>Test Standardı:</b></td><td>ANSI FCI 70-2 / IEC 60534-4</td></tr>
</table>

<table>
  <tr><th colspan="4">AKTÜATÖR VE POZİSYONER</th></tr>
  <tr>
    <td><b>Aktüatör Tipi:</b></td><td>{actuator_type}</td>
    <td><b>Aktüatör Modeli:</b></td><td>{actuator_model}</td>
  </tr>
  <tr>
    <td><b>Arıza Konumu:</b></td><td>{fail_action}</td>
    <td><b>Gereken Kuvvet:</b></td><td>{sheet.actuator_thrust_n:.1f} N</td>
  </tr>
  <tr><td><b>Hava Beslemesi:</b></td><td>{sheet.air_supply_bar:.1f} bar(g)</td><td><b>Pozisyoner:</b></td><td>{positioner}</td></tr>
</table>

<table>
  <tr><th colspan="{len(sheet.cases) + 1}">PROSES ÇALIŞMA KOŞULLARI (PROCESS CONDITIONS)</th></tr>
  <tr><th>Parametre</th>{cases_th}</tr>
  <tr><td>Debi</td>{flow_td}</tr>
  <tr><td>Giriş Basıncı P1 [bar(a)]</td>{p1_td}</tr>
  <tr><td>Çıkış Basıncı P2 [bar(a)]</td>{p2_td}</tr>
  <tr><td>Fark Basınç DeltaP [bar]</td>{dp_td}</tr>
  <tr><td>Sıcaklık [°C]</td>{t_td}</tr>
  <tr><td>Hesaplanan Gerekli Cv</td>{cv_td}</tr>
  <tr><td>Vana Açıklığı (%)</td>{open_td}</tr>
</table>

<h3>MÜHENDİSLİK NOTLARI</h3>
<ul>
{notes_html}
</ul>
</body>
</html>
"""

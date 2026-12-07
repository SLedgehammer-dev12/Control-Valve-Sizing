"""Multi-case operating conditions (Min, Normal, Max) control valve sizing engine.

Evaluates valve candidate series across simultaneous operating regimes to verify:
- Minimum controllable flow (opening >= 10% to prevent wire-drawing and seat erosion)
- Normal duty point controllability (opening between 40% and 75%)
- Maximum upset / design capacity (opening <= 85-90% to maintain control margin)
- Process turndown ratio against valve rangeability
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from valve_sizing import (
    DEFAULT_RANGEABILITY,
    DEFAULT_VALVE_SERIES,
    GasSizingInput,
    LiquidSizingInput,
    SteamSizingInput,
    ValveSize,
    size_gas_valve,
    size_liquid_valve,
    size_steam_valve,
)


@dataclass(frozen=True)
class OperatingCase:
    """Operating conditions for a single operational state."""

    name: str
    flow: float
    p1_bar_a: float
    p2_bar_a: float
    temperature_c: float
    extra_props: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CaseSizingDetail:
    """Detailed sizing metrics for an operating case on a specific valve."""

    name: str
    flow: float
    p1_bar_a: float
    p2_bar_a: float
    temperature_c: float
    required_cv: float
    opening_pct: float
    is_choked: bool
    status: str
    warnings: list[str]


@dataclass(frozen=True)
class MultiCaseCandidate:
    """Candidate valve evaluation across all operating cases."""

    valve: ValveSize
    case_details: dict[str, CaseSizingDetail]
    opening_min_pct: float
    opening_norm_pct: float
    opening_max_pct: float
    is_acceptable: bool
    is_recommended: bool
    status_label: str
    evaluation_notes: list[str]


@dataclass(frozen=True)
class SplitRangeSolution:
    """Parallel dual-valve split-range system configuration."""

    small_valve: ValveSize
    large_valve: ValveSize
    small_valve_cv_rated: float
    large_valve_cv_rated: float
    total_cv_rated: float
    small_valve_opening_at_min_pct: float
    large_valve_opening_at_max_pct: float
    signal_range_small: str
    signal_range_large: str
    overlap_range: str
    combined_rangeability: float
    recommendations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MultiCaseAnalysis:
    """Comprehensive multi-case sizing analysis result."""

    service: str
    cases: list[OperatingCase]
    turndown_ratio: float
    recommended: MultiCaseCandidate | None
    candidates: list[MultiCaseCandidate]
    overall_summary: str
    warnings: list[str]
    cv_turndown_ratio: float = 1.0
    split_range: SplitRangeSolution | None = None

    def to_isa20_process_cases(self, candidate: MultiCaseCandidate | None = None) -> list[dict[str, Any]]:
        """Convert operating case results into ISA Form 20 process condition rows."""
        target = candidate or self.recommended or (self.candidates[0] if self.candidates else None)
        flow_unit = "m3/h" if self.service == "liquid" else ("Nm3/h" if self.service == "gas" else "kg/h")
        rows: list[dict[str, Any]] = []
        for case in self.cases:
            detail = target.case_details.get(case.name) if target else None
            rows.append({
                "name": case.name,
                "flow": case.flow,
                "flow_unit": flow_unit,
                "p1_bar_a": case.p1_bar_a,
                "p2_bar_a": case.p2_bar_a,
                "temperature_c": case.temperature_c,
                "required_cv": detail.required_cv if detail else 0.0,
                "opening_percent": detail.opening_pct if detail else 0.0,
            })
        return rows


def _build_case_input(
    service: str,
    case: OperatingCase,
    base_fluid_data: dict[str, Any],
    pipe_inlet_mm: float | None,
    pipe_outlet_mm: float | None,
) -> Any:
    props = {**base_fluid_data, **case.extra_props}
    fl = float(props.get("fl", 0.9))
    fd = float(props.get("fd", 1.0))
    xt = float(props.get("xt", 0.7))

    if service == "liquid":
        return LiquidSizingInput(
            flow_m3h=case.flow,
            inlet_pressure_bar_a=case.p1_bar_a,
            outlet_pressure_bar_a=case.p2_bar_a,
            density_kg_m3=float(props.get("density_kg_m3", 998.0)),
            vapor_pressure_bar_a=float(props.get("vapor_pressure_bar_a", 0.023)),
            critical_pressure_bar_a=float(props.get("critical_pressure_bar_a", 220.64)),
            viscosity_pa_s=float(props.get("viscosity_pa_s", 0.001)),
            fl=fl,
            fd=fd,
            pipe_inlet_diameter_mm=pipe_inlet_mm,
            pipe_outlet_diameter_mm=pipe_outlet_mm,
            temperature_c=case.temperature_c,
            specific_heat_j_kgk=float(props.get("specific_heat_j_kgk", 4186.0)),
            latent_heat_j_kg=float(props.get("latent_heat_j_kg", 2257000.0)),
            molecular_weight=float(props.get("molecular_weight", 18.015)),
        )

    if service == "gas":
        return GasSizingInput(
            flow_nm3h=case.flow,
            inlet_pressure_bar_a=case.p1_bar_a,
            outlet_pressure_bar_a=case.p2_bar_a,
            temperature_c=case.temperature_c,
            molecular_weight=float(props.get("molecular_weight", 28.96)),
            specific_heat_ratio=float(props.get("specific_heat_ratio", 1.40)),
            viscosity_pa_s=float(props.get("viscosity_pa_s", 1.8e-5)),
            z=float(props.get("z", 1.0)),
            fl=fl,
            fd=fd,
            xt=xt,
            pipe_inlet_diameter_mm=pipe_inlet_mm,
            pipe_outlet_diameter_mm=pipe_outlet_mm,
        )

    if service == "steam":
        return SteamSizingInput(
            flow_kg_h=case.flow,
            inlet_pressure_bar_a=case.p1_bar_a,
            outlet_pressure_bar_a=case.p2_bar_a,
            temperature_c=case.temperature_c,
            specific_heat_ratio=float(props.get("specific_heat_ratio", 1.30)),
            z=float(props.get("z", 1.0)),
            xt=xt,
            fp=float(props.get("fp", 1.0)),
            fl=fl,
            fd=fd,
            pipe_inlet_diameter_mm=pipe_inlet_mm,
            pipe_outlet_diameter_mm=pipe_outlet_mm,
        )

    raise ValueError(f"Desteklenmeyen servis tipi: {service}")


def _evaluate_single_case(
    service: str,
    case_input: Any,
    valve: ValveSize,
    flow_characteristic: str,
    rangeability: float,
) -> Any:
    if service == "liquid":
        return size_liquid_valve(
            case_input,
            valve_series=[valve],
            flow_characteristic=flow_characteristic,
            rangeability=rangeability,
        )
    if service == "gas":
        return size_gas_valve(
            case_input,
            valve_series=[valve],
            flow_characteristic=flow_characteristic,
            rangeability=rangeability,
        )
    return size_steam_valve(
        case_input,
        valve_series=[valve],
        flow_characteristic=flow_characteristic,
        rangeability=rangeability,
    )


def design_split_range_valves(
    service: str,
    cases: list[OperatingCase],
    base_fluid_data: dict[str, Any],
    valve_series: list[ValveSize] | None = None,
    flow_characteristic: str = "equal_percentage",
    rangeability: float = DEFAULT_RANGEABILITY,
    pipe_inlet_mm: float | None = None,
    pipe_outlet_mm: float | None = None,
) -> SplitRangeSolution | None:
    """Design a parallel dual-valve split-range system for wide turndown regimes."""
    if not cases:
        return None
    series = valve_series if valve_series is not None else DEFAULT_VALVE_SERIES
    if len(series) < 2:
        return None

    min_case = min(cases, key=lambda c: c.flow)
    max_case = max(cases, key=lambda c: c.flow)
    ref_valve = min(series, key=lambda v: abs(v.dn_mm - (pipe_inlet_mm or series[0].dn_mm)))

    inp_min = _build_case_input(service, min_case, base_fluid_data, pipe_inlet_mm, pipe_outlet_mm)
    res_min = _evaluate_single_case(service, inp_min, ref_valve, flow_characteristic, rangeability)
    cv_min_req = float(res_min.required_cv)

    inp_max = _build_case_input(service, max_case, base_fluid_data, pipe_inlet_mm, pipe_outlet_mm)
    res_max = _evaluate_single_case(service, inp_max, ref_valve, flow_characteristic, rangeability)
    cv_max_req = float(res_max.required_cv)

    if cv_min_req <= 0 or cv_max_req <= 0:
        return None

    def _calc_open_pct(cv_req: float, cv_rated: float) -> float:
        if cv_req <= 0.0:
            return 0.0
        ratio = min(max(cv_req / max(cv_rated, 1e-9), 1e-4), 1.0)
        if flow_characteristic == "linear":
            val = ratio * 100.0
        elif flow_characteristic == "quick_opening":
            val = (ratio ** 2) * 100.0
        else:
            val = (1.0 + math.log(ratio) / math.log(max(rangeability, 10.0))) * 100.0
        return max(0.0, min(100.0, val))

    small_valves = [v for v in series if v.cv_rated >= cv_min_req * 1.3]
    small_valve = small_valves[0] if small_valves else series[0]

    open_min = _calc_open_pct(cv_min_req, small_valve.cv_rated)

    large_needed = max(cv_max_req - small_valve.cv_rated, cv_max_req * 0.70)
    large_valves = [v for v in series if v.cv_rated >= large_needed * 1.15 and v.dn_mm >= small_valve.dn_mm]
    large_valve = large_valves[0] if large_valves else series[-1]

    total_cv = small_valve.cv_rated + large_valve.cv_rated
    open_max = _calc_open_pct(max(cv_max_req - small_valve.cv_rated, 0.0), large_valve.cv_rated)

    r_combined = rangeability * (1.0 + large_valve.cv_rated / max(small_valve.cv_rated, 0.01))

    recs = [
        f"Vana A (Küçük Debi): DN{small_valve.dn_mm} ({small_valve.inch}), Rated Cv: {small_valve.cv_rated:.1f}. "
        f"DCS Sinyali: %0 - %50 (4 - 12 mA). Minimum debide tahmini açıklık: %{open_min:.1f}.",
        f"Vana B (Büyük Debi): DN{large_valve.dn_mm} ({large_valve.inch}), Rated Cv: {large_valve.cv_rated:.1f}. "
        f"DCS Sinyali: %50 - %100 (12 - 20 mA). Maksimum tepe debide tahmini açıklık: %{open_max:.1f}.",
        "DCS Geçiş Örtüşmesi (Overlap): %48 - %52 aralığında yumuşak geçiş tanımlanarak hat basınç dalgalanması önlenmelidir.",
        f"Kombine Efektif Rangeability: ~{r_combined:.0f}:1 (Tek vananın {rangeability:.0f}:1 sınırına göre çok daha geniş kontrol aralığı).",
    ]

    return SplitRangeSolution(
        small_valve=small_valve,
        large_valve=large_valve,
        small_valve_cv_rated=small_valve.cv_rated,
        large_valve_cv_rated=large_valve.cv_rated,
        total_cv_rated=total_cv,
        small_valve_opening_at_min_pct=open_min,
        large_valve_opening_at_max_pct=open_max,
        signal_range_small="4 - 12 mA (%0 - %50 DCS)",
        signal_range_large="12 - 20 mA (%50 - %100 DCS)",
        overlap_range="%48 - %52 DCS (11.7 - 12.3 mA)",
        combined_rangeability=r_combined,
        recommendations=recs,
    )


def size_multicase(
    service: str,
    cases: list[OperatingCase],
    base_fluid_data: dict[str, Any],
    valve_series: list[ValveSize] | None = None,
    flow_characteristic: str = "equal_percentage",
    rangeability: float = DEFAULT_RANGEABILITY,
    pipe_inlet_mm: float | None = None,
    pipe_outlet_mm: float | None = None,
) -> MultiCaseAnalysis:
    """Size and evaluate control valve candidates across multi-case operating conditions."""
    if not cases:
        raise ValueError("En az bir calisma durumu (case) tanimlanmalidir.")

    flows = [c.flow for c in cases if c.flow > 0]
    if not flows:
        raise ValueError("Calisma durumlari icin gecerli pozitif debi bulunamadi.")

    q_min = min(flows)
    q_max = max(flows)
    turndown = q_max / q_min if q_min > 0 else 1.0

    global_warnings: list[str] = []
    if turndown > rangeability:
        global_warnings.append(
            f"Turndown orani ({turndown:.1f}:1) vana dinamik kontrol araligini ({rangeability:.0f}:1) asiyor!"
        )

    series = valve_series if valve_series is not None else DEFAULT_VALVE_SERIES
    candidates: list[MultiCaseCandidate] = []

    for valve in series:
        case_details: dict[str, CaseSizingDetail] = {}
        candidate_notes: list[str] = []

        for case in cases:
            case_inp = _build_case_input(service, case, base_fluid_data, pipe_inlet_mm, pipe_outlet_mm)
            res = _evaluate_single_case(service, case_inp, valve, flow_characteristic, rangeability)

            c_warnings: list[str] = []
            if res.warning:
                c_warnings.append(res.warning)

            status = "Normal"
            if res.opening_percent < 10.0:
                status = "Kritik Dusuk Aciklik"
                c_warnings.append(f"%{res.opening_percent:.1f} < %10 aciklik: Sit asinmasi ve titresim riski.")
            elif res.opening_percent > 85.0:
                status = "Kritik Yuksek Aciklik"
                c_warnings.append(f"%{res.opening_percent:.1f} > %85 aciklik: Tepe marji yetersiz.")

            case_details[case.name] = CaseSizingDetail(
                name=case.name,
                flow=case.flow,
                p1_bar_a=case.p1_bar_a,
                p2_bar_a=case.p2_bar_a,
                temperature_c=case.temperature_c,
                required_cv=res.required_cv,
                opening_pct=res.opening_percent,
                is_choked=res.is_choked,
                status=status,
                warnings=c_warnings,
            )

        all_details = list(case_details.values())
        norm_case = case_details.get("Normal") or sorted(all_details, key=lambda d: d.flow)[len(all_details) // 2]

        h_min = min(d.opening_pct for d in all_details)
        h_norm = norm_case.opening_pct
        h_max = max(d.opening_pct for d in all_details)
        no_overflow = all(d.required_cv <= valve.cv_rated for d in all_details)

        is_perfect = (h_min >= 10.0) and (40.0 <= h_norm <= 78.0) and (h_max <= 85.0) and no_overflow
        is_acceptable = (h_min >= 5.0) and (h_max <= 92.0) and no_overflow

        if is_perfect:
            status_label = "Mukemmel"
            candidate_notes.append("Tum calisma durumlarinda ideal kontrol araliginda.")
        elif is_acceptable:
            status_label = "Kabul Edilebilir"
            if h_min < 10.0:
                candidate_notes.append(f"Min akis acikligi %{h_min:.1f} dusuk marjda.")
            if h_max > 85.0:
                candidate_notes.append(f"Max akis acikligi %{h_max:.1f} yuksek marjda.")
        else:
            status_label = "Uygun Degil"
            if h_min < 5.0:
                candidate_notes.append(f"Min akista vana cok buyuk (%{h_min:.1f} < %5).")
            if h_max > 92.0:
                candidate_notes.append(f"Max akista vana yetersiz (%{h_max:.1f} > %92).")

        candidates.append(
            MultiCaseCandidate(
                valve=valve,
                case_details=case_details,
                opening_min_pct=h_min,
                opening_norm_pct=h_norm,
                opening_max_pct=h_max,
                is_acceptable=is_acceptable,
                is_recommended=False,
                status_label=status_label,
                evaluation_notes=candidate_notes,
            )
        )

    recommended_candidate: MultiCaseCandidate | None = None
    acceptable_candidates = [c for c in candidates if c.is_acceptable]

    if acceptable_candidates:
        perfect_candidates = [c for c in acceptable_candidates if c.status_label == "Mukemmel"]
        if perfect_candidates:
            recommended_candidate = min(perfect_candidates, key=lambda c: abs(c.opening_norm_pct - 60.0))
        else:
            recommended_candidate = min(acceptable_candidates, key=lambda c: abs(c.opening_norm_pct - 60.0))

    final_candidates: list[MultiCaseCandidate] = []
    for c in candidates:
        is_rec = recommended_candidate is not None and c is recommended_candidate
        final_candidates.append(
            MultiCaseCandidate(
                valve=c.valve,
                case_details=c.case_details,
                opening_min_pct=c.opening_min_pct,
                opening_norm_pct=c.opening_norm_pct,
                opening_max_pct=c.opening_max_pct,
                is_acceptable=c.is_acceptable,
                is_recommended=is_rec,
                status_label=c.status_label,
                evaluation_notes=c.evaluation_notes,
            )
        )

    rec_final = next((c for c in final_candidates if c.is_recommended), None)

    target_cand = rec_final or (final_candidates[0] if final_candidates else None)
    req_cvs = [d.required_cv for d in target_cand.case_details.values() if d.required_cv > 0] if target_cand else []
    cv_turndown = (max(req_cvs) / min(req_cvs)) if (req_cvs and min(req_cvs) > 0) else turndown

    if cv_turndown > rangeability and cv_turndown > turndown:
        global_warnings.append(
            f"Gereken Cv turndown orani ({cv_turndown:.1f}:1) vana kontrol araligini ({rangeability:.0f}:1) asiyor!"
        )

    split_sol: SplitRangeSolution | None = None
    if cv_turndown > 35.0 or turndown > 35.0 or not rec_final:
        split_sol = design_split_range_valves(
            service, cases, base_fluid_data, series, flow_characteristic, rangeability, pipe_inlet_mm, pipe_outlet_mm
        )
        if split_sol:
            global_warnings.append(
                f"Genis turndown ({cv_turndown:.1f}:1): Paralel split-range Vana A (DN{split_sol.small_valve.dn_mm}) "
                f"ve Vana B (DN{split_sol.large_valve.dn_mm}) konfigurasyonu onerildi."
            )

    if rec_final:
        summary = (
            f"Onerilen Vana: DN{rec_final.valve.dn_mm} ({rec_final.valve.inch}), Rated Cv: {rec_final.valve.cv_rated}. "
            f"Acikliklar: Min %{rec_final.opening_min_pct:.1f}, "
            f"Normal %{rec_final.opening_norm_pct:.1f}, "
            f"Max %{rec_final.opening_max_pct:.1f}. "
            f"Cv Turndown: {cv_turndown:.1f}:1."
        )
    else:
        summary = "Mevcut vana serisinde tum calisma durumlarini ayni anda karsilayan uygun bir vana bulunamadi."

    return MultiCaseAnalysis(
        service=service,
        cases=cases,
        turndown_ratio=turndown,
        recommended=rec_final,
        candidates=final_candidates,
        overall_summary=summary,
        warnings=global_warnings,
        cv_turndown_ratio=cv_turndown,
        split_range=split_sol,
    )

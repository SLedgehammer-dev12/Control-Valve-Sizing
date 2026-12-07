"""Two-phase flow estimation for control valve flashing / cavitation analysis.

Provides simplified homogeneous equilibrium model (HEM) for two-phase
density estimation, flashing detection, and cavitation index calculation.
"""

from __future__ import annotations

import math


def flashing_check(
    _inlet_pressure_bar: float,
    outlet_pressure_bar: float,
    vapor_pressure_bar: float,
) -> bool:
    """Check if flashing is expected based on outlet vs vapor pressure.

    Flashing occurs when P2 < Psat.

    Parameters
    ----------
    inlet_pressure_bar : Inlet pressure [bar(a)]
    outlet_pressure_bar : Outlet pressure [bar(a)]
    vapor_pressure_bar : Fluid vapor pressure at inlet temperature [bar(a)]

    Returns
    -------
    True if outlet pressure is below vapor pressure (flashing expected).
    """
    return outlet_pressure_bar < vapor_pressure_bar


def cavitation_index(
    inlet_pressure_bar: float,
    outlet_pressure_bar: float,
    vapor_pressure_bar: float,
) -> float:
    """Classic incipient cavitation index (sigma).

    sigma = (P1 - Pv) / (P1 - P2)

    ISA-RP75.23 thresholds (at FL=0.90):
    sigma > 2.0 : no cavitation
    1.5 < sigma <= 2.0 : incipient cavitation
    1.1 < sigma <= 1.5 : moderate / constant cavitation
    1.0 < sigma <= 1.1 : severe / choked cavitation
    sigma <= 1.0 : flashing / full cavitation (P2 <= Pv)

    Note: IEC 60534-8-4 expresses the same quantity as xFz = 1/sigma;
    use `xfz_cavitation_factor` for the IEC notation.

    Parameters
    ----------
    inlet_pressure_bar : Inlet pressure [bar(a)]
    outlet_pressure_bar : Outlet pressure [bar(a)]
    vapor_pressure_bar : Fluid vapor pressure at inlet temperature [bar(a)]

    Returns
    -------
    Cavitation index [-]. Returns inf if DeltaP = 0.
    """
    delta_p = inlet_pressure_bar - outlet_pressure_bar
    if delta_p <= 0:
        return float("inf")
    return (inlet_pressure_bar - vapor_pressure_bar) / delta_p


def xfz_cavitation_factor(
    inlet_pressure_bar: float,
    outlet_pressure_bar: float,
    vapor_pressure_bar: float,
) -> float:
    """Cavitation factor xFz per IEC 60534-8-4.

    xFz = (P1 - P2) / (P1 - Pv) = 1 / sigma

    xFz < 1.0 indicates potential cavitation (values approaching 1.0 from
    below imply severe/choked cavitation; small xFz implies low cavitation risk).

    Parameters
    ----------
    inlet_pressure_bar : Inlet pressure [bar(a)]
    outlet_pressure_bar : Outlet pressure [bar(a)]
    vapor_pressure_bar : Fluid vapor pressure at inlet temperature [bar(a)]

    Returns
    -------
    IEC cavitation factor [-]. Returns 0.0 if no pressure drop or at vapor
    pressure equilibrium.
    """
    numerator = inlet_pressure_bar - outlet_pressure_bar
    denominator = inlet_pressure_bar - vapor_pressure_bar
    if denominator <= 0 or numerator <= 0:
        return 0.0
    return numerator / denominator


def cavitation_severity(sigma: float, fl: float = 0.90) -> str:
    """Classify cavitation severity from cavitation index and recovery factor FL.

    Parameters
    ----------
    sigma : Cavitation index [-]
    fl : Liquid pressure recovery factor [-] (default 0.90 for standard globe)

    Returns
    -------
    Severity label string (Turkish).
    """
    scale = (fl / 0.90) ** 2 if fl > 0 else 1.0
    sigma_eff = sigma * scale
    if sigma_eff > 2.0:
        return "Kavitasyon yok"
    if sigma_eff > 1.5:
        return "Hafif kavitasyon"
    if sigma_eff > 1.1:
        return "Orta kavitasyon"
    if sigma_eff > 1.0:
        return "Siddetli kavitasyon"
    return "Flashing / tam kavitasyon"


def two_phase_density_homogeneous(
    quality_x: float,
    rho_liquid_kg_m3: float,
    rho_gas_kg_m3: float,
) -> float:
    """Homogeneous equilibrium model (HEM) two-phase density.

    1/rho_tp = x/rho_g + (1-x)/rho_l

    Parameters
    ----------
    quality_x : Mass fraction of gas (vapor quality) [0-1]
    rho_liquid_kg_m3 : Liquid phase density [kg/m3]
    rho_gas_kg_m3 : Gas/vapor phase density [kg/m3]

    Returns
    -------
    Homogeneous two-phase density [kg/m3].
    """
    if quality_x <= 0.0:
        return rho_liquid_kg_m3
    if quality_x >= 1.0:
        return rho_gas_kg_m3
    if rho_gas_kg_m3 <= 0.0:
        return rho_liquid_kg_m3
    if rho_liquid_kg_m3 <= 0.0:
        return rho_gas_kg_m3
    return 1.0 / (quality_x / rho_gas_kg_m3 + (1.0 - quality_x) / rho_liquid_kg_m3)


def two_phase_viscosity_homogeneous(
    quality_x: float,
    mu_liquid_pa_s: float,
    mu_gas_pa_s: float,
) -> float:
    """Homogeneous two-phase viscosity (mass-weighted average).

    Parameters
    ----------
    quality_x : Mass fraction of gas (vapor quality) [0-1]
    mu_liquid_pa_s : Liquid dynamic viscosity [Pa*s]
    mu_gas_pa_s : Gas dynamic viscosity [Pa*s]

    Returns
    -------
    Homogeneous two-phase viscosity [Pa*s].
    """
    return quality_x * mu_gas_pa_s + (1.0 - quality_x) * mu_liquid_pa_s


def flash_outlet_temperature_c(
    inlet_pressure_bar: float,
    outlet_pressure_bar: float,
    inlet_temperature_c: float,
    h_vap_j_kg: float,
    gas_constant_kj_kgk: float = 0.4615,
    vapor_pressure_bar: float | None = None,
) -> float:
    """Estimate outlet saturation temperature [C] after adiabatic flashing via integrated Clausius-Clapeyron."""
    p_start = min(inlet_pressure_bar, vapor_pressure_bar) if (vapor_pressure_bar is not None and vapor_pressure_bar > 0) else inlet_pressure_bar
    if outlet_pressure_bar >= p_start or h_vap_j_kg <= 0:
        return float(inlet_temperature_c)
    t_k = max(inlet_temperature_c + 273.15, 1.0)
    r_kj_kgk = max(gas_constant_kj_kgk, 0.01)
    h_vap_kj_kg = h_vap_j_kg * 1e-3
    p_out = max(outlet_pressure_bar, 1e-6)
    inv_t2 = (1.0 / t_k) - (r_kj_kgk / h_vap_kj_kg) * math.log(p_out / p_start)
    t2_k = (1.0 / inv_t2) if inv_t2 > 0.0 else t_k
    return max(t2_k - 273.15, -272.15)


def flash_fraction(
    inlet_pressure_bar: float,
    outlet_pressure_bar: float,
    inlet_temperature_c: float,
    liquid_cp_j_kgk: float,
    h_vap_j_kg: float,
    gas_constant_kj_kgk: float = 0.4615,
    vapor_pressure_bar: float | None = None,
) -> float:
    """Estimate flashed vapor fraction for adiabatic flashing across a valve.

    Uses integrated Clausius-Clapeyron to estimate saturation temperature drop,
    then energy balance: x = Cp_l * DeltaT_sat / h_fg.
    For subcooled liquid (P1 > Pv), flashing initiates at Pv.

    Parameters
    ----------
    inlet_pressure_bar : Inlet pressure [bar(a)]
    outlet_pressure_bar : Outlet pressure [bar(a)]
    inlet_temperature_c : Inlet liquid temperature [C]
    liquid_cp_j_kgk : Liquid specific heat [J/kgK]
    h_vap_j_kg : Latent heat of vaporization [J/kg]
    gas_constant_kj_kgk : Fluid-specific gas constant [kJ/(kg*K)].
        Default 0.4615 = water (R/M = 8.314/18.015).
        For hydrocarbons: ~0.143 kJ/(kg·K) (R/M = 8.314/58).
    vapor_pressure_bar : Vapor pressure [bar(a)] at inlet temperature.

    Returns
    -------
    Flashed vapor fraction [0-1]. Returns 0.0 if no flashing expected.
    """
    p_start = min(inlet_pressure_bar, vapor_pressure_bar) if (vapor_pressure_bar is not None and vapor_pressure_bar > 0) else inlet_pressure_bar
    if outlet_pressure_bar >= p_start:
        return 0.0
    if h_vap_j_kg <= 0:
        return 0.0
    t2_c = flash_outlet_temperature_c(
        inlet_pressure_bar,
        outlet_pressure_bar,
        inlet_temperature_c,
        h_vap_j_kg,
        gas_constant_kj_kgk=gas_constant_kj_kgk,
        vapor_pressure_bar=vapor_pressure_bar,
    )
    delta_t_sat = max(0.0, inlet_temperature_c - t2_c)
    x = liquid_cp_j_kgk * delta_t_sat / h_vap_j_kg
    return max(0.0, min(x, 1.0))


def vapor_density_ideal_gas(
    pressure_bar: float,
    temperature_c: float,
    molecular_weight: float,
) -> float:
    """Ideal-gas vapor density [kg/m3] at the given state."""
    t_k = temperature_c + 273.15
    if t_k <= 0:
        return 0.0
    return (pressure_bar * 1e5 * molecular_weight * 0.001) / (8.314 * t_k)


def flashing_cv_estimate(
    liquid_cv: float,
    quality_x: float,
    rho_liquid_kg_m3: float,
    rho_gas_kg_m3: float,
) -> float:
    """Two-phase Cv estimate for flashing service.

    Mass flow is conserved; after flashing the volumetric flow grows by
    rho_l/rho_tp while the effective SG drops to rho_tp/rho_water, so the
    required Cv scales as sqrt(rho_l/rho_tp) relative to the single-phase
    liquid Cv (homogeneous equilibrium model).

    Parameters
    ----------
    liquid_cv : Single-phase liquid Cv for the same mass flow [-]
    quality_x : Flashed vapor fraction [0-1]
    rho_liquid_kg_m3 : Liquid density [kg/m3]
    rho_gas_kg_m3 : Vapor density at outlet conditions [kg/m3]

    Returns
    -------
    Estimated two-phase Cv (>= liquid Cv). Returns liquid_cv unchanged when
    the inputs are degenerate.
    """
    if liquid_cv <= 0:
        return 0.0
    rho_tp = two_phase_density_homogeneous(quality_x, rho_liquid_kg_m3, rho_gas_kg_m3)
    if rho_tp <= 0:
        return liquid_cv
    return liquid_cv * math.sqrt(rho_liquid_kg_m3 / rho_tp)

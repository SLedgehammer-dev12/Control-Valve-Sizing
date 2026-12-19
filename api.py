"""FastAPI backend for the browser control-valve sizing application."""

from __future__ import annotations

import contextlib
import logging
import math
import numbers
import os
import sys
from dataclasses import asdict, is_dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, NoReturn

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from config import GAS_PRESETS
from datasheet_isa20 import build_isa20_datasheet, generate_isa20_html, generate_isa20_markdown
from flow_2d_model import simulate_flow_2d
from fluid_properties import (
    GAS_COMPONENT_ALIASES,
    HYDROCARBON_CRITICAL_CONSTANTS,
    LIQUID_PRESET_FLUIDS,
    LIQUID_PRESETS,
    evaluate_gas_mixture,
    evaluate_gas_phase_state,
    evaluate_liquid_preset,
    evaluate_steam_state,
    flash_multicomponent_mixture,
    gas_component_options,
    get_gas_saturation_info,
    get_pure_fluid_state,
    get_steam_properties_iapws,
    prepare_composition_rows,
)
from joule_thomson import calc_joule_thomson_drop
from multi_case import OperatingCase, size_multicase
from project_io import MAX_PROJECT_JSON_BYTES, build_project_payload, load_project_json, validate_project_payload
from reporting import build_report
from two_phase import (
    cavitation_index,
    cavitation_severity,
    flash_fraction,
    flash_outlet_temperature_c,
    flashing_check,
    flashing_cv_estimate,
    two_phase_density_homogeneous,
    vapor_density_ideal_gas,
)
from units import (
    DEFAULT_UNITS,
    GAS_FLOW_UNITS,
    LIQUID_FLOW_UNITS,
    PRESSURE_UNITS,
    STEAM_FLOW_UNITS,
    TEMPERATURE_UNITS,
    convert_unit,
    gas_flow_to_nm3h,
    liquid_flow_to_m3h,
    pressure_to_bar_a,
    steam_flow_to_kgh,
    temperature_to_c,
    validate_unit_key,
)
from valve_3d import build_valve_parts
from valve_curve import (
    calc_installed_flow_ratio,
    cv_at_opening,
    generate_characteristic_curve,
    generate_installed_characteristic,
)
from valve_sizing import (
    GasSizingInput,
    LiquidSizingInput,
    SizingResult,
    SteamSizingInput,
    __version__,
    _pack_result,
    size_gas_valve,
    size_liquid_valve,
    size_steam_valve,
)
from vendor_catalog import find_catalog_matches, get_vendor_definition, get_vendor_options

logger = logging.getLogger(__name__)

_CSP_IMPORTMAP_HASH = "sha256-xf3sU1w0Wr567uJ/u9YBdQqa41lxIgMCRWfThIuPGZw="

def _resolve_web_dir() -> Path:
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(Path(meipass) / "webapp")
        exe_dir = Path(sys.executable).parent
        candidates.append(exe_dir / "webapp")
        candidates.append(exe_dir / "_internal" / "webapp")
    candidates.append(Path(__file__).resolve().parent / "webapp")
    for cand in candidates:
        if cand.is_dir():
            return cand
    return candidates[0]


WEB_DIR = _resolve_web_dir()
CHARACTERISTICS = [
    {"key": "equal_percentage", "label": "Eşit Yüzde"},
    {"key": "linear", "label": "Doğrusal"},
    {"key": "quick_opening", "label": "Hızlı Açma"},
]
PART_COLORS = {
    "Gövde": "#94a3b8",
    "Giriş": "#94a3b8",
    "Çıkış": "#94a3b8",
    "Giriş flanşı": "#2563eb",
    "Çıkış flanşı": "#2563eb",
    "Bonnet": "#64748b",
    "Mil": "#475569",
    "El çarkı": "#ef4444",
}

_docs_enabled = os.getenv("CVS_ENABLE_DOCS") == "1"
app = FastAPI(
    title="Control Valve Sizing API",
    version=__version__,
    docs_url="/docs" if _docs_enabled else None,
    redoc_url="/redoc" if _docs_enabled else None,
    openapi_url="/openapi.json" if _docs_enabled else None,
)
class _BodyTooLargeError(Exception):
    pass


class _SecurityAndSizeMiddleware:
    """Pure ASGI middleware enforcing request body limits and adding security/cache headers."""

    def __init__(self, app_asgi: Any, max_bytes: int = 1_000_000) -> None:
        self.app = app_asgi
        self.max_bytes = max_bytes

    def _apply_headers(self, raw_headers: list[tuple[bytes, bytes]], path: str) -> list[tuple[bytes, bytes]]:
        existing = {k.lower() for k, _ in raw_headers}
        defaults: list[tuple[bytes, bytes]] = [
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", b"DENY"),
            (b"referrer-policy", b"no-referrer"),
            (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
            (b"cross-origin-opener-policy", b"same-origin"),
            (b"cross-origin-resource-policy", b"same-origin"),
            (b"x-permitted-cross-domain-policies", b"none"),
            (
                b"content-security-policy",
                (
                    f"default-src 'self'; script-src 'self' '{_CSP_IMPORTMAP_HASH}'; "
                    "style-src 'self'; img-src 'self' data:; connect-src 'self'; "
                    "object-src 'none'; base-uri 'self'; form-action 'self'; "
                    "frame-ancestors 'none'; frame-src 'none'"
                ).encode("latin-1"),
            ),
        ]
        if path.startswith("/vendor/"):
            defaults.append((b"cache-control", b"public, max-age=31536000, immutable"))
        elif path in {"/", "/index.html", "/app.js", "/flow_2d_viewer.js", "/valve_3d_fx.js", "/styles.css", "/sw.js", "/manifest.json"}:
            defaults.append((b"cache-control", b"no-cache"))
        elif path in {"/api/meta", "/api/valve-mesh"}:
            defaults.append((b"cache-control", b"public, max-age=3600"))
        headers = list(raw_headers)
        for name, val in defaults:
            if name not in existing:
                headers.append((name, val))
        return headers

    async def _send_413(self, send: Any, path: str) -> None:
        resp = JSONResponse(status_code=413, content={"detail": "İstek gövdesi çok büyük."})
        raw_headers = self._apply_headers(resp.raw_headers, path)
        await send({"type": "http.response.start", "status": 413, "headers": raw_headers})
        await send({"type": "http.response.body", "body": resp.body})

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        method = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", ""))
        if method in {"POST", "PUT", "PATCH"}:
            for k, v in scope.get("headers", ()):
                if k.lower() == b"content-length":
                    val_str = v.decode("latin-1", errors="ignore").strip()
                    if val_str.isdigit() and int(val_str) > self.max_bytes:
                        await self._send_413(send, path)
                        return
                    break

        total_bytes = 0
        response_started = False

        async def limited_receive() -> dict[str, Any]:
            nonlocal total_bytes
            message = await receive()
            if method in {"POST", "PUT", "PATCH"} and message.get("type") == "http.request":
                total_bytes += len(message.get("body", b""))
                if total_bytes > self.max_bytes:
                    raise _BodyTooLargeError()
            return message

        async def send_wrapper(message: dict[str, Any]) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
                message = {**message, "headers": self._apply_headers(message.get("headers", []), path)}
            await send(message)

        try:
            await self.app(scope, limited_receive, send_wrapper)
        except _BodyTooLargeError:
            if not response_started:
                await self._send_413(send, path)


app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(_SecurityAndSizeMiddleware, max_bytes=1_000_000)


@app.exception_handler(RequestValidationError)
async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [{"loc": error.get("loc"), "msg": error.get("msg"), "type": error.get("type")} for error in exc.errors()]
    return JSONResponse(status_code=400, content={"detail": details})


class LiquidRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    flow_value: float
    flow_unit: str = "m3h"
    pressure_unit: str = "bar_a"
    p1_value: float
    p2_value: float
    temperature_value: float = 25.0
    temperature_unit: str = "C"
    density_kg_m3: float
    vapor_pressure_value: float
    vapor_pressure_unit: str = "bar_a"
    critical_pressure_value: float
    critical_pressure_unit: str = "bar_a"
    viscosity_pa_s: float
    vendor: str = "fisher_globe_eqpct"
    design_margin_pct: float = 0.0
    flow_characteristic: str = "equal_percentage"
    pipe_inlet_diameter_mm: float | None = None
    pipe_outlet_diameter_mm: float | None = None
    authority_pr: float = 0.5
    target_dn_mm: float | None = None
    advanced_two_phase: bool = False
    inlet_vapor_quality_x: float = Field(default=0.0, ge=0.0, le=1.0)
    fluid_name: str | None = Field(default=None, max_length=128)


class GasComponent(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")

    component: str = Field(..., min_length=1, max_length=64)
    fraction_pct: float = Field(..., ge=0, le=100)


class GasRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    flow_value: float
    flow_unit: str = "nm3h"
    pressure_unit: str = "bar_a"
    p1_value: float
    p2_value: float
    temperature_value: float = 20.0
    temperature_unit: str = "C"
    gas_preset: str = "Doğal Gaz"
    composition: list[GasComponent] | None = Field(default=None, max_length=20)
    composition_basis: str = "molar"
    gas_model: str = "auto"
    molecular_weight: float | None = None
    specific_heat_ratio: float | None = None
    z: float | None = None
    viscosity_pa_s: float | None = None
    vendor: str = "fisher_globe_eqpct"
    design_margin_pct: float = 0.0
    flow_characteristic: str = "equal_percentage"
    pipe_inlet_diameter_mm: float | None = None
    pipe_outlet_diameter_mm: float | None = None
    authority_pr: float = 0.5
    target_dn_mm: float | None = None
    advanced_two_phase: bool = False
    inlet_vapor_quality_x: float = Field(default=0.0, ge=0.0, le=1.0)
    fluid_name: str | None = Field(default=None, max_length=128)


class SteamRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    flow_value: float
    flow_unit: str = "kgh"
    pressure_unit: str = "bar_a"
    p1_value: float
    p2_value: float
    temperature_value: float = 220.0
    temperature_unit: str = "C"
    vendor: str = "fisher_globe_eqpct"
    design_margin_pct: float = 0.0
    flow_characteristic: str = "equal_percentage"
    pipe_inlet_diameter_mm: float | None = None
    pipe_outlet_diameter_mm: float | None = None
    authority_pr: float = 0.5
    target_dn_mm: float | None = None
    advanced_two_phase: bool = False
    inlet_vapor_quality_x: float = Field(default=0.0, ge=0.0, le=1.0)
    fluid_name: str | None = Field(default=None, max_length=128)


class GasPropertiesRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    gas_preset: str = "Doğal Gaz"
    composition: list[GasComponent] | None = Field(default=None, max_length=20)
    composition_basis: str = "molar"
    gas_model: str = "auto"
    pressure_value: float
    pressure_unit: str = "bar_a"
    temperature_value: float = 20.0
    temperature_unit: str = "C"


class LiquidPropertiesRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    preset: str
    pressure_value: float
    pressure_unit: str = "bar_a"
    temperature_value: float
    temperature_unit: str = "C"


class ConvertRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    kind: str
    values: list[float] = Field(..., max_length=1000)
    from_unit: str
    to_unit: str
    pressure_bar_a: float | None = None
    temperature_c: float | None = None
    z: float | None = None
    density_kg_m3: float | None = None
    gas_preset: str | None = None
    composition: list[GasComponent] | None = Field(default=None, max_length=20)
    composition_basis: str = "molar"
    gas_model: str = "auto"
    molecular_weight: float | None = None
    specific_heat_ratio: float | None = None
    viscosity_pa_s: float | None = None


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        number = float(value)
        return number if math.isfinite(number) else None
    if is_dataclass(value) and not isinstance(value, type):
        return _json_safe(asdict(value))
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    return str(value)


def _unit_or_400(kind: str, unit: str) -> str:
    try:
        return validate_unit_key(kind, unit)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _number_or_400(value: float, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"{name} sayısal olmalıdır.") from exc
    if not math.isfinite(number):
        raise HTTPException(status_code=400, detail=f"{name} sonlu bir sayı olmalıdır.")
    return number


def _finite_positive(value: Any, default: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return num if math.isfinite(num) and num > 0 else default


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _require_positive(value: float, name: str) -> float:
    number = _number_or_400(value, name)
    if number <= 0:
        raise HTTPException(status_code=400, detail=f"{name} pozitif olmalıdır.")
    return number


def _absolute_pressure_or_400(value: float, unit: str, name: str) -> float:
    pressure = pressure_to_bar_a(_number_or_400(value, name), unit)
    if pressure <= 0:
        raise HTTPException(status_code=400, detail=f"{name} (mutlak) pozitif olmalıdır.")
    return pressure


def _temperature_or_400(value: float, unit: str) -> float:
    temperature = temperature_to_c(_number_or_400(value, "Sıcaklık"), unit)
    if temperature <= -273.15:
        raise HTTPException(status_code=400, detail="Sıcaklık mutlak sıfırın üzerinde olmalıdır.")
    return temperature


def _validate_gas_process(p1_bar: float, temperature_c: float) -> None:
    if not math.isfinite(p1_bar) or p1_bar <= 0:
        raise HTTPException(status_code=400, detail="Giriş basıncı (mutlak) pozitif olmalıdır.")
    if not math.isfinite(temperature_c) or temperature_c <= -273.15:
        raise HTTPException(status_code=400, detail="Sıcaklık mutlak sıfırın üzerinde olmalıdır.")


def _vendor(vendor_key: str):
    try:
        definition = get_vendor_definition(vendor_key)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return definition, definition.to_meta()


def _characteristic_or_400(value: str) -> str:
    allowed = {item["key"] for item in CHARACTERISTICS}
    if value not in allowed:
        raise HTTPException(status_code=400, detail=f"Geçersiz akış karakteristiği: {value}")
    return value


def _validate_pipes(pipe_in: float | None, pipe_out: float | None) -> None:
    for name, value in (("Giriş çapı", pipe_in), ("Çıkış çapı", pipe_out)):
        if value is not None and _number_or_400(value, name) <= 0:
            raise HTTPException(status_code=400, detail=f"{name} pozitif olmalıdır.")


def _pack_gas_summary(
    mode: str,
    summary: Any,
    p1_bar: float,
    temperature_c: float,
    gas_model: str,
    *,
    gas_preset: str | None = None,
    composition: list[dict[str, Any]] | None = None,
    composition_basis: str | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "mode": mode,
        "gas_preset": gas_preset,
        "average_molecular_weight": summary.average_molecular_weight,
        "z": summary.z or 1.0,
        "density_kg_m3": summary.density_kg_m3,
        "viscosity_pa_s": summary.viscosity_pa_s or 1e-5,
        "cp_j_kgk": summary.cp_j_kgk,
        "cv_j_kgk": summary.cv_j_kgk,
        "specific_heat_ratio": summary.specific_heat_ratio or 1.30,
        "mixture_string": summary.mixture_string,
        "phase": summary.phase,
        "phase_diagnostic": evaluate_gas_phase_state(
            gas_preset,
            p1_bar,
            temperature_c,
            composition=composition,
            composition_basis=composition_basis or "molar",
            gas_model=gas_model,
        ),
        "fallback_used": summary.fallback_used,
        "model_used": summary.model_used,
        "property_warning": (
            (
                "İdeal gaz modeli (Z=1) seçildi."
                if gas_model.strip().lower() == "ideal"
                else "Gerçek gaz EOS kullanılamadı; bileşime göre ideal gaz modeli kullanıldı."
            )
            if summary.fallback_used
            else None
        ),
    }
    if extra_fields:
        payload.update(extra_fields)
    return payload


def _gas_summary_from_preset(gas_preset: str, p1_bar: float, temperature_c: float, gas_model: str = "auto") -> dict[str, Any]:
    _validate_gas_process(p1_bar, temperature_c)
    preset = GAS_PRESETS.get(gas_preset)
    if preset is None:
        raise HTTPException(status_code=400, detail=f"Bilinmeyen gaz preset'i: {gas_preset}")
    try:
        summary = evaluate_gas_mixture(preset["components"], "molar", p1_bar, temperature_c, gas_model)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Gas properties calculation failed")
        raise HTTPException(status_code=400, detail="Gaz özellikleri hesaplanamadı.") from None
    return _pack_gas_summary("preset", summary, p1_bar, temperature_c, gas_model, gas_preset=gas_preset)


def _gas_manual_or_400(
    molecular_weight: float | None,
    specific_heat_ratio: float | None,
    z: float | None,
    viscosity_pa_s: float | None,
    p1_bar: float,
    temperature_c: float,
) -> dict[str, Any] | None:
    _validate_gas_process(p1_bar, temperature_c)
    values = (molecular_weight, specific_heat_ratio, z, viscosity_pa_s)
    if all(value is None for value in values):
        return None
    if any(value is None for value in values):
        raise HTTPException(
            status_code=400,
            detail="Manuel gaz özellikleri için moleküler ağırlık, k, Z ve viskozite birlikte girilmelidir.",
        )
    assert molecular_weight is not None
    assert specific_heat_ratio is not None
    assert z is not None
    assert viscosity_pa_s is not None
    mw = _number_or_400(molecular_weight, "Moleküler ağırlık")
    k = _number_or_400(specific_heat_ratio, "k")
    z_value = _number_or_400(z, "Z")
    mu = _number_or_400(viscosity_pa_s, "Viskozite")
    if mw <= 0 or k <= 0 or z_value <= 0 or mu <= 0:
        raise HTTPException(status_code=400, detail="Gaz özellikleri pozitif olmalıdır.")
    density = (p1_bar * 1e5 * mw) / (8314.0 * (temperature_c + 273.15) * z_value)
    return {
        "mode": "manual",
        "gas_preset": None,
        "average_molecular_weight": mw,
        "z": z_value,
        "density_kg_m3": density,
        "viscosity_pa_s": mu,
        "cp_j_kgk": None,
        "cv_j_kgk": None,
        "specific_heat_ratio": k,
        "mixture_string": None,
        "phase": None,
        "fallback_used": False,
        "model_used": "manual",
        "property_warning": None,
    }


def _gas_summary(
    gas_preset: str,
    p1_bar: float,
    temperature_c: float,
    molecular_weight: float | None = None,
    specific_heat_ratio: float | None = None,
    z: float | None = None,
    viscosity_pa_s: float | None = None,
    composition: list[dict[str, Any]] | None = None,
    composition_basis: str = "molar",
    gas_model: str = "auto",
) -> dict[str, Any]:
    manual = _gas_manual_or_400(
        molecular_weight, specific_heat_ratio, z, viscosity_pa_s, p1_bar, temperature_c
    )
    if composition is not None:
        if manual is not None:
            raise HTTPException(status_code=400, detail="Manuel gaz ozellikleri ile kompozisyon ayni anda kullanilamaz.")
        if not composition:
            raise HTTPException(status_code=400, detail="Gaz kompozisyonu bos olamaz.")
        basis = composition_basis.strip().lower()
        if basis not in {"molar", "mass"}:
            raise HTTPException(status_code=400, detail="Kompozisyon bazisi 'molar' veya 'mass' olmalidir.")
        try:
            normalized_rows, input_total = prepare_composition_rows(composition)
            summary = evaluate_gas_mixture(normalized_rows, basis, p1_bar, temperature_c, gas_model)
        except (ValueError, OverflowError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception:
            logger.exception("Gas mixture evaluation failed")
            raise HTTPException(status_code=500, detail="Gaz karışımı hesaplama hatası.") from None
        return _pack_gas_summary(
            "composition",
            summary,
            p1_bar,
            temperature_c,
            gas_model,
            composition=normalized_rows,
            composition_basis=basis,
            extra_fields={
                "composition_basis": basis,
                "input_total_percent": input_total,
                "normalized": abs(input_total - 100.0) > 1e-6,
                "components": normalized_rows,
                "mole_fractions": summary.mole_fractions,
                "mass_fractions": summary.mass_fractions,
            },
        )
    if manual is not None:
        manual["model_used"] = "manual"
        return manual
    return _gas_summary_from_preset(gas_preset, p1_bar, temperature_c, gas_model)


def _reject_non_gas_phase(fluid: dict[str, Any], allow_two_phase: bool = False) -> None:
    if allow_two_phase:
        return
    phase = fluid.get("phase")
    phase_diag = fluid.get("phase_diagnostic") or {}
    labels = {"liquid": "sıvı", "supercritical_liquid": "süperkritik sıvı", "two_phase": "iki fazlı"}
    if phase in labels:
        warning_tr = phase_diag.get("warning_tr")
        detail = warning_tr if warning_tr else (
            f"Seçilen P/T'de gaz {labels[phase]} fazında; gaz sizing için gaz veya süperkritik gaz fazı gerekir."
        )
        raise HTTPException(status_code=400, detail=detail)


@lru_cache(maxsize=64)
def _valve_mesh_cached(dn_mm: int, valve_type: str = "globe") -> tuple[dict[str, Any], ...]:
    parts: list[dict[str, Any]] = []
    for (x, y, z, i, j, k), color, name in build_valve_parts(float(dn_mm), valve_type=valve_type):
        positions: list[float] = []
        for px, py, pz in zip(x, y, z, strict=False):
            positions.extend((float(px), float(py), float(pz)))
        indices: list[int] = []
        for a, b, c in zip(i, j, k, strict=False):
            indices.extend((int(a), int(b), int(c)))
        parts.append(
            {
                "name": name,
                "color": color,
                "positions": positions,
                "indices": indices,
            }
        )
    return tuple(parts)


def _valve_mesh(dn_mm: float, valve_type: str = "globe") -> list[dict[str, Any]]:
    dn = int(round(_clamp(float(dn_mm), 15.0, 1000.0)))
    vtype = str(valve_type or "globe").strip().lower()
    return [dict(part) for part in _valve_mesh_cached(dn, vtype)]


def _visuals(
    result: SizingResult,
    characteristic: str,
    authority_pr: float,
    rangeability: float = 50.0,
) -> dict[str, Any]:
    rated_cv = float(result.rated_cv)
    design_cv = float(result.required_cv) * (1.0 + max(float(result.design_margin_pct), 0.0) / 100.0)
    curve = generate_characteristic_curve(rated_cv, design_cv, characteristic, rangeability=rangeability)
    installed = generate_installed_characteristic(
        rated_cv, design_cv, characteristic, valve_authority_pr=authority_pr, rangeability=rangeability
    )
    openings = list(range(0, 101, 5))
    authorities = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    flow_grid: list[list[float]] = []
    for pr in authorities:
        row: list[float] = []
        for pct in openings:
            cv = cv_at_opening(pct, rated_cv, characteristic, rangeability=rangeability)
            ratio = min(cv / rated_cv, 1.0) if rated_cv > 0 else 0.0
            row.append(round(calc_installed_flow_ratio(ratio, pr) * 100.0, 2))
        flow_grid.append(row)
    opening_pct = _clamp(float(result.opening_percent), 0.0, 100.0)
    op_cv = cv_at_opening(opening_pct, rated_cv, characteristic, rangeability=rangeability)
    op_ratio = min(op_cv / rated_cv, 1.0) if rated_cv > 0 else 0.0
    operating_flow = calc_installed_flow_ratio(op_ratio, authority_pr) * 100.0
    return {
        "curve": curve.to_dict(),
        "installed": installed.to_dict(),
        "surface": {
            "openings": openings,
            "authorities": authorities,
            "flow_pct": flow_grid,
            "operating": {
                "opening_pct": opening_pct,
                "authority_pr": authority_pr,
                "flow_pct": round(operating_flow, 2),
            },
        },
    }


def _evaluate_two_phase_liquid(
    p1_bar: float,
    p2_bar: float,
    pv_bar: float,
    temperature_c: float,
    density_kg_m3: float,
    flow_m3h: float,
    required_cv: float,
    valve_dn_mm: float,
    outlet_pipe_dn_mm: float | None = None,
    fl: float = 0.90,
    inlet_quality_x: float = 0.0,
    cp_j_kgk: float = 4184.0,
    h_vap_j_kg: float = 2.26e6,
    mw: float = 18.015,
    fluid_name: str | None = None,
) -> dict[str, Any]:
    if fluid_name and fluid_name != "Water":
        cp_fluid = LIQUID_PRESET_FLUIDS.get(fluid_name, fluid_name)
        with contextlib.suppress(Exception):
            import CoolProp.CoolProp as CP  # noqa: N817

            t_k = temperature_c + 273.15
            mw_cp = float(CP.PropsSI("M", cp_fluid)) * 1000.0
            if mw_cp > 0:
                mw = mw_cp
            cp_val = float(CP.PropsSI("CPMASS", "P", p1_bar * 1e5, "T", t_k, cp_fluid))
            if cp_val > 100.0:
                cp_j_kgk = cp_val
            p_sat_pa = max(pv_bar * 1e5, 1000.0)
            h_g = float(CP.PropsSI("H", "P", p_sat_pa, "Q", 1.0, cp_fluid))
            h_f = float(CP.PropsSI("H", "P", p_sat_pa, "Q", 0.0, cp_fluid))
            if h_g > h_f:
                h_vap_j_kg = h_g - h_f

    is_flashing = flashing_check(p1_bar, p2_bar, pv_bar) or (p2_bar <= pv_bar)
    sigma = cavitation_index(p1_bar, p2_bar, pv_bar)
    severity = cavitation_severity(sigma, fl)
    r_gas_kj = 8.314462618 / max(mw, 1.0)
    t_out_c: float | None = None

    if inlet_quality_x > 0:
        quality_x = inlet_quality_x
        regime = "Girişte İki Fazlı Akış (Two-Phase Inlet)"
    elif is_flashing:
        quality_x = flash_fraction(p1_bar, p2_bar, temperature_c, cp_j_kgk, h_vap_j_kg, r_gas_kj, pv_bar)
        t_out_c = flash_outlet_temperature_c(
            p1_bar, p2_bar, temperature_c, h_vap_j_kg,
            gas_constant_kj_kgk=r_gas_kj,
            vapor_pressure_bar=pv_bar,
        )
        if quality_x <= 0:
            quality_x = max(0.01, min(0.40, (pv_bar - p2_bar) / max(p1_bar, 1.0) * 0.15))
        regime = "Flashing (Buharlaşma / İki Faz)"
    elif sigma <= 2.0:
        quality_x = 0.0
        regime = f"Kavitasyon ({severity})"
    else:
        quality_x = 0.0
        regime = "Tek Fazlı Sıvı (Kavitasyon Yok)"

    t_vap_c = t_out_c if (is_flashing and t_out_c is not None) else temperature_c
    rho_vapor = vapor_density_ideal_gas(p2_bar, t_vap_c, mw)
    if rho_vapor <= 0:
        rho_vapor = max(0.6, p2_bar * 0.8)

    rho_tp = two_phase_density_homogeneous(quality_x, density_kg_m3, rho_vapor)
    cv_tp = flashing_cv_estimate(required_cv, quality_x, density_kg_m3, rho_vapor)
    cv_ratio = (cv_tp / required_cv) if required_cv > 0 else 1.0
    cv_increase_pct = (cv_ratio - 1.0) * 100.0

    mass_flow_kg_s = (flow_m3h * density_kg_m3) / 3600.0
    q_tp_m3_s = mass_flow_kg_s / max(rho_tp, 0.1)
    q_tp_m3_h = q_tp_m3_s * 3600.0

    out_dn = outlet_pipe_dn_mm or valve_dn_mm or 50.0
    area_out_m2 = math.pi * ((out_dn / 1000.0) ** 2) / 4.0
    v_out_tp = q_tp_m3_s / max(area_out_m2, 1e-5)

    v_limit_api14e = (1.22 * 100.0) / math.sqrt(max(rho_tp, 0.1))
    is_erosive = v_out_tp > v_limit_api14e
    erosive_ratio = (v_out_tp / v_limit_api14e) if v_limit_api14e > 0 else 1.0

    recommendations = []
    if is_flashing or inlet_quality_x > 0:
        recommendations.append(
            "Flashing akışında genleşen buhar yüksek hacim ve erozyonel hız yaratır. Geleneksel düz geçişli globe vana "
            "yerine Açılı Vana (Angle Body) veya genişletilmiş çıkışlı (Expanded Outlet) vana gövdesi önerilir."
        )
        recommendations.append(
            "Yüksek hızlı sıvı damlacıklarının gövde aşındırmasını azaltmak için akış yönü 'Flow-to-Close' veya akışı "
            "doğrudan aşağıya yönlendirecek şekilde seçilmelidir."
        )
        recommendations.append(
            "Vana içi trim malzemesi erozyona dirençli sertleştirilmiş alaşım (Stellite No. 6 kaplama veya Masif Tungsten Karbür) seçilmelidir."
        )
        if is_erosive:
            recommendations.append(
                f"Çıkış iki fazlı hızı ({v_out_tp:.1f} m/s) API 14E limitini ({v_limit_api14e:.1f} m/s) aşıyor! "
                "Vana çıkış boru çapı en az bir üst çapa genişletilmelidir."
            )
    elif sigma <= 2.0:
        if sigma < 1.5:
            recommendations.append(
                f"Şiddetli kavitasyon tespit edildi (σ={sigma:.2f}). Çok kademeli (Multi-stage) anti-kavitasyon trim zorunludur."
            )
        else:
            recommendations.append(
                f"Hafif/orta kavitasyon riski (σ={sigma:.2f}). Sertleştirilmiş paslanmaz çelik (17-4PH veya 316+Stellite) trim önerilir."
            )
    else:
        recommendations.append("Sıvı tek fazlı rejimde kalmaktadır (P2 > Pv). Standart trim ve tek fazlı IEC 60534-2-1 boyutlandırması yeterlidir.")

    return {
        "enabled": True,
        "service": "liquid",
        "regime": regime,
        "is_flashing": is_flashing,
        "sigma": round(sigma, 3),
        "cavitation_severity": severity,
        "quality_x": round(quality_x, 4),
        "rho_liquid_kg_m3": round(density_kg_m3, 2),
        "rho_vapor_kg_m3": round(rho_vapor, 3),
        "rho_tp_kg_m3": round(rho_tp, 2),
        "cv_single_phase": round(required_cv, 2),
        "cv_two_phase": round(cv_tp, 2),
        "cv_increase_pct": round(cv_increase_pct, 1),
        "q_tp_m3_h": round(q_tp_m3_h, 2),
        "v_out_tp_m_s": round(v_out_tp, 2),
        "v_limit_api14e_m_s": round(v_limit_api14e, 2),
        "is_erosive": is_erosive,
        "erosive_ratio_pct": round(erosive_ratio * 100.0, 1),
        "flash_outlet_temperature_c": round(t_out_c, 1) if t_out_c is not None else None,
        "recommendations": recommendations,
    }


def _evaluate_two_phase_gas(
    p1_bar: float,
    p2_bar: float,
    temperature_c: float,
    gas_preset: str,
    fluid: dict[str, Any],
    composition: list[dict[str, Any]] | None = None,
    gas_model: str = "auto",
    composition_basis: str = "molar",
) -> dict[str, Any]:
    sg = float(fluid.get("specific_gravity") or ((fluid.get("average_molecular_weight") or 17.38) / 28.9647))
    jt = calc_joule_thomson_drop(
        fluid=gas_preset or "Methane",
        p1_bar_a=p1_bar,
        p2_bar_a=p2_bar,
        t1_c=temperature_c,
        specific_gravity=sg,
        gas_model=gas_model,
    )
    sat_info = get_gas_saturation_info(
        gas_preset, p2_bar, composition=composition, composition_basis=composition_basis, gas_model=gas_model
    )
    t_sat = (sat_info.get("t_sat_c") or sat_info.get("t_dew_c")) if sat_info else None

    flash_target: list[dict[str, Any]] | str = composition if composition is not None else (gas_preset or "Doğal Gaz")
    flash_res = None
    with contextlib.suppress(Exception):
        flash_res = flash_multicomponent_mixture(flash_target, p2_bar, jt.t2_c, composition_basis=composition_basis)

    is_condensing = bool(t_sat is not None and jt.t2_c <= t_sat)
    if flash_res and flash_res.liquid_mass_fraction > 0.001:
        is_condensing = True

    recommendations = []
    if is_condensing:
        liq_pct = (flash_res.liquid_mass_fraction * 100.0) if flash_res else 0.0
        if liq_pct > 0.1 and flash_res and flash_res.rho_liquid_kg_m3:
            regime = f"Joule-Thomson Yoğuşması (%{liq_pct:.1f} Sıvı - PR Flash)"
            recommendations.append(
                f"Vana çıkışında Peng-Robinson VLE hesaplamasına göre %{liq_pct:.1f} kütlesel sıvı damlacığı yoğuşması tespit edildi "
                f"(Yoğunluk: {flash_res.rho_liquid_kg_m3:.1f} kg/m³)."
            )
        else:
            regime = "Joule-Thomson Genleşmesinde Yoğuşma (2 Fazlı Akış)"
            t_sat_str = f"{t_sat:.1f} °C" if t_sat is not None else "doyma sınırı"
            recommendations.append(
                f"Vana çıkışında gaz sıcaklığı ({jt.t2_c:.1f} °C) doyma sıcaklığının ({t_sat_str}) altına inerek sıvı damlacıklarına yoğuşuyor!"
            )
        recommendations.append(
            "Boru hattı çıkışına sıvı ayrıştırıcı (knock-out drum / separator) veya gaz girişine ön ısıtıcı (gas preheater) konulmalıdır."
        )
        recommendations.append("Damlacık erozyonuna karşı vana triminde Stellite sertleştirme ve paslanmaz çelik astar önerilir.")
    elif jt.hydrate_risk:
        regime = "Gaz Hidratı (Kristalleşme) Riski"
        recommendations.append(
            f"Gaz hidrat sıcaklığı ({jt.t_hydrate_c:.1f} °C) çıkış sıcaklığına ({jt.t2_c:.1f} °C) çok yakın! "
            "Hat tıkanmasını önlemek için metanol/glikol enjeksiyonu veya ön ısıtma gereklidir."
        )
    elif jt.freezing_risk:
        regime = "Donma / Buzlanma Riski"
        recommendations.append(
            f"Çıkış sıcaklığı {jt.t2_c:.1f} °C <= 0 °C. Dış ortam nemi veya gaz içi su donma riski taşır."
        )
    else:
        regime = "Kuru Gaz Fazı (Yoğuşma Yok)"
        recommendations.append(
            f"Genleşme sonrası gaz sıcaklığı: {jt.t2_c:.1f} °C (ΔT_JT: {-jt.delta_t_c:+.1f} °C). Gaz fazı korunuyor."
        )

    res_dict: dict[str, Any] = {
        "enabled": True,
        "service": "gas",
        "regime": regime,
        "t1_c": round(temperature_c, 1),
        "t2_c": round(jt.t2_c, 1),
        "delta_t_jt_c": round(-jt.delta_t_c, 1),
        "mu_jt_c_per_bar": round(jt.mu_jt_c_per_bar, 3),
        "t_sat_p2_c": round(t_sat, 1) if t_sat is not None else None,
        "is_condensing": is_condensing,
        "hydrate_risk": jt.hydrate_risk,
        "t_hydrate_c": round(jt.t_hydrate_c, 1),
        "freezing_risk": jt.freezing_risk,
        "t_preheat_min_c": round(jt.t_preheat_min_c, 1),
        "recommendations": recommendations,
    }
    if flash_res:
        res_dict["quality_x"] = round(flash_res.vapor_mass_fraction, 4)
        res_dict["liquid_mass_fraction"] = round(flash_res.liquid_mass_fraction, 4)
        res_dict["rho_liquid_kg_m3"] = flash_res.rho_liquid_kg_m3
        res_dict["rho_vapor_kg_m3"] = flash_res.rho_vapor_kg_m3
        res_dict["rho_tp_kg_m3"] = flash_res.rho_tp_kg_m3
        res_dict["vle_method"] = flash_res.method_used

    return res_dict


def _evaluate_two_phase_steam(
    p1_bar: float,
    p2_bar: float,
    temperature_c: float,
) -> dict[str, Any]:
    try:
        from CoolProp.CoolProp import PropsSI

        from fluid_properties import get_saturated_steam_temperature

        p1_pa = p1_bar * 1e5
        p2_pa = p2_bar * 1e5
        t1_k = temperature_c + 273.15
        t_sat_in = get_saturated_steam_temperature(p1_bar)
        if p1_bar < 220.64 and temperature_c <= t_sat_in + 0.5:
            h1 = PropsSI("H", "P", p1_pa, "Q", 1.0, "Water")
        else:
            h1 = PropsSI("H", "P", p1_pa, "T", t1_k, "Water")
        t_sat_k = PropsSI("T", "P", p2_pa, "Q", 1.0, "Water")
        h_f = PropsSI("H", "P", p2_pa, "Q", 0.0, "Water")
        h_g = PropsSI("H", "P", p2_pa, "Q", 1.0, "Water")
        t_sat_c = t_sat_k - 273.15
        if h1 < h_g:
            quality_x = max(0.0, min(1.0, (h1 - h_f) / max(h_g - h_f, 1e-3)))
            t2_c = t_sat_c
            is_wet = True
        else:
            t2_k = PropsSI("T", "P", p2_pa, "H", h1, "Water")
            t2_c = t2_k - 273.15
            quality_x = 1.0
            is_wet = False
    except Exception:
        t_sat_c = 100.0 * (p2_bar ** 0.25)
        t2_c = temperature_c - 15.0
        quality_x = 1.0
        is_wet = False

    recommendations = []
    if is_wet and quality_x < 0.999:
        moisture_pct = (1.0 - quality_x) * 100.0
        regime = f"Islak Buhar / 2 Fazlı Genleşme (%{moisture_pct:.1f} Nem/Su Damlacığı)"
        recommendations.append(
            f"Kızgın/doymuş buhar vana çıkışında kısmen yoğuşarak %{moisture_pct:.1f} su damlacığı (wet steam) içermektedir."
        )
        recommendations.append(
            "Yüksek hızlı su damlacıkları erozyon ve kavitasyona yol açar. "
            "Vana çıkış borusu genişletilmeli, vana trimi sertleştirilmiş (Stellite) seçilmelidir."
        )
        recommendations.append("Vana sonrasına kondenstop veya damla tutucu (moisture separator) konulması önerilir.")
    else:
        regime = "Kızgın Buhar Fazı Korunuyor"
        recommendations.append(
            f"Vana çıkışında buhar kızgın buhar fazını koruyor (T2={t2_c:.1f} °C, Tsat={t_sat_c:.1f} °C). Tek fazlı gaz/buhar denklemleri geçerlidir."
        )

    return {
        "enabled": True,
        "service": "steam",
        "regime": regime,
        "is_wet": is_wet,
        "quality_x": round(quality_x, 4),
        "moisture_pct": round((1.0 - quality_x) * 100.0, 2) if is_wet else 0.0,
        "t1_c": round(temperature_c, 1),
        "t2_c": round(t2_c, 1),
        "t_sat_p2_c": round(t_sat_c, 1),
        "recommendations": recommendations,
    }


def _response(
    result: SizingResult,
    fluid: dict[str, Any],
    vendor_meta: dict[str, Any],
    characteristic: str,
    authority_pr: float,
    pipe_inlet_diameter_mm: float | None = None,
    pipe_outlet_diameter_mm: float | None = None,
    two_phase_analysis: dict[str, Any] | None = None,
    rangeability: float = 50.0,
) -> dict[str, Any]:
    payload = _json_safe(asdict(result))
    extra = payload.pop("extra", {}) or {}
    payload.update(extra)
    if pipe_inlet_diameter_mm is not None:
        payload["pipe_inlet_diameter_mm"] = pipe_inlet_diameter_mm
    if pipe_outlet_diameter_mm is not None:
        payload["pipe_outlet_diameter_mm"] = pipe_outlet_diameter_mm
    payload["fluid"] = _json_safe(fluid)
    payload["vendor"] = _json_safe(vendor_meta)
    payload["visuals"] = _json_safe(_visuals(result, characteristic, authority_pr, rangeability=rangeability))
    if two_phase_analysis is not None:
        payload["two_phase_analysis"] = _json_safe(two_phase_analysis)
    if isinstance(payload.get("valve_spec"), dict):
        try:
            from packing_emissions import recommend_packing_system

            temp_c = float(payload.get("temperature_c", fluid.get("temperature_c", 25.0)))
            fluid_name = str(
                fluid.get("gas_preset")
                or fluid.get("fluid_name")
                or fluid.get("mixture_string")
                or fluid.get("preset")
                or fluid.get("name")
                or payload.get("service")
                or "Water"
            )
            pack = recommend_packing_system(
                service=str(payload.get("service") or "liquid"),
                fluid_name=fluid_name,
                temperature_c=temp_c,
                pressure_bar_a=float(payload.get("p1", 10.0)),
            )
            payload["valve_spec"].setdefault("packing_standard", pack.emission_class)
            payload["valve_spec"].setdefault("packing_note", f"{pack.packing_type} — {pack.description}")
        except Exception:
            pass
    if payload.get("service") == "gas" and "joule_thomson_dt_c" not in payload:
        if isinstance(two_phase_analysis, dict) and two_phase_analysis.get("delta_t_jt_c") is not None:
            payload["joule_thomson_dt_c"] = two_phase_analysis["delta_t_jt_c"]
            payload["temperature_outlet_c"] = two_phase_analysis.get("t2_c")
        else:
            try:
                p1_val = float(payload.get("p1", 0.0))
                p2_val = float(payload.get("p2", 0.0))
                t1_val = float(payload.get("temperature_c", 20.0))
                if p1_val > p2_val > 0.0:
                    jt_fluid = str(
                        fluid.get("gas_preset")
                        or fluid.get("fluid_name")
                        or fluid.get("mixture_string")
                        or fluid.get("preset")
                        or fluid.get("name")
                        or "Methane"
                    )
                    jt = calc_joule_thomson_drop(
                        fluid=jt_fluid,
                        p1_bar_a=p1_val,
                        p2_bar_a=p2_val,
                        t1_c=t1_val,
                        specific_gravity=float(payload.get("gas_specific_gravity", 0.60)),
                        gas_model=str(fluid.get("model_used") or "auto"),
                    )
                    payload["joule_thomson_dt_c"] = round(-jt.delta_t_c, 1)
                    payload["temperature_outlet_c"] = round(jt.t2_c, 1)
            except Exception:
                pass
    return _json_safe(payload)


def _run_sizing(operation, *args, **kwargs) -> SizingResult:
    try:
        return operation(*args, **kwargs)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Sizing operation failed")
        raise HTTPException(status_code=500, detail="Hesaplama hatası.") from None


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


def _vendor_list() -> list[dict[str, Any]]:
    vendors = []
    for key in get_vendor_options():
        definition = get_vendor_definition(key)
        vendors.append(
            {
                "key": key,
                "label": f"{definition.vendor} · {definition.family} · {definition.style}",
                "vendor": definition.vendor,
                "region": definition.region,
                "family": definition.family,
                "style": definition.style,
                "service": definition.service,
                "fl": definition.fl,
                "xt": definition.xt,
                "fd": definition.fd,
                "sizes": [
                    {"dn_mm": size.dn_mm, "inch": size.inch, "cv_rated": size.cv_rated}
                    for size in definition.sizes
                ],
            }
        )
    return vendors


@app.get("/api/vendors")
def vendors() -> list[dict[str, Any]]:
    return _vendor_list()


@app.get("/api/catalog-matches")
def catalog_matches(
    required_cv: float,
    design_margin: float = 10.0,
    characteristic: str = "equal_percentage",
    region: str | None = Query(None, max_length=64),
) -> list[dict[str, Any]]:
    req_cv = _require_positive(required_cv, "Gerekli Cv")
    margin = _number_or_400(design_margin, "Tasarım marjı")
    char = _characteristic_or_400(characteristic)
    if margin < 0 or margin > 200:
        raise HTTPException(status_code=400, detail="Tasarım marjı %0 ile %200 arasında olmalıdır.")
    matches = find_catalog_matches(
        required_cv=req_cv,
        design_margin_pct=margin,
        flow_characteristic=char,
        region_filter=region,
    )
    return _json_safe([
        {
            "vendor_key": m.vendor_key,
            "vendor_name": m.vendor_name,
            "region": m.region,
            "family": m.family,
            "style": m.style,
            "dn_mm": m.dn_mm,
            "dn_inch": m.dn_inch,
            "rated_cv": m.rated_cv,
            "required_cv": m.required_cv,
            "opening_pct": m.opening_pct,
            "status": m.status,
            "status_label": m.status_label,
            "pressure_class": m.pressure_class,
            "leakage_class": m.leakage_class,
            "fl": m.fl,
            "xt": m.xt,
        }
        for m in matches
    ])


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    vendors = _vendor_list()
    units = {
        "temperature": [{"key": key, "label": label} for key, label in TEMPERATURE_UNITS.items()],
        "pressure": [{"key": key, "label": label} for key, label in PRESSURE_UNITS.items()],
        "liquid_flow": [{"key": key, "label": label} for key, label in LIQUID_FLOW_UNITS.items()],
        "gas_flow": [{"key": key, "label": label} for key, label in GAS_FLOW_UNITS.items()],
        "steam_flow": [{"key": key, "label": label} for key, label in STEAM_FLOW_UNITS.items()],
    }
    return {
        "version": __version__,
        "vendors": vendors,
        "units": units,
        "default_units": DEFAULT_UNITS,
        "characteristics": CHARACTERISTICS,
        "liquid_presets": [
            {"key": key, **preset} for key, preset in LIQUID_PRESETS.items()
        ],
        "gas_presets": [{"name": name, **preset} for name, preset in GAS_PRESETS.items()],
        "gas_components": gas_component_options(),
        "gas_component_aliases": GAS_COMPONENT_ALIASES,
    }


@app.get("/api/valve-mesh")
def valve_mesh(
    dn: float = Query(50.0, ge=15.0, le=1000.0),
    valve_type: str = Query("globe", max_length=32),
) -> dict[str, Any]:
    return {"dn_mm": int(round(dn)), "valve_type": valve_type.strip().lower(), "parts": _valve_mesh(dn, valve_type)}


@app.post("/api/gas-properties")
def gas_properties(request: GasPropertiesRequest) -> dict[str, Any]:
    pressure_unit = _unit_or_400("pressure", request.pressure_unit)
    temperature_unit = _unit_or_400("temperature", request.temperature_unit)
    p1_bar = _absolute_pressure_or_400(request.pressure_value, pressure_unit, "Giriş basıncı")
    temperature_c = _temperature_or_400(request.temperature_value, temperature_unit)
    composition = [row.model_dump() for row in request.composition] if request.composition is not None else None
    return _json_safe(
        _gas_summary(
            request.gas_preset,
            p1_bar,
            temperature_c,
            composition=composition,
            composition_basis=request.composition_basis,
            gas_model=request.gas_model,
        )
    )


@app.post("/api/liquid-properties")
def liquid_properties(request: LiquidPropertiesRequest) -> dict[str, Any]:
    pressure_unit = _unit_or_400("pressure", request.pressure_unit)
    temperature_unit = _unit_or_400("temperature", request.temperature_unit)
    pressure_bar_a = _absolute_pressure_or_400(request.pressure_value, pressure_unit, "Giriş basıncı")
    temperature_c = _temperature_or_400(request.temperature_value, temperature_unit)
    try:
        return _json_safe(evaluate_liquid_preset(request.preset, pressure_bar_a, temperature_c))
    except Exception as exc:
        _handle_endpoint_error(exc, "Liquid properties")


@app.post("/api/convert")
def convert(request: ConvertRequest) -> dict[str, Any]:
    if request.kind not in {"temperature", "pressure", "liquid_flow", "gas_flow", "steam_flow"}:
        raise HTTPException(status_code=400, detail=f"Bilinmeyen birim türü: {request.kind}")
    from_unit = _unit_or_400(request.kind, request.from_unit)
    to_unit = _unit_or_400(request.kind, request.to_unit)
    if not request.values:
        raise HTTPException(status_code=400, detail="Dönüştürülecek değer listesi boş.")
    values = [_number_or_400(value, "Değer") for value in request.values]
    density = request.density_kg_m3
    z = request.z
    if request.kind == "gas_flow" and (
        request.from_unit in {"m3h", "kgh"} or request.to_unit in {"m3h", "kgh"}
    ):
        p1_bar = request.pressure_bar_a
        temperature_c = request.temperature_c
        if p1_bar is None or temperature_c is None:
            raise HTTPException(
                status_code=400, detail="Gaz debi dönüşümü için giriş basıncı ve sıcaklık gereklidir."
            )
        summary = _gas_summary(
            request.gas_preset or "Doğal Gaz",
            p1_bar,
            temperature_c,
            request.molecular_weight,
            request.specific_heat_ratio,
            request.z,
            request.viscosity_pa_s,
            composition=[row.model_dump() for row in request.composition] if request.composition is not None else None,
            composition_basis=request.composition_basis,
            gas_model=request.gas_model,
        )
        density = summary["density_kg_m3"]
        z = summary["z"]
    try:
        converted = [
            convert_unit(
                request.kind,
                value,
                from_unit,
                to_unit,
                density_kg_m3=density,
                pressure_bar_a=request.pressure_bar_a,
                temperature_c=request.temperature_c,
                z=z if z is not None else 1.0,
            )
            for value in values
        ]
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if any(not math.isfinite(value) for value in converted):
        raise HTTPException(status_code=400, detail="Dönüşüm sonucu geçersiz.")
    return {"values": _json_safe(converted)}


@app.post("/api/size/liquid")
def size_liquid(request: LiquidRequest) -> dict[str, Any]:
    flow_unit = _unit_or_400("liquid_flow", request.flow_unit)
    pressure_unit = _unit_or_400("pressure", request.pressure_unit)
    temperature_unit = _unit_or_400("temperature", request.temperature_unit)
    characteristic = _characteristic_or_400(request.flow_characteristic)
    _validate_pipes(request.pipe_inlet_diameter_mm, request.pipe_outlet_diameter_mm)
    if request.target_dn_mm is not None:
        _require_positive(request.target_dn_mm, "Hedef DN")
    definition, vendor_meta = _vendor(request.vendor)
    density = _require_positive(request.density_kg_m3, "Yoğunluk")
    viscosity = _require_positive(request.viscosity_pa_s, "Viskozite")
    p1_bar = _absolute_pressure_or_400(request.p1_value, pressure_unit, "Giriş basıncı")
    p2_bar = _absolute_pressure_or_400(request.p2_value, pressure_unit, "Çıkış basıncı")
    vapor_pressure_unit = _unit_or_400("pressure", request.vapor_pressure_unit)
    critical_pressure_unit = _unit_or_400("pressure", request.critical_pressure_unit)
    pv_bar = pressure_to_bar_a(
        _number_or_400(request.vapor_pressure_value, "Buhar basıncı"), vapor_pressure_unit
    )
    if pv_bar < 0:
        raise HTTPException(status_code=400, detail="Buhar basıncı negatif olamaz.")
    pc_bar = _absolute_pressure_or_400(
        request.critical_pressure_value, critical_pressure_unit, "Kritik basınç"
    )
    temperature_c = _temperature_or_400(request.temperature_value, temperature_unit)
    flow_m3h = liquid_flow_to_m3h(
        _require_positive(request.flow_value, "Debi"), flow_unit, density
    )
    margin = _clamp(_number_or_400(request.design_margin_pct, "Tasarım marjı"), 0.0, 100.0)
    authority = _clamp(_number_or_400(request.authority_pr, "Otorite"), 0.01, 1.0)
    effective_pv = pv_bar
    if request.advanced_two_phase:
        ff = 0.96 - 0.28 * math.sqrt(max(pv_bar / max(pc_bar, 1.0), 0.0))
        if p1_bar <= ff * pv_bar:
            effective_pv = min(pv_bar, (p1_bar / max(ff, 0.5)) * 0.98)
    data = LiquidSizingInput(
        flow_m3h=flow_m3h,
        inlet_pressure_bar_a=p1_bar,
        outlet_pressure_bar_a=p2_bar,
        density_kg_m3=density,
        vapor_pressure_bar_a=effective_pv,
        critical_pressure_bar_a=pc_bar,
        viscosity_pa_s=viscosity,
        fl=definition.fl or 0.9,
        fd=definition.fd or 1.0,
        pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
        pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
        temperature_c=temperature_c,
    )
    result = _run_sizing(
        size_liquid_valve,
        data,
        valve_series=list(definition.sizes),
        valve_meta=vendor_meta,
        design_margin_pct=margin,
        flow_characteristic=characteristic,
        rangeability=definition.rangeability,
        target_dn_mm=request.target_dn_mm,
    )
    fluid = {
        "service": "liquid",
        "fluid_name": request.fluid_name or "Liquid",
        "temperature_c": temperature_c,
        "density_kg_m3": density,
        "vapor_pressure_bar_a": pv_bar,
        "critical_pressure_bar_a": pc_bar,
        "viscosity_pa_s": viscosity,
        "flow_m3h": flow_m3h,
        "vendor_fl": definition.fl,
        "vendor_fd": definition.fd,
    }
    two_phase_analysis: dict[str, Any] | None = None
    if request.advanced_two_phase:
        two_phase_analysis = _evaluate_two_phase_liquid(
            p1_bar=p1_bar,
            p2_bar=p2_bar,
            pv_bar=pv_bar,
            temperature_c=temperature_c,
            density_kg_m3=density,
            flow_m3h=flow_m3h,
            required_cv=result.required_cv,
            valve_dn_mm=float(result.valve_dn_mm or 50.0),
            outlet_pipe_dn_mm=request.pipe_outlet_diameter_mm,
            fl=definition.fl or 0.9,
            inlet_quality_x=request.inlet_vapor_quality_x,
            fluid_name=request.fluid_name,
        )
    return _response(
        result, fluid, vendor_meta, characteristic, authority,
        pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
        pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
        two_phase_analysis=two_phase_analysis,
        rangeability=definition.rangeability,
    )


@app.post("/api/size/gas")
def size_gas(request: GasRequest) -> dict[str, Any]:
    flow_unit = _unit_or_400("gas_flow", request.flow_unit)
    pressure_unit = _unit_or_400("pressure", request.pressure_unit)
    temperature_unit = _unit_or_400("temperature", request.temperature_unit)
    characteristic = _characteristic_or_400(request.flow_characteristic)
    _validate_pipes(request.pipe_inlet_diameter_mm, request.pipe_outlet_diameter_mm)
    if request.target_dn_mm is not None:
        _require_positive(request.target_dn_mm, "Hedef DN")
    definition, vendor_meta = _vendor(request.vendor)
    p1_bar = _absolute_pressure_or_400(request.p1_value, pressure_unit, "Giriş basıncı")
    p2_bar = _absolute_pressure_or_400(request.p2_value, pressure_unit, "Çıkış basıncı")
    temperature_c = _temperature_or_400(request.temperature_value, temperature_unit)
    composition_rows = [row.model_dump() for row in request.composition] if request.composition is not None else None
    fluid = _gas_summary(
        request.gas_preset,
        p1_bar,
        temperature_c,
        request.molecular_weight,
        request.specific_heat_ratio,
        request.z,
        request.viscosity_pa_s,
        composition=composition_rows,
        composition_basis=request.composition_basis,
        gas_model=request.gas_model,
    )
    _reject_non_gas_phase(fluid, allow_two_phase=request.advanced_two_phase)
    phase = fluid.get("phase")
    margin = _clamp(_number_or_400(request.design_margin_pct, "Tasarım marjı"), 0.0, 100.0)
    authority = _clamp(_number_or_400(request.authority_pr, "Otorite"), 0.01, 1.0)

    two_phase_analysis: dict[str, Any] | None = None
    if request.advanced_two_phase and phase in ("liquid", "supercritical_liquid", "two_phase"):
        mw = _finite_positive(fluid.get("average_molecular_weight"), 16.04)
        density_kg_m3 = _finite_positive(fluid.get("density_kg_m3"), 420.0)
        if request.flow_unit == "kgh":
            mass_kg_h = steam_flow_to_kgh(_require_positive(request.flow_value, "Debi"), request.flow_unit)
            flow_m3h = mass_kg_h / max(density_kg_m3, 1.0)
            flow_nm3h = (mass_kg_h / mw) * 22.414
        else:
            flow_nm3h = gas_flow_to_nm3h(
                _require_positive(request.flow_value, "Debi"),
                flow_unit,
                pressure_bar_a=p1_bar,
                temperature_c=temperature_c,
                z=_finite_positive(fluid.get("z"), 1.0),
                density_kg_m3=density_kg_m3,
            )
            mass_kg_h = (flow_nm3h / 22.414) * mw
            flow_m3h = mass_kg_h / max(density_kg_m3, 1.0)

        pv_bar = None
        pc_bar = None
        with contextlib.suppress(Exception):
            import CoolProp.CoolProp as CP  # noqa: N817

            cp_name = str(fluid.get("mixture_string") or request.gas_preset or "")
            if cp_name in GAS_PRESETS and GAS_PRESETS[cp_name].get("components"):
                comps = GAS_PRESETS[cp_name]["components"]
                if len(comps) == 1:
                    cp_name = str(comps[0]["component"])
            if cp_name and not cp_name.startswith("HEOS::"):
                pc_bar = float(CP.PropsSI("Pcrit", cp_name)) / 1e5
                pv_bar = float(CP.PropsSI("P", "T", temperature_c + 273.15, "Q", 0, cp_name)) / 1e5
        if pc_bar is None or pc_bar <= 0:
            if composition_rows:
                w_pc = 0.0
                w_tot = 0.0
                for row in composition_rows:
                    cname = str(row.get("component") or "")
                    frac = float(row.get("fraction_pct") or 0.0)
                    cmeta = HYDROCARBON_CRITICAL_CONSTANTS.get(cname)
                    if cmeta and frac > 0:
                        w_pc += (float(cmeta["pc_pa"]) / 1e5) * frac
                        w_tot += frac
                if w_tot > 0:
                    pc_bar = w_pc / w_tot
            elif request.gas_preset in HYDROCARBON_CRITICAL_CONSTANTS:
                pc_bar = float(HYDROCARBON_CRITICAL_CONSTANTS[request.gas_preset]["pc_pa"]) / 1e5
        if pv_bar is None or pv_bar <= 0:
            sat_in = get_gas_saturation_info(
                request.gas_preset, p1_bar, composition=composition_rows,
                composition_basis=request.composition_basis, gas_model=request.gas_model,
            )
            if sat_in and sat_in.get("p_sat_bar"):
                pv_bar = float(sat_in["p_sat_bar"])
        pv_val = max(0.01, float(pv_bar) if pv_bar is not None and pv_bar > 0 else min(p1_bar * 0.90, p2_bar * 0.95))
        pc_val = max(pv_val * 1.05, float(pc_bar) if pc_bar is not None and pc_bar > 0 else 46.0)
        liquid_data = LiquidSizingInput(
            flow_m3h=flow_m3h,
            inlet_pressure_bar_a=p1_bar,
            outlet_pressure_bar_a=p2_bar,
            density_kg_m3=density_kg_m3,
            vapor_pressure_bar_a=pv_val,
            critical_pressure_bar_a=pc_val,
            viscosity_pa_s=_finite_positive(fluid.get("viscosity_pa_s"), 1.5e-4),
            fl=definition.fl or 0.9,
            fd=definition.fd or 1.0,
            pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
            pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
            temperature_c=temperature_c,
        )
        result = _run_sizing(
            size_liquid_valve,
            liquid_data,
            valve_series=list(definition.sizes),
            valve_meta=vendor_meta,
            design_margin_pct=margin,
            flow_characteristic=characteristic,
            rangeability=definition.rangeability,
            target_dn_mm=request.target_dn_mm,
        )
        fluid.update({
            "service": "gas",
            "flow_nm3h": flow_nm3h,
            "flow_m3h": flow_m3h,
            "p1_bar_a": p1_bar,
            "p2_bar_a": p2_bar,
            "vapor_pressure_bar_a": pv_val,
            "critical_pressure_bar_a": pc_val,
            "condensed_liquid": True,
        })
        two_phase_analysis = _evaluate_two_phase_gas(
            p1_bar=p1_bar,
            p2_bar=p2_bar,
            temperature_c=temperature_c,
            gas_preset=request.gas_preset,
            fluid=fluid,
            composition=composition_rows,
            gas_model=request.gas_model,
            composition_basis=request.composition_basis,
        )
        return _response(
            result, fluid, vendor_meta, characteristic, authority,
            pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
            pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
            two_phase_analysis=two_phase_analysis,
            rangeability=definition.rangeability,
        )

    flow_nm3h = gas_flow_to_nm3h(
        _require_positive(request.flow_value, "Debi"),
        flow_unit,
        pressure_bar_a=p1_bar,
        temperature_c=temperature_c,
        z=float(fluid["z"] or 1.0),
        density_kg_m3=fluid["density_kg_m3"],
    )
    data = GasSizingInput(
        flow_nm3h=flow_nm3h,
        inlet_pressure_bar_a=p1_bar,
        outlet_pressure_bar_a=p2_bar,
        temperature_c=temperature_c,
        molecular_weight=float(fluid["average_molecular_weight"]),
        specific_heat_ratio=float(fluid["specific_heat_ratio"] or 1.30),
        viscosity_pa_s=float(fluid["viscosity_pa_s"] or 1e-5),
        z=float(fluid["z"] or 1.0),
        fl=definition.fl or 0.9,
        fd=definition.fd or 1.0,
        xt=definition.xt or 0.7,
        pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
        pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
    )
    result = _run_sizing(
        size_gas_valve,
        data,
        valve_series=list(definition.sizes),
        valve_meta=vendor_meta,
        design_margin_pct=margin,
        flow_characteristic=characteristic,
        rangeability=definition.rangeability,
        target_dn_mm=request.target_dn_mm,
    )
    fluid.update({"service": "gas", "flow_nm3h": flow_nm3h, "p1_bar_a": p1_bar, "p2_bar_a": p2_bar})
    if request.advanced_two_phase:
        two_phase_analysis = _evaluate_two_phase_gas(
            p1_bar=p1_bar,
            p2_bar=p2_bar,
            temperature_c=temperature_c,
            gas_preset=request.gas_preset,
            fluid=fluid,
            composition=composition_rows,
            gas_model=request.gas_model,
            composition_basis=request.composition_basis,
        )
    return _response(
        result, fluid, vendor_meta, characteristic, authority,
        pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
        pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
        two_phase_analysis=two_phase_analysis,
        rangeability=definition.rangeability,
    )


@app.post("/api/size/steam")
def size_steam(request: SteamRequest) -> dict[str, Any]:
    flow_unit = _unit_or_400("steam_flow", request.flow_unit)
    pressure_unit = _unit_or_400("pressure", request.pressure_unit)
    temperature_unit = _unit_or_400("temperature", request.temperature_unit)
    characteristic = _characteristic_or_400(request.flow_characteristic)
    _validate_pipes(request.pipe_inlet_diameter_mm, request.pipe_outlet_diameter_mm)
    if request.target_dn_mm is not None:
        _require_positive(request.target_dn_mm, "Hedef DN")
    definition, vendor_meta = _vendor(request.vendor)
    p1_bar = _absolute_pressure_or_400(request.p1_value, pressure_unit, "Giriş basıncı")
    p2_bar = _absolute_pressure_or_400(request.p2_value, pressure_unit, "Çıkış basıncı")
    temperature_c = _temperature_or_400(request.temperature_value, temperature_unit)
    phase_state = evaluate_steam_state(p1_bar, temperature_c)
    if phase_state["is_wet"]:
        raise HTTPException(
            status_code=400,
            detail="Islak/iki fazlı buhar için sıvı-buhar iki fazlı model kullanılmalıdır; kızgın veya doymuş buhar girin.",
        )
    flow_kg_h = steam_flow_to_kgh(_require_positive(request.flow_value, "Debi"), flow_unit)
    k = 1.30
    z = 1.0
    property_warning = None
    iapws = get_steam_properties_iapws(p1_bar, temperature_c)
    if iapws is not None:
        k = float(iapws["specific_heat_ratio"])
        z = float(iapws["z"])
    else:
        property_warning = "IAPWS-IF97 kullanılamadı; k/Z CoolProp veya ideal varsayımlardan alındı."
        try:
            props = get_pure_fluid_state("Water", p1_bar, temperature_c)
            k = float(props["specific_heat_ratio"])
            z = float(props["z"])
        except Exception:
            pass
    margin = _clamp(_number_or_400(request.design_margin_pct, "Tasarım marjı"), 0.0, 100.0)
    authority = _clamp(_number_or_400(request.authority_pr, "Otorite"), 0.01, 1.0)
    data = SteamSizingInput(
        flow_kg_h=flow_kg_h,
        inlet_pressure_bar_a=p1_bar,
        outlet_pressure_bar_a=p2_bar,
        temperature_c=temperature_c,
        specific_heat_ratio=k,
        z=z,
        xt=definition.xt or 0.72,
        fl=definition.fl or 0.9,
        fd=definition.fd or 1.0,
        pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
        pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
    )
    result = _run_sizing(
        size_steam_valve,
        data,
        valve_series=list(definition.sizes),
        valve_meta=vendor_meta,
        design_margin_pct=margin,
        flow_characteristic=characteristic,
        rangeability=definition.rangeability,
        target_dn_mm=request.target_dn_mm,
    )
    fluid = {
        "service": "steam",
        "flow_kg_h": flow_kg_h,
        "temperature_c": temperature_c,
        "specific_heat_ratio": k,
        "z": z,
        "phase": phase_state["phase"],
        "phase_label": phase_state["phase_label"],
        "phase_warnings": phase_state["warnings"],
        "property_warning": property_warning,
        "vendor_xt": definition.xt,
    }
    two_phase_analysis: dict[str, Any] | None = None
    if request.advanced_two_phase:
        two_phase_analysis = _evaluate_two_phase_steam(
            p1_bar=p1_bar,
            p2_bar=p2_bar,
            temperature_c=temperature_c,
        )
    return _response(
        result, fluid, vendor_meta, characteristic, authority,
        pipe_inlet_diameter_mm=request.pipe_inlet_diameter_mm,
        pipe_outlet_diameter_mm=request.pipe_outlet_diameter_mm,
        two_phase_analysis=two_phase_analysis,
        rangeability=definition.rangeability,
    )


def _handle_endpoint_error(exc: Exception, context: str) -> NoReturn:
    if isinstance(exc, HTTPException):
        raise exc
    if isinstance(exc, (ValueError, OverflowError)):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    logger.exception("%s failed", context)
    raise HTTPException(status_code=500, detail="İşlem sırasında beklenmeyen bir hata oluştu.") from None


class ProjectExportRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    service: str
    data: dict[str, Any]


@app.post("/api/project/export")
def export_project(req: ProjectExportRequest) -> JSONResponse:
    try:
        service = req.service.lower()
        payload = build_project_payload(service, req.data)
        validate_project_payload(payload)
        return JSONResponse(content=payload)
    except Exception as exc:
        _handle_endpoint_error(exc, "Project export")


@app.post("/api/project/import")
async def import_project(request: Request) -> JSONResponse:
    raw = await request.body()
    if len(raw) > MAX_PROJECT_JSON_BYTES:
        raise HTTPException(status_code=413, detail="Proje dosyası boyutu izin verilen sınırı (512 KB) aşıyor.")
    try:
        payload = load_project_json(raw.decode("utf-8"))
        return JSONResponse(content=payload)
    except Exception as exc:
        _handle_endpoint_error(exc, "Project import")


class ISA20ReportRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    tag_number: str = Field("CV-101", max_length=64)
    service_description: str = Field("Proses Kontrol Vanası", max_length=256)
    line_number: str = Field('3"-P-101-CS', max_length=64)
    pid_number: str = Field("PID-010", max_length=64)
    service_type: str = Field("Liquid", max_length=32)
    fluid_name: str = Field("Water", max_length=128)
    sizing_result: dict[str, Any]
    vendor_key: str = Field("fisher_globe_eqpct", max_length=64)
    body_material: str = Field("WCB", max_length=64)
    bonnet_type: str = Field("Standard", max_length=64)
    end_connections: str = Field("Flanged ASME B16.5 RF", max_length=128)


@app.post("/api/report/isa20")
def generate_isa20(req: ISA20ReportRequest) -> dict[str, Any]:
    try:
        sheet = build_isa20_datasheet(
            tag_number=req.tag_number,
            service_description=req.service_description,
            line_number=req.line_number,
            pid_number=req.pid_number,
            service_type=req.service_type,
            fluid_name=req.fluid_name,
            sizing_result=req.sizing_result,
            vendor_key=req.vendor_key,
            body_material=req.body_material,
            bonnet_type=req.bonnet_type,
            end_connections=req.end_connections,
        )
        return {
            "markdown": generate_isa20_markdown(sheet),
            "html": generate_isa20_html(sheet),
            "datasheet": _json_safe(asdict(sheet)),
        }
    except (TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail=f"Geçersiz boyutlandırma verisi: {exc}") from exc
    except Exception as exc:
        _handle_endpoint_error(exc, "ISA-20 report generation")


class MarkdownReportRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    service: str = Field(..., max_length=32)
    fluid_summary: dict[str, Any] | None = None
    sizing_result: dict[str, Any]


@app.post("/api/report/markdown")
def generate_markdown_report(req: MarkdownReportRequest) -> dict[str, str]:
    try:
        sizing_obj = _pack_result(req.sizing_result)
        report_md = build_report(req.service, req.fluid_summary, sizing_obj)
        return {"report_markdown": report_md}
    except (TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail=f"Geçersiz boyutlandırma verisi: {exc}") from exc
    except Exception as exc:
        _handle_endpoint_error(exc, "Markdown report generation")


class MultiCaseInputItem(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    name: str
    flow: float = Field(..., gt=0, allow_inf_nan=False)
    p1_bar_a: float = Field(..., gt=0, allow_inf_nan=False)
    p2_bar_a: float = Field(..., gt=0, allow_inf_nan=False)
    temperature_c: float = Field(..., ge=-273.15, le=2000.0, allow_inf_nan=False)
    extra_props: dict[str, Any] = Field(default_factory=dict)


class MultiCaseRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    service: str = "liquid"
    cases: list[MultiCaseInputItem] = Field(..., min_length=1, max_length=25)
    base_fluid_data: dict[str, Any]
    vendor: str = "fisher_globe_eqpct"
    flow_characteristic: str = "equal_percentage"
    pipe_inlet_diameter_mm: float | None = None
    pipe_outlet_diameter_mm: float | None = None


@app.post("/api/size/multi-case")
def size_multicase_endpoint(req: MultiCaseRequest) -> dict[str, Any]:
    try:
        service = req.service.lower()
        characteristic = _characteristic_or_400(req.flow_characteristic)
        _validate_pipes(req.pipe_inlet_diameter_mm, req.pipe_outlet_diameter_mm)
        definition, _ = _vendor(req.vendor)
        cases = [
            OperatingCase(
                name=c.name,
                flow=c.flow,
                p1_bar_a=c.p1_bar_a,
                p2_bar_a=c.p2_bar_a,
                temperature_c=c.temperature_c,
                extra_props=c.extra_props,
            )
            for c in req.cases
        ]
        vendor_defaults = {
            k: v
            for k, v in (("fl", definition.fl), ("fd", definition.fd), ("xt", definition.xt))
            if v is not None
        }
        merged_fluid = {**vendor_defaults, **req.base_fluid_data}
        analysis = size_multicase(
            service=service,
            cases=cases,
            base_fluid_data=merged_fluid,
            valve_series=list(definition.sizes),
            flow_characteristic=characteristic,
            rangeability=definition.rangeability,
            pipe_inlet_mm=req.pipe_inlet_diameter_mm,
            pipe_outlet_mm=req.pipe_outlet_diameter_mm,
        )
        return _json_safe(asdict(analysis))
    except Exception as exc:
        _handle_endpoint_error(exc, "Multi-case sizing")


class Flow2DRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    d1_mm: float = Field(50.0, gt=0, le=5000.0, allow_inf_nan=False)
    d2_mm: float = Field(50.0, gt=0, le=5000.0, allow_inf_nan=False)
    dn_mm: float = Field(50.0, gt=0, le=2000.0, allow_inf_nan=False)
    p1_bar: float = Field(8.0, gt=0, allow_inf_nan=False)
    p2_bar: float = Field(5.0, ge=0, allow_inf_nan=False)
    pv_bar: float = Field(0.023, ge=0, allow_inf_nan=False)
    density_kg_m3: float = Field(998.0, gt=0, allow_inf_nan=False)
    flow_rate_m3_h: float = Field(25.0, ge=0, allow_inf_nan=False)
    opening_pct: float = Field(70.0, ge=0, le=100.0, allow_inf_nan=False)
    fl: float = Field(0.90, gt=0, le=1.0, allow_inf_nan=False)
    is_choked: bool = False
    fluid_type: Literal["liquid", "gas", "steam"] = "liquid"
    viscosity_pa_s: float = Field(0.001, gt=0, allow_inf_nan=False)
    sonic_velocity_m_s: float = Field(1480.0, gt=0, allow_inf_nan=False)
    nx: int = Field(140, ge=20, le=300)
    ny: int = Field(50, ge=10, le=120)
    valve_type: Literal["globe", "butterfly", "ball", "angle_cage", "vport", "eccentric", "angle"] = "globe"


@app.post("/api/flow-simulation-2d")
def get_flow_simulation_2d(req: Flow2DRequest) -> dict[str, Any]:
    try:
        sim = simulate_flow_2d(
            d1_mm=req.d1_mm,
            d2_mm=req.d2_mm,
            dn_mm=req.dn_mm,
            p1_bar=req.p1_bar,
            p2_bar=req.p2_bar,
            pv_bar=req.pv_bar,
            density_kg_m3=req.density_kg_m3,
            flow_rate_m3_h=req.flow_rate_m3_h,
            opening_pct=req.opening_pct,
            fl=req.fl,
            is_choked=req.is_choked,
            fluid_type=req.fluid_type,
            viscosity_pa_s=req.viscosity_pa_s,
            sonic_velocity_m_s=req.sonic_velocity_m_s,
            nx=req.nx,
            ny=req.ny,
            valve_type=req.valve_type,
        )
        return _json_safe(asdict(sim))
    except Exception as exc:
        _handle_endpoint_error(exc, "2D flow simulation")


@app.get("/", include_in_schema=False)
def _serve_index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/index.html", include_in_schema=False)
def _serve_index_html() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/app.js", include_in_schema=False)
def _serve_app_js() -> FileResponse:
    return FileResponse(WEB_DIR / "app.js", media_type="text/javascript")


@app.get("/flow_2d_viewer.js", include_in_schema=False)
def _serve_flow_2d_viewer_js() -> FileResponse:
    return FileResponse(WEB_DIR / "flow_2d_viewer.js", media_type="text/javascript")


@app.get("/valve_3d_fx.js", include_in_schema=False)
def _serve_valve_3d_fx_js() -> FileResponse:
    return FileResponse(WEB_DIR / "valve_3d_fx.js", media_type="text/javascript")


@app.get("/styles.css", include_in_schema=False)
def _serve_styles() -> FileResponse:
    return FileResponse(WEB_DIR / "styles.css", media_type="text/css")


@app.get("/manifest.json", include_in_schema=False)
def _serve_manifest() -> FileResponse:
    return FileResponse(WEB_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def _serve_sw() -> FileResponse:
    return FileResponse(WEB_DIR / "sw.js", media_type="text/javascript")


vendor_dir = WEB_DIR / "vendor"
if vendor_dir.is_dir():
    app.mount("/vendor", StaticFiles(directory=str(vendor_dir)), name="vendor")

# Changelog

Sürüm bazlı what's new ve release notları için `docs/releases/` dizinine bakın.

## [3.9.0] - 2026-12-20

### Added
- **3D Valve Viewer Cutaway/X-Ray, Internal Trim & Live 3D Flow (`webapp/valve_3d_fx.js`, `webapp/app.js`, `webapp/index.html`, `webapp/styles.css`, `webapp/sw.js`, `api.py`)**: Added `Kesit` (default front-half clipping plane exposing internal flow and trim), `Şeffaf` (translucent glass-metal casing), and `Katı` body view modes, an `Akış` toggle, and a camera reset (`↺`) control on `#card-valve-3d` with Light/Dark theme and `390x844` mobile responsiveness. Added procedural moving internal trim (`buildInternalTrimGroup`) across all 4 valve styles (`globe`, `butterfly`, `ball`, `angle_cage`), 7 velocity-colored `TubeGeometry` streamlines + 140 animated `InstancedMesh` particles (`buildValveFlow3D` / `stepValveFlow3D`) modulated by opening `%` and `classifyFlowRegime()` status (pausing cleanly when hidden/off-screen/`prefers-reduced-motion`), `42°` creased CAD normals, synthetic offline `PMREMGenerator` studio reflections, part-differentiated PBR materials, `ACESFilmicToneMapping`, `/valve_3d_fx.js` route, and `Service Worker cvs-static-v14`.
- **Plotly 3D Valve Model Upgrade (`valve_3d.py`, `app_web.py`)**: Extended `build_valve_figure()` with backward-compatible keyword-only `view_mode` (`cutaway` / `xray` / `solid`), `opening_pct` trim kinematics, `show_flow` 3D streamlines, and upgraded metallic lighting; added `Vana Tipi`, `Görünüm Modu`, and `İç Akış Çizgileri` controls to Streamlit `tab_model`.
- **Verification**: Expanded test suite to 807 passing pytest tests (94.67% total coverage, `valve_3d.py` 98%), 9/9 Node unit tests (`webapp/test_valve_3d_fx.mjs` + `webapp/test_units_js.mjs`), `ruff check .` & `mypy` clean across 61 files, and live Chromium WebGL verification on both FastAPI/Three.js (`#card-valve-3d`) and Streamlit/Plotly (`tab_model`) UIs.

## [3.8.0] - 2026-12-19

### Added
- **Lamb–Oseen Divergence-Free Vortices (`flow_2d_model.py`, `webapp/flow_2d_viewer.js`)**: Added `Flow2DGeometry.vortex_cores` and `_compute_vortex_cores()` generating CCW leeward eddies behind Globe plugs and Ball V-port segments, counter-rotating twin Kármán eddies behind Butterfly disks, main-bore suppression for `angle_cage`, and diffuser corner separation eddies when $r_2 > 1.22 \, r_{\text{dn}}$. Visualized with closed elliptical loops, directional spin arrowheads (`drawVortices`), and orbiting wake particles (`wakeTicks`) that naturally entrain downstream.
- **Live Opening (%) Preview Scrubber (`webapp/index.html`, `webapp/app.js`)**: Added `#flow2d-opening` (`5%–100%`), `#flow2d-opening-val`, and `#flow2d-opening-reset` synchronizing both the 2D CFD cutaway and 3D valve mesh cleanly without mutating main sizing inputs.
- **Live Radial Velocity Profile $u(r)$ (`#flow2d-radial`)**: Docked beside `#flow2d-profile` inside `.flow2d-charts-row`, displaying forward jet (`u > 0`, cyan) and reverse vortex recirculation (`u < 0`, violet) at `VC` by default or at any hovered axial cross-section.
- **Supersonic Choked Gas/Steam Shock Diamonds (`flow_2d_model.py`, `webapp/flow_2d_viewer.js`)**: Added `Flow2DGeometry.shock_nodes`, `_compute_shock_nodes()`, Prandtl–Pack standing-wave speed/pressure modulation, golden oblique shock-diamond crisscrosses (`drawShockDiamonds`), and `#flow2d-chip-shock` legend badge. Raised browser 2D CFD resolution to `180×64` (`Service Worker cvs-static-v13`).

### Fixed
- **$C^1$-Continuous Flange Flow & End-to-End Particle Traversal**: Replaced piecewise discontinuous flange equations in `_point_physics()` with unified $C^1$-smooth axial pressure recovery, analytical `_pipe_radius_and_slope()`, asymmetric vena contracta velocity envelope, smoothed Mach & cavitation colormaps, RK2 obstacle-hugging particle/streamline steering (`nearestFluidY`, `advanceAlongFlow`) from `x_inlet_mm` to `x_outlet_mm`, and clean narrow-DN `"Şok Elmasları (M > 1)"` / `"Sit"`–`"VC"` label placement.
- **Verification**: Expanded test suite to 805 passing pytest tests (94.76% coverage, `flow_2d_model.py` at 100%), 2/2 JS unit tests, ESM parse check, `ruff check .` & `mypy` clean, and live Chromium verification.

## [3.7.0] - 2026-12-19

### Added
- **Upgraded 2D CFD Axial Cross-Section (`flow_2d_model.py`, `webapp/flow_2d_viewer.js`, `webapp/index.html`, `webapp/styles.css`)**: Added calibrated gradient colorbar (`velocity` in m/s, `pressure` in bar(a) with liquid $P_v$ marker, `mach` index), synchronized axial static pressure $P(x)$ and peak velocity $|V|(x)$ profile plot (`#flow2d-profile`) with `Sit`/`VC` markers and flashing/cavitation shading, dual-canvas synchronized crosshair & HUD, CAD cutaway pipe walls with 45° hatch, flange collars, valve stem, perforated cage ports (`angle_cage`), inlet chevrons, RK2 midpoint streamlines, velocity vector overlay, 5-point comet particle trails, cavitation micro-bubbles, play/pause toggle, composite PNG export, and formatted `Mach_max` / `Re₁` badges (`pv_bar` and `fluid_type` in `Flow2DSummary`).
- **Distinct 3D Valve Body Geometries (`valve_3d.py`)**: Preserved the 8-part `"globe"` contract while adding dedicated 3D meshes and flow direction arrows for `"butterfly"`, `"ball"`, and `"angle_cage"` (with alias normalization, `dn_mm` scaling, `mountedMeshKey` caching, and `webglcontextrestored` handling in `webapp/app.js`).

### Fixed
- **3-Phase Deep Audit Remediation**:
  - **2D Flow & Thermodynamics (`flow_2d_model.py`, `joule_thomson.py`, `fluid_properties.py`)**: Fixed inverted `globe`/`angle_cage` plug kinematics, compressible gas/steam choked $P_{vc}$ floor and sonic speed clamps, contraction coefficient correlation, smooth `ball` outlet profile recovery, `Ammonia`/`NH3` J-T lookup & strict pure-H₂/He fallback regex, supercritical CO₂ gas phase check, liquid preset phase diagnostics, `_wilson_k_values` low-temperature guard, and Amagat liquid mixture density fallback.
  - **Sizing, Safety, Material & Reporting (`valve_sizing.py`, `two_phase.py`, `multi_case.py`, `actuator_sizing.py`, `valve_selection.py`, `packing_emissions.py`, `trim_guidance.py`, `datasheet_isa20.py`, `reporting.py`)**: Stored `Pv`/`Pc` in `size_liquid_valve`, guarded `FL <= 1.0` / `Fd <= 1.0` and `z_out` before `c_out` in gas/steam, aligned `cavitation_severity` (`sigma <= 1.0`), sized `design_split_range_valves` by `required_cv`, clamped negative actuator thrusts, updated `derated_mawp_bar` high-temp limits (`WCB`/`WC6`), narrowed `sour` matching, raised multi-stage trim cap to 12 stages, normalized ISA-20 `service_type`, and completed 4-point curve tables + lazy `FPDF` import in `reporting.py`.
  - **API, Launcher, Project I/O & UIs (`api.py`, `app_web_launcher.py`, `project_io.py`, `app_desktop.py`, `app_web.py`, `webapp/`)**: Migrated API size/security middleware to pure ASGI, wired `rangeability` and catalog defaults across endpoints, hardened recursive `NaN`/`Inf` rejection in `project_io.py`, hardened launcher stream/port/proxy handling, wired Desktop margin/characteristic traces, fixed Streamlit installed curve / `asdict` caching & removed external fonts, fixed Webapp light-theme contrast, ARIA roles, Service Worker `cvs-static-v9`, pill label collisions, `"Y: Bağıl Debi"` clipping, and `390x844` mobile layout (`0px` horizontal overflow verified in live browser).
- **Verification**: Expanded test suite to 802 passing pytest tests (94.71% total coverage, `flow_2d_model.py` at 100%), 2/2 JS unit tests, 52/52 industrial scenarios, 12/12 IEC benchmarks, `ruff check .` & `mypy` clean, and live Chromium UI/3D/2D verification.

## [3.6.0] - 2026-12-07

### Added
- **Manufacturer-Verified Vendor Catalog (`vendor_catalog.py`)**: Cross-checked and updated published $C_v$, $F_L$, $x_T$, and series names against official technical bulletins for Masoneilan (Camflex II 35002 & 21000), SAMSON (Type 3241 T 8012/T 8015), ARCA (ECOTROL 8C/6N), Flowserve Valtek (Mark One), Valmet/Neles (G-Series, R-Series, Neldisc), Fisher (8560/8580 CL150), and WuZhong (HCB/CV3000). Added DN15/DN20 small sizes, `default_characteristic`, `rangeability`, geometric $(DN/DN_{\text{last}})^2$ DN250–DN1000 scaling (fixing missing DN250/DN300 on rotary series), and `"USA / Global"` / `"Europe / Global"` region filtering.

### Fixed
- **Engineering & Safety Calculations**: Fixed ISA-20 PSV relief capacity key mismatch in `datasheet_isa20.py` & `safety_piping.py` (preventing 3×–4× under-sizing for H₂/steam), API 14E outlet density ($\rho_2$) & two-phase flashing velocity checks, `size_steam_valve` subcooled/supercritical guards & `fp > 0` validation, integrated Clausius-Clapeyron `flash_fraction` + $T_2$ vapor density, isolated CoolProp viscosity fallback & cache copy isolation in `fluid_properties.py`, ASME B16.34 material-specific MAWP & WCB MDMT/high-temp warnings + ANSI/FCI 70-2 Class VI bubble rates, J-T H₂ sign & `t2_k > 1 K` floor, `expansion_loop_length` `pipe_outer_diameter_mm`, actuator seat load / safety factor / DN-scaled stem, real-gas speed of sound ($Z$) & outlet volume scaling, Schedule 40 wall thickness in `valve_noise.py`, and split-range `[0, 100]` opening clamping.
- **3D Visualization, 2D CFD & API/IO**: Fixed `_sphere()` outward triangulation & 64 degenerate pole triangles and `_cylinder()` end-cap normals in `valve_3d.py`; raised `/api/valve-mesh` limit to DN1000 with lightweight `build_valve_parts()`; rejected nested `NaN`/`Infinity` in `project_io.py`; tightened FastAPI report/flow validation (400 instead of 500); applied `design_margin_pct` and `multi_cell` wrapping in `reporting.py` PDFs.
- **Web, Desktop & Streamlit UIs**: Fixed `NaN kN` actuator thrust badge, `fail_safe_recommended`, liquid flashing vs gas/steam choked cavitation display, `#diag-jt` wiring, `packing_emissions` output, project JSON `Pv`/`Pc` unit conversion, `AbortController` + debounce, Safari preset filtering, Light Theme contrast & WCAG `:focus-visible`/ARIA, Three.js `BoxGeometry` disposal + `webglcontextlost` guard + Z-axis `0.05–1.0` alignment, and `flow_2d_viewer.js` off-screen `IntersectionObserver` + HiDPI fix. Fixed Desktop `readonly` preservation, project save/load fields, `<Return>` in multiline gas input, and CoolProp debounce; fixed Streamlit gauge pressure `<= 0 bar(g)` bounds, `xT` tooltip, keyboard tooltips, and `_cv_margin_surface` flow scaling.
- **Verification**: Expanded test suite to 796 passing pytest tests + 2 JS unit tests (`ruff check .` clean).

## [3.5.4] - 2026-12-02

### Added
- **Standards-Compliant Gas EOS Models**: Added `Peng-Robinson (PR)` and `Soave-Redlich-Kwong (SRK)` cubic EOS backends alongside `HEOS (ISO 20765-2 / GERG-2008)`, cascading `auto` (`HEOS → PR → SRK → Ideal`), and `ideal` across `fluid_properties.py`, FastAPI (`api.py`), browser (`webapp/`), desktop (`app_desktop.py`), and Streamlit (`app_web.py`). Resolves real-gas sizing for high-H₂ blends (`H2-NG %50`), `Syngas`, and `H2-CO2` via `PR`/`SRK`.
- **Composition-Aware Ideal Gas Fallback**: Replaced hardcoded `k=1.4`, `Cp=1000` with molar-weighted ideal-gas `Cp`/`Cv`/`k` from component heat capacities (`Argon ~1.67`, `Propane ~1.13`, `Chlorine ~1.32`).

### Fixed
- **Joule-Thomson & Saturation Propagation**: Propagated `gas_model` to `get_gas_saturation_info()`, `evaluate_gas_phase_state()`, `calc_joule_thomson_drop()`, and `_evaluate_two_phase_gas()`.
- **Cryogenic VLE Density & Unified Default**: Lowered `flash_multicomponent_mixture()` fallback liquid density floor from `350` to `50 kg/m³` (preserving cryogenic liquid H₂ density) and aligned default UI `gas_model` with API `"auto"`.
- **Verification**: Expanded test suite to 788 passing tests with live browser verification.

## [3.5.3] - 2026-12-02

### Fixed
- **Engineering & Thermodynamic Accuracy**: Aligned `two_phase.cavitation_severity()` thresholds with ISA-RP75.23, added `P2 <= Pv` flashing detection in `trim_guidance.evaluate_cavitation_severity()`, removed 1000× `thermo.Chemical.Cp` unit inflation, fixed mass-to-mole conversion & dominant component selection in `get_gas_saturation_info()`, fixed `size_steam_valve` `fp` scaling & saturation/subcooled handling, fixed `select_actuator` safety margin (`min(open, close)`) & `DA-350` 80 mm stroke, and fixed `multi_case` intermediate overflow checks.
- **Core & API Boundary Security**: Added `math.isfinite` & `P1/P2 > 0` guards in `valve_sizing.py`, streaming 1 MB chunked-body limit & 512 KB project-import size cap in `api.py`, `NaN`/`Inf` rejection on `/api/catalog-matches` and report/multi-case schemas, spreadsheet formula-injection escaping in `datasheet_isa20.py`, and fixed `mypy` errors.
- **Browser Web UI (`webapp/`)**: Fixed `_toBarA` unit key casing (`kPa_a`, `MPa_a`, `atm_a`), ΔP badge & Steam phase updates on unit change, flashing badge pressure conversion, gas/steam volumetric flow for 2D CFD, ISA-20 `service_type` & `fluid_name`, multi-case flow conversion, project export/import schema & `dataset.previous`, sticky results bar visibility, CSP inline-style compliance, and idle 2D `requestAnimationFrame` pausing.
- **Desktop & Streamlit Consistency**: Synced `vendor_key` coefficients (`FL`/`Fd`/`xT`) and wet-steam rejection in `app_desktop.py`; fixed Streamlit 3D margin scale (`margin_val * 100`), liquid-only 3D surface, and unknown `vendor_key` fallback in `app_web.py`; deduplicated shared helpers across `vendor_catalog.py`, `reporting.py`, and `api.py`.
- **Tests & CI**: Expanded test suite to 786 passing tests (94.20% coverage), deduplicated 64 double-run verification scenarios, added `webapp/test_units_js.mjs` (`node --test`), and fixed `pyproject.toml` packaging metadata.

## [3.5.2] - 2026-10-26

### Added
- **Multicomponent Hydrocarbon Peng-Robinson VLE Flash**: Added `FlashResult` and `flash_multicomponent_mixture()` in `fluid_properties.py` using Wilson K-values initial estimation and Rachford-Rice equation solver. Provides accurate vapor fraction $\beta$, phase split, and liquid condensate density (e.g. cryogenic natural gas condensation producing LNG at ~423 kg/m³).
- **Interactive Engineering Parameter Info Modal**: Added native `<dialog id="info-modal">` in `webapp/index.html` accessible from intermediate values table buttons and column headers, detailing definitions, standard symbols, engineering formulas, and physical interpretation.
- **Single-Row Process Conditions Grid**: Arranged Operating & Process Conditions (Flow, Temperature, P1, ΔP Badge, P2) in a unified horizontal single row on desktop screens.
- **Explicit Pipe Internal Diameter Labels**: Clarified pipe inputs to "Hat giriş iç çapı D1 [mm]" and "Hat çıkış iç çapı D2 [mm]".
- **E2E & Flash Test Suite**: Added `test_e2e_webapp.py`, `test_multicomponent_flash.py`, and `test_phase_transformation.py` bringing the test suite to 765 passing tests.

### Fixed
- **Dynamic Evaluation Stutter & Two-Phase API Stability**: Handled condensing gas streams and near-vapor-pressure liquids in `api.py` without throwing HTTP 400/500 errors or stalling UI calculations.

## [3.5.1] - 2026-10-26

### Fixed
- **Gas & Steam Sizing Engine (IEC 60534-2-1)**: Fixed double division by inlet pressure $P_1$ in `size_gas_valve` and `size_steam_valve`. Previously, actual inlet volume was passed to `size_control_valve_g` which already divides by $P_1$ (via $N_9 \cdot P_1$), underestimating required $Cv$ by ~12.7x at 10.9 bar. Standard normal volumetric flow $Q_N$ ($273.15\text{ K}, 1\text{ atm}$) is now passed directly, matching industrial benchmarks and IEC Example 3 with $< 1.6\%$ tolerance.
- **Piping Reducer Iteration Fallback**: Added robust unreduced sizing fallback when $\Delta P$ is exceptionally low ($0.001\text{ bar}$) or valve-to-pipe expansion causes non-physical piping pressure losses, preventing `math domain error` during candidate iteration.
- **Windows Web Launcher Stability**: Sanitized `sys.stdout` and `sys.stderr` when running under GUI/windowed mode on Windows (preventing `AttributeError: 'NoneType' object has no attribute 'isatty'` during Uvicorn logging initialization).
- **Scenario Verification Suite**: Updated `test_benchmark_iec.py` and `verify_scenarios.py` to use standard volumetric flow $Q_N$ and IEC Eq. 6a direct steam mass formulation (12/12 scenarios PASS, 52/52 industrial scenarios PASS).

## [3.5.0] - 2026-10-25

### Added
- Extended valve catalogs up to 40" (DN1000) across general catalog and default series (10", 12", 14", 16", 18", 20", 24", 28", 32", 36", 40").
- 2D CFD axial flow cross-section with real proportional pipe-to-valve diameter scaling ($D_1$, $DN$, $D_2$) and smooth turbulent gradient transitions for recirculation vortices and diffusers.
- Labeled axes on Installed Characteristic Surface (X: Vana Açıklığı %, Y: Basınç Düşüş Oranı $\Delta P/P_1$, Z: Bağıl Debi $Q/Q_{max}$).
- 11 iterative UI/UX usability enhancements across the Web UI:
  - Live $\Delta P$ badge with reverse pressure warning ($P_1 \le P_2$).
  - One-click "Boruyu Vanaya Eşitle (DN)" button.
  - Live pipe-to-valve ratio & velocity multiplier pill ($D_1/DN$, $D_2/DN$).
  - Fluid preset category chips (Su, Hidrokarbon, Kimyasal, Kriyojenik, Doğal Gaz).
  - Controllability zone safety band with live needle pin (<20% cavitation risk, 20-80% ideal band, >90% saturation).
  - Inline smart validation and flashing warnings ($P_2 \le P_v$).
  - One-click "Özeti Panoya Kopyala" (markdown engineering summary clipboard copy).
  - Sticky mini results bar on scroll with quick jump navigation anchors.
  - Color-coded metric cards health styling (ok, warn, danger).
  - Enhanced 2D CFD interactive inspector HUD with flow zone tags.
  - Keyboard shortcut hints (`[1]`, `[2]`, `[3]`, `[Ctrl+↵]`) and bumped service worker static cache (`cvs-static-v6`).

### Changed
- PyInstaller spec `app_web.spec` includes `flow_2d_model` in hiddenimports.
- Sizing engine iteration loops handle large valves up to DN1000 smoothly.

## [3.4.0]

### Added
- Web UI standalone packaging: PyInstaller spec (`app_web.spec`), Inno Setup installer (`installer_web.iss`), and launcher (`app_web_launcher.py`) producing `ControlValveSizing_Web_Setup_<ver>.exe`, portable `.zip`, and macOS Apple Silicon `ControlValveSizing_Web_macos_arm64_<ver>.dmg`.
- Global vendor catalog expansion: Masoneilan (21000, 41005, Camflex II), Flowserve (Valtek Mark One, MaxFlo 4), IMI CCI / Bopp & Reuther, WZI, and Azbil.
- Parallel split-range dual-valve sizing engine for wide turndown services ($R_{Cv} > 50:1$).
- GitHub Actions CI/CD release workflow builds and publishes exclusively the Web UI standalone packages (macOS Apple Silicon .dmg, Windows Setup .exe, and portable .zip), sunsetting legacy desktop artifact publishing.

### Changed
- Steam sizing directly adopts IEC 60534-2-1 Eq. 6a with coefficient $N_6 = 27.3$.
- Pipeline reducer fitting factor $\Delta P_{max}$ correction aligned with IEC standards.
- High-recovery rotary valve cavitation scaling verified for pressure recovery factor $F_L$.

## [3.3.4]

### Added
- Windows installer (`installer.iss`, Inno Setup): per-user install, Start Menu/Desktop shortcuts, versioned `ControlValveSizing_Setup_<version>.exe`.
- macOS DMG now contains an `/Applications` shortcut; DMG/volume names and app `Info.plist` version come from the release tag.
- Web Docker image published to GHCR with version + `latest` tags, non-root runtime, and a `/api/health` healthcheck.
- Release workflow validates `vX.Y.Z` against `valve_sizing.__version__` and builds Windows setup/zip, macOS DMG, and the Docker image in parallel.
- Service tabs (desktop `ttk.Notebook`, web segmented buttons) stay in sync with the opening slider; centralized unit converter in desktop dialog/web sidebar.
- Tests for version metadata consistency and versioned release artifact names.

### Changed
- All release artifact filenames include the version; `version_info.txt` is generated from `valve_sizing.__version__` instead of being hardcoded.
- Desktop PyInstaller spec reads `CVS_VERSION` (falling back to `valve_sizing.__version__`) for Windows/macOS metadata.
- README and release notes document the new installers, Docker image, and GHCR visibility step.

### Fixed
- Release job now declares the `prepare` dependency explicitly so the version output is available when composing the release body.

## [3.3.3]

### Fixed
- Windows desktop build: bundle CoolProp 8.x `coolprop.libs` MSVC runtime DLLs and add them to the DLL search path, fixing `ImportError: DLL load failed while importing CoolProp`; add the missing `fpdf2` build dependency so the PDF report module loads.
- Release CI: verify the bundled `CoolProp.pyd` + `coolprop.libs` DLLs and run a headless `--self-test` on the frozen Windows exe before publishing.
- macOS app version: `CFBundleShortVersionString`/`CFBundleVersion` were stale at 3.3.1 in the previously shipped `.dmg`; rebuilt `.app` and `.dmg` now report **3.3.3** (`Info.plist` verified).
- Desktop tooltips: `ToolTip` class bound to non-existent `self.on_enter`/`self.on_leave` methods, which would raise `AttributeError` on widget construction; renamed to `_on_enter`/`_on_leave` so tooltips work on every input field.
- `valve_sizing.__version__` and `PROJECT_INDEX.json` version synced to 3.3.3.

### Added
- Desktop tooltips: `ToolTip` class and `tooltip_label()` helper; every Liquid/Gas/Steam input and sidebar option now has an explanatory hover tooltip.
- PDF "Key Highlights" strip: color-coded boxes for predicted noise (green ≤85 dBA, red above), actuator thrust margin (green/red by stroke adequacy), opening % (green in 20–85%) and choked-flow status.
- PDF working-point table: inherent characteristic curve values at 25/50/75/100% openings (Cv and Kv), complementing the curve chart.
- PDF report export: `build_pdf_report()` in `reporting.py` (fpdf2, Turkish glyph sanitization for core fonts) exposed as a web download button and a desktop `Dosya → Hesaplama Raporu Kaydet (PDF)` menu item.
- PDF characteristic curve: inherent valve characteristic drawn with fpdf2 primitives (no extra dependency), with required-Cv reference line and operating-point marker; `flow_characteristic` is now stored in all sizing results.
- UI reset to defaults: web sidebar button and desktop action-bar button (`Esc` in desktop); clears inputs, results and history.
- Desktop keyboard shortcuts: `Enter` = Hesapla, `Esc` = Varsayılana Sıfırla.
- Web UI 3D visualization: interactive installed-characteristic surface (opening % vs valve authority PR vs installed flow Q/Qmax) rendered with plotly, including the current operating-point marker; illustrates characteristic distortion per IEC 60534-8-4.
- Web UI 3D operating envelope: Min/Normal/Max operating points plotted in 3D (flow vs ΔP vs opening %) for the recommended valve in the multi-case analysis, colored by opening.
- Project JSON validation: required numeric fields must be finite numbers and unit selector keys are validated against the supported unit maps, so corrupt or hand-edited project files cannot break widget state on load.

### Assets
- `ControlValveSizing_windows_x86_64.zip` (~73.6 MB)
- `ControlValveSizing_macos_arm64_3.3.3.dmg` (~143 MB)

## [Unreleased]

### Fixed

### Added
- 52 industrial benchmark verification scenarios (`verify_50_scenarios.py` + `test_50_scenarios.py`): 52 real-world scenarios across 5 key sectors (Power & Steam, Upstream/Midstream Oil & Gas, Petrochem & Refining, Clean Energy & Cryogenics, Chemical & Heavy Industry) with 100% pass rate
- Multi-case operating envelope sizing (`multi_case.py` + `test_multi_case.py`) per IEC 60534: Min / Normal / Max operational cases, rangeability check, travel % analysis, and operating envelope summary
- Joule-Thomson isenthalpic expansion and hydrate risk evaluation (`joule_thomson.py` + `test_joule_thomson.py`): downstream temperature T2, Towler-Mokhatab (2005) hydrate equilibrium curves, minimum preheater temperature
- Valve stem packing and fugitive emissions selection (`packing_emissions.py`): ISO 15848-1 Class AH/BH, API 641, TA-Luft (VDI 2440), Live-loaded PTFE chevron, die-formed graphite, and Bellows Seal for toxic/lethal media
- Piping safety and downstream PSV relief load sizing (`safety_piping.py` + `test_safety_piping.py`): API RP 14E erosional velocity limits and API 520 / ISA-75.01 control valve wide-open failure discharge capacity
- ISA Form 20 (ISA-S20.50) control valve specification datasheet generator (`datasheet_isa20.py`): procurement-ready technical datasheets in Markdown and HTML format
- Acoustic mitigation options (`valve_noise.py`): Whisper trim (-18 dBA), acoustic insulation jacket (-10 dBA), diffuser plate (-14 dBA), and Acoustic-Induced Vibration (AIV > 110 dBA) fatigue alerts
- Advanced bonnet and metallurgy selection (`valve_selection.py`): Cryogenic extended bonnet (-196 °C / -46 °C), radiation finned, high-temperature bonnets; NACE MR0175, API 941 Nelson curves (Cr-Mo WC6/WC9), Duplex 2205, Monel 400
- Dual UI integration (`app_desktop.py` & `app_web.py`): new panels and dialogs for acoustic mitigation, piping safety checks, multi-case expanders, and ISA-20 datasheet export

## [3.2.0] — 2026-08-20

### Added
- Calculation verification suite (`verify_scenarios.py` + `test_scenario_verification.py`): 12 independent scenarios cross-check the sizing engine against analytic IEC/ISA formulas, the `fluids` library and CoolProp densities
  - Liquid: subcritical, choked, flashing (HEM self-consistency), velocity/erosion
  - Gas: IEC published CO2 example, analytic choked air, H2-NG %20 CoolProp blend
  - Steam: superheated 12→8 bar(a), near-saturated 6→3 bar(a)
  - Cross-checks: SI↔US unit equivalence, 15% design margin, Fisher vendor catalog selection
  - `python verify_scenarios.py` prints a console report and exits non-zero on failure

## [3.1.0] — 2026-08-18

### Added
- Sector-standard unit selectors for temperature, pressure and flow in web (Streamlit) and desktop (Tkinter) UIs:
  - Temperature: °C, °F, K
  - Pressure: bar(a)/bar(g), psi(a)/psi(g), kPa(a), MPa(a), atm(a) — gauge values converted with 1.01325 bar atmosphere
  - Liquid flow: m³/h, US gpm, L/min, m³/d, US bbl/d, kg/h
  - Gas flow: Nm³/h, Sm³/h, scfh, MMSCFD, m³/h (actual), kg/h
  - Steam flow: kg/h, t/h, lb/h, kg/s
- Live calculation: web app recomputes on every input/unit change (buttons removed); desktop app recomputes on unit change, flow/pressure/temperature edits, and project load
- Unit conversion helpers in `units.py`: `temperature_to_c/from_c`, `pressure_to_bar_a/from_bar_a`, `liquid_flow_*`, `gas_flow_*`, `steam_flow_*` with unit maps (`TEMPERATURE_UNITS`, `PRESSURE_UNITS`, `LIQUID_FLOW_UNITS`, `GAS_FLOW_UNITS`, `STEAM_FLOW_UNITS`)
- Project save/load now persists selected units (web + desktop)
- 36 new tests (unit converters round-trips, US/imperial unit parity checks, AppTest live-recalc with gpm/scfh)

### Changed
- `render_liquid_section` / `render_gas_section` / `render_steam_section` now convert inputs to engine units and render results live
- `app_desktop._calculate` accepts `show_errors` (live recalcs are silent); `_calc_liquid/_calc_gas/_calc_steam` convert inputs from selected units

## [3.0.0] — 2026-08-18

### Added
- IEC/ISA benchmark test suite (`test_benchmark_iec.py`) with verified reference results
- Aerodynamic noise (IEC 60534-8-4) and actuator sizing outputs shown in UI + report
- Opening / design margin: `design_margin_pct`, `flow_characteristic` (linear/eq-pct), rangeability check, `opening_percent`, `cv_ratio`, `rangeability_min_cv`
- Flashing / two-phase Cv estimation (`two_phase.py`, HEM) — `flashing_cv_estimate`, `vapor_density_ideal_gas`
- `LiquidSizingInput` fields: `temperature_c`, `specific_heat_j_kgk`, `latent_heat_j_kg`, `molecular_weight`
- Valve specification guidance (`valve_selection.py`): ANSI pressure class, leakage class (I-VI), fail-safe direction, `valve_spec` in results
- Trim guidance (`trim_guidance.py`): rule-based `recommend_trim` for flashing/cavitation/noise/multi-stage/low-opening/high-temperature
- Velocity & erosion checks: pipe velocity, Mach number, API 14E erosion velocity for all three services
- Energy gas presets in `config.py`: H2-NG blends (%5/%10/%20/%50), Sentez Gazi (Syngas), Hidrojen zengin (H2-CO2)
- Thermal expansion web UI section (pipe material/length/ΔT → expansion, thermal stress, loop length)
- Streamlit gas preset selector that loads preset compositions into the data editor
- Project schema versioning + migration/validation in `project_io.py` (`schema_version`, required keys, newer-schema rejection)
- Packaging metadata in `pyproject.toml` (`[project]`, console scripts, py-modules)
- Desktop gas calculation now exception-based: sizing run raises a graceful dialog instead of silently using defaults

### Changed
- FLP/xTP consistency: `fl_effective`, `x_choked_effective` aligned with IEC
- Liquid warnings restructured to a list (regime no longer overwrites velocity/flashing warnings)
- `validate_project_payload` / `load_project_json` now enforce schema version and per-service required keys

### Fixed
- Streamlit preset bug: selecting a gas preset now loads its composition (editor key is preset-scoped)
- Desktop gas path silently using fallback defaults on CoolProp failure during sizing

### Removed
- `select_valve_size` (superseded by `_size_iteration`)

## [2.0.0] — 2026-05-18

### Added
- `SizingResult` frozen dataclass with `__getitem__` backward compatibility
- Steam sizing IEC alignment via CoolProp density + `size_control_valve_g` candidate loop
- `_size_iteration()` shared candidate-valve loop helper
- `get_pure_fluid_state` LRU cache (maxsize=256)
- `.opencode/` skills: `cv-sizing`, `cv-fluid`, `cv-vendor`, `cv-qa`
- `.opencode/` agents: `cv-reviewer`, `cv-engineer`, `cv-documenter`
- `AGENTS.md` project context file
- `Dockerfile` for Streamlit deployment
- `.pre-commit-config.yaml` with ruff + whitespace hooks
- Coverage threshold (80%) in `pyproject.toml`
- 11 new edge-case tests (steam choked/overflow, liquid regimes, gas overflow, fluid errors, CoolProp fallback)

### Changed
- `SteamSizingInput` now includes `fl`, `fd`, `pipe_inlet_diameter_mm`, `pipe_outlet_diameter_mm`
- `app_desktop._calculate` refactored to dispatch pattern (`_calc_liquid`, `_calc_gas`, `_calc_steam`)
- `pyproject.toml` line length: 120 → 150
- `reporting.py` `build_report` signature: `dict` → `SizingResult`
- `app_web.py` `render_result` signature: `dict` → `SizingResult`

### Fixed
- `valve_sizing.py` zero-diameter bug (`value if value else fallback` → `value if value is not None else fallback`)
- Gas sizing `NameError` for undefined variables (`mw`, `flow_nm3h`, etc.)
- Steam sizing `NameError` for undefined variables (`mw`, `y`, etc.)
- `app_desktop.py` missing `critical_pressure_bar_a` and `viscosity_pa_s` in `LiquidSizingInput`
- `app_desktop.py` missing `specific_heat_ratio` and `viscosity_pa_s` in `GasSizingInput`

### Removed
- Duplicate `GAS_PRESETS` from `app_desktop.py` and `app_web.py` (centralized in `config.py`)
- `test_z_implementation.py` standalone script (converted to pytest tests)

## [1.1.0] — 2026-07-01

### Fixed
- Project save/load: service name made case-insensitive — desktop (`"liquid"`) and web (`"Liquid"`) projects now load interchangeably
- `get_pure_fluid_state` LRU cache added (256) — CoolProp calls no longer repeated
- Cavitation index aligned with IEC 60534-8-4 (`sigma = (P1-Pv)/(P1-P2)`, single formula)
- Steam warning: CoolProp fallback warning no longer suppressed on overflow, merged instead
- Gas mixture fallback: removed fake loop that always returned `k_avg = 1.4`
- Ideal gas viscosity: constant `1.5e-5` → temperature-corrected `mu_ref * sqrt(T/300)`
- Flash vapor fraction: crude `DeltaT_sat = DeltaP * 2.0` → Clausius-Clapeyron (`dT/dP = RT^2/Ph_fg`)
- Chemicals error logging: silent swallowing → `logger.debug()`
- Chemicals cache limit: unbounded growth → max 512 entries
- `get_vendor_definition`: bare `KeyError` → `ValueError("Bilinmeyen vendor...")`
- `cavitation_severity`: English → Turkish labels
- `select_valve_size`: `DeprecationWarning` added
- `.dockerignore` added
- `pyproject.toml`: removed invalid `test_app_integration.py` reference

### Added
- Valve noise (IEC 60534-8): `noise_db` field on Liquid/Gas/Steam results; `valve_noise.py` wired into engine
- Actuator sizing: automatic `actuator_thrust_n` after valve selection; `actuator_sizing.py` wired into engine
- Web UI: reference pressure removed, inlet pressure is single source; fluid properties computed at correct pressure

## [1.0.0] — 2026-06-05

- Initial release: liquid/gas sizing with Tkinter + Streamlit UI
- CoolProp HEOS integration for gas mixture properties
- Fisher vendor catalog (4 valve types)
- Project JSON save/load
- Markdown report generation

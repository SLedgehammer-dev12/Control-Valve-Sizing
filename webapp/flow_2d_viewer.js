/**
 * High-Resolution 2D Axial Flow Simulation Viewer for Control Valves & Piping.
 * Renders CAD cutaway geometry, calibrated heatmaps, RK2 streamlines,
 * velocity vectors, tapered particle trails, and a synchronized axial P(x)/|V|(x) profile.
 */

export function createFlow2DViewer(canvasId = "flow2d-canvas", hudId = "flow2d-hud") {
  const canvas = document.getElementById(canvasId);
  const hud = document.getElementById(hudId);
  if (!canvas) return null;

  const ctx = canvas.getContext("2d");
  const offscreenCanvas = document.createElement("canvas");
  const offscreenCtx = offscreenCanvas.getContext("2d");

  const profileCanvas = document.getElementById("flow2d-profile");
  const profileCtx = profileCanvas ? profileCanvas.getContext("2d") : null;
  const radialCanvas = document.getElementById("flow2d-radial");
  const radialCtx = radialCanvas ? radialCanvas.getContext("2d") : null;
  const radialXLabel = document.getElementById("flow2d-radial-x");
  const shockChip = document.getElementById("flow2d-chip-shock");

  const layerSel = document.getElementById("flow2d-layer");
  const partCheck = document.getElementById("flow2d-particles");
  const streamCheck = document.getElementById("flow2d-streamlines");
  const vecCheck = document.getElementById("flow2d-vectors");
  const playBtn = document.getElementById("flow2d-play");
  const pngBtn = document.getElementById("flow2d-export-png");

  const cbTitle = document.getElementById("flow2d-cb-title");
  const cbMin = document.getElementById("flow2d-cb-min");
  const cbMid = document.getElementById("flow2d-cb-mid");
  const cbMax = document.getElementById("flow2d-cb-max");
  const cbBar = document.getElementById("flow2d-cb-bar");
  const cbPvMark = document.getElementById("flow2d-cb-pv-mark");
  const profPvLeg = document.getElementById("flow2d-prof-pv-leg");

  const prefersReducedMotion = typeof window !== "undefined" && Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);

  let simData = null;
  let activeLayer = layerSel?.value || "velocity";
  let showParticles = partCheck ? Boolean(partCheck.checked) : true;
  let showStreamlines = streamCheck ? Boolean(streamCheck.checked) : true;
  let showVectors = vecCheck ? Boolean(vecCheck.checked) : false;
  let isPaused = false;
  let hoverWorldX = null;

  let particles = [];
  let streamlines = [];
  let axialProfile = null;
  let animId = null;
  let lastFrameTs = 0;
  let heatmapDirty = true;
  let heatmapImgData = null;
  let lastW = 0;
  let lastH = 0;
  let cachedDpr = Math.min(window.devicePixelRatio || 1, 2);
  let cachedW = 850;
  let cachedH = 340;
  let profW = 850;
  let profH = 126;
  let radW = 230;
  let radH = 126;

  function syncCanvasSize() {
    cachedDpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    cachedW = Math.max(1, Math.round(rect.width || 850));
    cachedH = Math.max(1, Math.round(rect.height || 340));
    const bw = Math.max(1, Math.round(cachedW * cachedDpr));
    const bh = Math.max(1, Math.round(cachedH * cachedDpr));
    if (canvas.width !== bw || canvas.height !== bh) {
      canvas.width = bw;
      canvas.height = bh;
      ctx.setTransform(bw / cachedW, 0, 0, bh / cachedH, 0, 0);
      heatmapDirty = true;
    }

    if (profileCanvas && profileCtx) {
      const pRect = profileCanvas.getBoundingClientRect();
      profW = Math.max(1, Math.round(pRect.width || cachedW));
      profH = Math.max(1, Math.round(pRect.height || 126));
      const pbw = Math.max(1, Math.round(profW * cachedDpr));
      const pbh = Math.max(1, Math.round(profH * cachedDpr));
      if (profileCanvas.width !== pbw || profileCanvas.height !== pbh) {
        profileCanvas.width = pbw;
        profileCanvas.height = pbh;
        profileCtx.setTransform(pbw / profW, 0, 0, pbh / profH, 0, 0);
      }
    }

    if (radialCanvas && radialCtx) {
      const rRect = radialCanvas.getBoundingClientRect();
      radW = Math.max(1, Math.round(rRect.width || 230));
      radH = Math.max(1, Math.round(rRect.height || 126));
      const rbw = Math.max(1, Math.round(radW * cachedDpr));
      const rbh = Math.max(1, Math.round(radH * cachedDpr));
      if (radialCanvas.width !== rbw || radialCanvas.height !== rbh) {
        radialCanvas.width = rbw;
        radialCanvas.height = rbh;
        radialCtx.setTransform(rbw / radW, 0, 0, rbh / radH, 0, 0);
      }
    }
    return { w: cachedW, h: cachedH, dpr: cachedDpr };
  }

  let ro = null;
  if (typeof ResizeObserver !== "undefined") {
    ro = new ResizeObserver(() => {
      syncCanvasSize();
      renderProfile();
      renderRadialProfile();
      scheduleFrame();
    });
    ro.observe(canvas);
    if (profileCanvas) ro.observe(profileCanvas);
    if (radialCanvas) ro.observe(radialCanvas);
  }
  syncCanvasSize();

  function sampleField(x, y) {
    if (!simData?.grid) return { u: 0, v: 0, vm: 0, p: 0, m: 0, cell: 0 };
    const grid = simData.grid;
    const xs = grid.xs;
    const ys = grid.ys;
    const nx = grid.nx;
    const ny = grid.ny;

    if (x < xs[0] || x > xs[nx - 1] || y < ys[0] || y > ys[ny - 1]) {
      return { u: 0, v: 0, vm: 0, p: 0, m: 0, cell: 0 };
    }

    const fx = ((x - xs[0]) / Math.max(1e-6, xs[nx - 1] - xs[0])) * (nx - 1);
    const fy = ((y - ys[0]) / Math.max(1e-6, ys[ny - 1] - ys[0])) * (ny - 1);
    const i = Math.min(nx - 2, Math.max(0, Math.floor(fx)));
    const j = Math.min(ny - 2, Math.max(0, Math.floor(fy)));
    const tx = fx - i;
    const ty = fy - j;

    function bilerp(field) {
      const v00 = field[j][i];
      const v10 = field[j][i + 1];
      const v01 = field[j + 1][i];
      const v11 = field[j + 1][i + 1];
      return (1 - tx) * (1 - ty) * v00 + tx * (1 - ty) * v10 + (1 - tx) * ty * v01 + tx * ty * v11;
    }

    return {
      u: bilerp(grid.u),
      v: bilerp(grid.v),
      vm: bilerp(grid.v_mag),
      p: bilerp(grid.p),
      m: bilerp(grid.mach),
      cell: grid.cell_type[j][i],
    };
  }

  function nearestFluidY(x, y) {
    if (!simData?.grid) return y;
    const { xs, ys, nx, ny, cell_type } = simData.grid;
    const spanX = Math.max(1e-6, xs[nx - 1] - xs[0]);
    const spanY = Math.max(1e-6, ys[ny - 1] - ys[0]);
    const i = Math.min(nx - 1, Math.max(0, Math.round(((x - xs[0]) / spanX) * (nx - 1))));
    const j0 = Math.min(ny - 1, Math.max(0, Math.round(((y - ys[0]) / spanY) * (ny - 1))));
    if (cell_type[j0][i] !== 0) return ys[j0];
    const signPrimary = y >= 0 ? 1 : -1;
    for (let d = 1; d < ny; d++) {
      for (const s of [signPrimary, -signPrimary]) {
        const jr = j0 + s * d;
        if (jr >= 0 && jr < ny && cell_type[jr][i] !== 0) return ys[jr];
      }
    }
    return 0;
  }

  function advanceAlongFlow(x, y, stepDist, wakeTicks = 0) {
    const f1 = sampleField(x, y);
    if (f1.cell === 0) {
      const ty = nearestFluidY(x, y);
      const dy = Math.max(-stepDist * 1.8, Math.min(stepDist * 1.8, ty - y));
      return { x: x + stepDist * 0.55, y: y + dy, wake: false };
    }

    let ux1 = f1.vm >= 1e-4 ? f1.u / f1.vm : 1.0;
    let uy1 = f1.vm >= 1e-4 ? f1.v / f1.vm : 0.0;
    if (wakeTicks > 95) {
      const esc = Math.min(0.65, (wakeTicks - 95) * 0.015);
      const targetJetY = nearestFluidY(x + stepDist, -Math.abs(y) * 0.2);
      const pullY = targetJetY === y ? 0 : Math.sign(targetJetY - y);
      ux1 = ux1 * (1 - esc) + esc * 1.0;
      uy1 = uy1 * (1 - esc) + esc * 0.55 * pullY;
      const n1 = Math.hypot(ux1, uy1) || 1.0;
      ux1 /= n1;
      uy1 /= n1;
    }

    const mx = x + ux1 * stepDist * 0.5;
    const my = y + uy1 * stepDist * 0.5;
    const f2 = sampleField(mx, my);
    let ux2 = (f2.cell !== 0 && f2.vm >= 1e-4) ? f2.u / f2.vm : ux1;
    let uy2 = (f2.cell !== 0 && f2.vm >= 1e-4) ? f2.v / f2.vm : uy1;
    if (wakeTicks > 95) {
      const esc = Math.min(0.65, (wakeTicks - 95) * 0.015);
      const targetJetY = nearestFluidY(mx + stepDist, -Math.abs(my) * 0.2);
      const pullY = targetJetY === my ? 0 : Math.sign(targetJetY - my);
      ux2 = ux2 * (1 - esc) + esc * 1.0;
      uy2 = uy2 * (1 - esc) + esc * 0.55 * pullY;
      const n2 = Math.hypot(ux2, uy2) || 1.0;
      ux2 /= n2;
      uy2 /= n2;
    }

    let nx = x + ux2 * stepDist;
    let ny = y + uy2 * stepDist;
    const g = simData?.geometry;
    if (g && nx < g.x_outlet_mm && sampleField(nx, ny).cell === 0) {
      const targetY = nearestFluidY(nx, y);
      const dyGuide = Math.max(-stepDist * 1.8, Math.min(stepDist * 1.8, targetY - y));
      ny = y + dyGuide;
      if (sampleField(nx, ny).cell === 0) {
        nx = x + Math.max(stepDist * 0.25, ux2 * stepDist * 0.35);
        const targetNow = nearestFluidY(nx, y);
        ny = y + Math.max(-stepDist * 2.2, Math.min(stepDist * 2.2, targetNow - y));
      }
    }
    return { x: nx, y: ny, wake: f1.cell === 2 };
  }

  function spawnParticle(g, progress = 0.0, preferVortex = false) {
    const r1 = g.d1_mm / 2.0;
    const xIn = g.x_inlet_mm;
    const xOut = g.x_outlet_mm;
    let x = xIn + 0.5 + Math.max(0, xOut - xIn - 0.5) * progress;
    let y = (Math.random() * 1.76 - 0.88) * r1;
    const cores = g.vortex_cores || [];
    if (preferVortex && cores.length > 0) {
      const core = cores[Math.floor(Math.random() * cores.length)];
      const [xv, yv, ax, ay, gamma] = core;
      x = Math.max(xIn + 1.0, Math.min(xOut - 1.0, xv - ax * (0.25 + Math.random() * 0.35)));
      y = yv + gamma * ay * (0.25 + Math.random() * 0.45);
      if (simData?.grid && sampleField(x, y).cell === 0) {
        y = nearestFluidY(x, y);
      }
    } else if (simData?.grid) {
      let placed = false;
      for (let attempt = 0; attempt < 12; attempt++) {
        const candY = (Math.random() * 1.76 - 0.88) * r1;
        if (sampleField(x, candY).cell !== 0) {
          y = candY;
          placed = true;
          break;
        }
      }
      if (!placed) y = nearestFluidY(x, y);
    }
    return {
      x,
      y,
      age: 0,
      maxAge: 3600,
      wakeTicks: 0,
      shearSeeded: preferVortex,
      prevX: x,
      prevY: y,
      trail: [{ x, y }],
    };
  }

  function initParticles(count = 280) {
    particles = [];
    if (!simData?.geometry) return;
    const g = simData.geometry;
    for (let k = 0; k < count; k++) {
      particles.push(spawnParticle(g, Math.random(), k % 8 === 0));
    }
  }

  function buildStreamlines() {
    streamlines = [];
    if (!simData?.geometry || !simData?.grid || !Array.isArray(simData.streamline_seeds)) return;
    const g = simData.geometry;
    const xIn = g.x_inlet_mm;
    const xOut = g.x_outlet_mm;
    const ds = Math.max(0.5, (xOut - xIn) / 180);

    for (const seed of simData.streamline_seeds) {
      let x = seed[0];
      let y = sampleField(x, seed[1]).cell !== 0 ? seed[1] : nearestFluidY(x, seed[1]);
      const pts = [[x, y]];
      let wakeTicks = 0;
      for (let step = 0; step < 260; step++) {
        const next = advanceAlongFlow(x, y, ds, wakeTicks);
        wakeTicks = next.wake ? wakeTicks + 1 : Math.max(0, wakeTicks - 2);
        x = next.x;
        y = next.y;
        if (x < xIn) break;
        if (x >= xOut) {
          pts.push([xOut, y]);
          break;
        }
        pts.push([x, y]);
      }
      if (pts.length >= 2) streamlines.push(pts);
    }
  }

  function buildAxialProfile() {
    if (!simData?.grid || !simData?.summary) {
      axialProfile = null;
      return;
    }
    const { xs, nx, ny, p, v_mag, cell_type } = simData.grid;
    const pArr = new Array(nx);
    const vArr = new Array(nx);
    let pMin = Infinity;
    let pMax = -Infinity;
    let vMax = 0;

    for (let i = 0; i < nx; i++) {
      let colPMin = Infinity;
      let colVMax = 0;
      let hasFluid = false;
      for (let j = 0; j < ny; j++) {
        if (cell_type[j][i] !== 0) {
          hasFluid = true;
          if (p[j][i] < colPMin) colPMin = p[j][i];
          if (v_mag[j][i] > colVMax) colVMax = v_mag[j][i];
        }
      }
      const pVal = hasFluid ? colPMin : p[Math.floor(ny / 2)][i];
      pArr[i] = pVal;
      vArr[i] = colVMax;
      if (pVal < pMin) pMin = pVal;
      if (pVal > pMax) pMax = pVal;
      if (colVMax > vMax) vMax = colVMax;
    }

    const s = simData.summary;
    const pvVal = Number(s.pv_bar ?? 0);
    if (s.fluid_type === "liquid" && pvVal > 0 && pvVal < pMin) {
      pMin = Math.max(0, pvVal * 0.85);
    }
    pMin = Math.min(pMin, Number(s.min_pressure_bar ?? pMin));
    pMax = Math.max(pMax, Number(s.p1_bar ?? pMax));
    if (pMax - pMin < 0.05) {
      pMin = Math.max(0, pMin - 0.1);
      pMax = pMax + 0.1;
    }
    axialProfile = {
      xs,
      p: pArr,
      v: vArr,
      pMin,
      pMax,
      vMax: Math.max(1.0, vMax * 1.05),
      pv: pvVal,
      isLiquid: (s.fluid_type || "liquid") === "liquid",
    };
  }

  function toScreen(x, y, w, h) {
    if (!simData?.geometry) return { px: 0, py: 0 };
    const g = simData.geometry;
    const padX = 28;
    const padY = 24;
    const plotW = w - padX * 2;
    const plotH = h - padY * 2;
    const maxR = Math.max(g.d1_mm, g.d2_mm, g.dn_mm) * 0.58;
    const spanX = Math.max(1.0, g.x_outlet_mm - g.x_inlet_mm);

    const px = padX + ((x - g.x_inlet_mm) / spanX) * plotW;
    const py = padY + plotH / 2 - (y / maxR) * (plotH / 2);
    return { px, py };
  }

  function toWorld(px, py, w, h) {
    if (!simData?.geometry) return { x: 0, y: 0 };
    const g = simData.geometry;
    const padX = 28;
    const padY = 24;
    const plotW = w - padX * 2;
    const plotH = h - padY * 2;
    const maxR = Math.max(g.d1_mm, g.d2_mm, g.dn_mm) * 0.58;
    const spanX = Math.max(1.0, g.x_outlet_mm - g.x_inlet_mm);

    const x = g.x_inlet_mm + ((px - padX) / plotW) * spanX;
    const y = -((py - (padY + plotH / 2)) / (plotH / 2)) * maxR;
    return { x, y };
  }

  function getLayerRange() {
    if (!simData?.summary) return { minVal: 0, maxVal: 1, title: "Hız Ölçeği (m/s)", unit: "m/s" };
    const s = simData.summary;
    if (activeLayer === "pressure") {
      return {
        minVal: Number(s.min_pressure_bar ?? 0),
        maxVal: Math.max(Number(s.min_pressure_bar ?? 0) + 0.01, Number(s.p1_bar ?? 1)),
        title: "Statik Basınç (bar(a))",
        unit: "bar",
      };
    }
    if (activeLayer === "mach") {
      return {
        minVal: 0,
        maxVal: Math.max(1.0, Number(s.max_mach ?? 1.0)),
        title: "Mach Sayısı (-)",
        unit: "M",
      };
    }
    return {
      minVal: 0,
      maxVal: Math.max(0.5, Number(s.vena_contracta_velocity_m_s ?? 1) * 1.05),
      title: "Hız Büyüklüğü (m/s)",
      unit: "m/s",
    };
  }

  function getColormapRgba(val, minVal, maxVal, layer) {
    const t = Math.max(0.0, Math.min(1.0, (val - minVal) / Math.max(0.001, maxVal - minVal)));
    if (layer === "velocity") {
      if (t < 0.25) {
        const f = t / 0.25;
        return [Math.round(15 + 15 * f), Math.round(40 + 140 * f), Math.round(160 + 75 * f), 255];
      }
      if (t < 0.5) {
        const f = (t - 0.25) / 0.25;
        return [Math.round(30 + 30 * f), Math.round(180 + 55 * f), Math.round(235 - 135 * f), 255];
      }
      if (t < 0.75) {
        const f = (t - 0.5) / 0.25;
        return [Math.round(60 + 185 * f), Math.round(235 - 45 * f), Math.round(100 - 80 * f), 255];
      }
      const f = (t - 0.75) / 0.25;
      return [Math.round(245 + 10 * f), Math.round(190 - 150 * f), Math.round(20 - 10 * f), 255];
    }
    if (layer === "pressure") {
      if (t < 0.5) {
        const f = t / 0.5;
        return [Math.round(30 + 170 * f), Math.round(90 + 150 * f), Math.round(230 - 30 * f), 255];
      }
      const f = (t - 0.5) / 0.5;
      return [Math.round(200 + 55 * f), Math.round(240 - 190 * f), Math.round(200 - 170 * f), 255];
    }
    if (layer === "mach") {
      const stops = [
        [0.0, [34, 130, 245]],
        [0.50, [56, 220, 235]],
        [0.75, [234, 179, 8]],
        [0.92, [249, 115, 22]],
        [1.0, [239, 68, 68]],
      ];
      for (let k = 0; k < stops.length - 1; k++) {
        const [t0, c0] = stops[k];
        const [t1, c1] = stops[k + 1];
        if (t <= t1) {
          const f = (t - t0) / Math.max(1e-5, t1 - t0);
          return [
            Math.round(c0[0] + (c1[0] - c0[0]) * f),
            Math.round(c0[1] + (c1[1] - c0[1]) * f),
            Math.round(c0[2] + (c1[2] - c0[2]) * f),
            255,
          ];
        }
      }
      return [239, 68, 68, 255];
    }
    return [34, 130, 245, 255];
  }

  function updateColorbar() {
    if (!cbBar) return;
    const { minVal, maxVal, title } = getLayerRange();
    const midVal = (minVal + maxVal) * 0.5;
    const decimals = activeLayer === "pressure" ? 2 : (activeLayer === "mach" ? 2 : 1);
    if (cbTitle) cbTitle.textContent = title;
    if (cbMin) cbMin.textContent = minVal.toFixed(decimals);
    if (cbMid) cbMid.textContent = midVal.toFixed(decimals);
    if (cbMax) cbMax.textContent = maxVal.toFixed(decimals);

    if (activeLayer === "pressure") {
      cbBar.style.background = "linear-gradient(90deg, rgb(30, 90, 230), rgb(200, 240, 200), rgb(255, 50, 30))";
    } else if (activeLayer === "mach") {
      cbBar.style.background = "linear-gradient(90deg, rgb(34, 130, 245) 0%, rgb(56, 220, 235) 50%, rgb(234, 179, 8) 75%, rgb(249, 115, 22) 92%, rgb(239, 68, 68) 100%)";
    } else {
      cbBar.style.background = "linear-gradient(90deg, rgb(15, 40, 160), rgb(30, 180, 235), rgb(60, 235, 100), rgb(245, 190, 20), rgb(255, 40, 10))";
    }

    if (cbPvMark && simData?.summary) {
      const s = simData.summary;
      const pv = Number(s.pv_bar ?? 0);
      const showPv = activeLayer === "pressure" && (s.fluid_type || "liquid") === "liquid" && pv >= minVal && pv <= maxVal;
      cbPvMark.hidden = !showPv;
      if (showPv) {
        const pct = ((pv - minVal) / Math.max(1e-5, maxVal - minVal)) * 100;
        cbPvMark.style.left = `${Math.max(5, Math.min(95, pct))}%`;
        cbPvMark.textContent = `Pv ${pv.toFixed(2)}`;
      }
    }
  }

  function renderHeatmapOffscreen() {
    if (!simData?.grid) return;
    const grid = simData.grid;
    const nx = grid.nx;
    const ny = grid.ny;
    if (offscreenCanvas.width !== nx || offscreenCanvas.height !== ny || !heatmapImgData) {
      offscreenCanvas.width = nx;
      offscreenCanvas.height = ny;
      offscreenCtx.setTransform(1, 0, 0, 1, 0, 0);
      heatmapImgData = offscreenCtx.createImageData(nx, ny);
    }

    const { minVal, maxVal } = getLayerRange();
    const pvBar = Number(simData.summary?.pv_bar ?? 0);
    const pMinBar = Number(simData.summary?.min_pressure_bar ?? minVal);
    const cavSpan = Math.max(0.05, pvBar - pMinBar + 0.02);
    const buf = heatmapImgData.data;
    for (let rowY = 0; rowY < ny; rowY++) {
      const j = ny - 1 - rowY;
      const cellRow = grid.cell_type[j];
      const valRow = activeLayer === "pressure" ? grid.p[j] : (activeLayer === "mach" ? grid.mach[j] : grid.v_mag[j]);
      for (let i = 0; i < nx; i++) {
        const idx = (rowY * nx + i) * 4;
        const cType = cellRow[i];
        if (cType === 0) {
          buf[idx] = 0;
          buf[idx + 1] = 0;
          buf[idx + 2] = 0;
          buf[idx + 3] = 0;
        } else {
          const [r, g, b, a] = getColormapRgba(valRow[i], minVal, maxVal, activeLayer);
          if (cType === 3) {
            const deficit = Math.max(0, pvBar - grid.p[j][i]);
            const cavBlend = Math.min(0.88, 0.35 + 0.53 * (deficit / cavSpan));
            buf[idx] = Math.round(r * (1 - cavBlend) + 165 * cavBlend);
            buf[idx + 1] = Math.round(g * (1 - cavBlend) + 243 * cavBlend);
            buf[idx + 2] = Math.round(b * (1 - cavBlend) + 252 * cavBlend);
            buf[idx + 3] = 250;
          } else if (cType === 2) {
            buf[idx] = Math.round(r * 0.86 + 167 * 0.14);
            buf[idx + 1] = Math.round(g * 0.86 + 139 * 0.14);
            buf[idx + 2] = Math.round(b * 0.86 + 250 * 0.14);
            buf[idx + 3] = a;
          } else {
            buf[idx] = r;
            buf[idx + 1] = g;
            buf[idx + 2] = b;
            buf[idx + 3] = a;
          }
        }
      }
    }
    offscreenCtx.putImageData(heatmapImgData, 0, 0);
    heatmapDirty = false;
  }

  function drawPipeWallBand(pts, directionSign, w, h) {
    if (!pts || pts.length < 2) return;
    const thicknessPx = 9;
    const innerPts = pts.map(([x, y]) => toScreen(x, y, w, h));
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(innerPts[0].px, innerPts[0].py);
    for (let k = 1; k < innerPts.length; k++) {
      ctx.lineTo(innerPts[k].px, innerPts[k].py);
    }
    for (let k = innerPts.length - 1; k >= 0; k--) {
      ctx.lineTo(innerPts[k].px, innerPts[k].py + directionSign * thicknessPx);
    }
    ctx.closePath();
    ctx.fillStyle = "rgba(30, 41, 59, 0.92)";
    ctx.fill();
    ctx.strokeStyle = "rgba(100, 116, 139, 0.55)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.clip();
    ctx.strokeStyle = "rgba(148, 163, 184, 0.25)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    const minPx = innerPts[0].px - 20;
    const maxPx = innerPts[innerPts.length - 1].px + 20;
    for (let sx = minPx; sx <= maxPx; sx += 9) {
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx + 24, h);
    }
    ctx.stroke();
    ctx.restore();
  }

  function drawFlange(xMm, w, h) {
    const g = simData.geometry;
    const rOuter = Math.max(g.dn_mm, g.d1_mm, g.d2_mm) * 0.53;
    const rInner = g.dn_mm * 0.5;
    const halfW = 4;
    const pTopOut = toScreen(xMm, rOuter, w, h);
    const pTopIn = toScreen(xMm, rInner, w, h);
    const pBotIn = toScreen(xMm, -rInner, w, h);
    const pBotOut = toScreen(xMm, -rOuter, w, h);

    ctx.save();
    for (const [a, b] of [[pTopOut, pTopIn], [pBotIn, pBotOut]]) {
      const topY = Math.min(a.py, b.py) - 4;
      const boxH = Math.max(10, Math.abs(b.py - a.py) + 8);
      ctx.fillStyle = "rgba(71, 85, 105, 0.92)";
      ctx.strokeStyle = "#94a3b8";
      ctx.lineWidth = 1.2;
      ctx.fillRect(a.px - halfW, topY, halfW * 2, boxH);
      ctx.strokeRect(a.px - halfW, topY, halfW * 2, boxH);
    }
    ctx.restore();
  }

  function drawStem(g, w, h) {
    if (!Array.isArray(g.plug) || g.plug.length === 0) return;
    let topY = -Infinity;
    for (const pt of g.plug) {
      if (pt[1] > topY) {
        topY = pt[1];
      }
    }
    const p0 = toScreen(g.x_seat_mm, topY, w, h);
    const p1 = toScreen(g.x_seat_mm, Math.max(g.d1_mm, g.dn_mm) * 0.62, w, h);
    if (Math.abs(p0.py - p1.py) < 4) return;
    ctx.save();
    ctx.fillStyle = "#94a3b8";
    ctx.fillRect(p0.px - 3, p1.py, 6, Math.max(4, p0.py - p1.py));
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 1;
    ctx.strokeRect(p0.px - 3, p1.py, 6, Math.max(4, p0.py - p1.py));
    ctx.restore();
  }

  function drawGeometry(w, h) {
    const g = simData.geometry;

    ctx.beginPath();
    ctx.setLineDash([5, 5]);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.35)";
    ctx.lineWidth = 1;
    const c0 = toScreen(g.x_inlet_mm, 0, w, h);
    const c1 = toScreen(g.x_outlet_mm, 0, w, h);
    ctx.moveTo(c0.px, c0.py);
    ctx.lineTo(c1.px, c1.py);
    ctx.stroke();
    ctx.setLineDash([]);

    drawPipeWallBand(g.top_wall, -1, w, h);
    drawPipeWallBand(g.bottom_wall, 1, w, h);

    function strokePoly(pts, strokeColor, fillColor = null) {
      if (!pts || pts.length < 2) return;
      ctx.beginPath();
      const pStart = toScreen(pts[0][0], pts[0][1], w, h);
      ctx.moveTo(pStart.px, pStart.py);
      for (let k = 1; k < pts.length; k++) {
        const p = toScreen(pts[k][0], pts[k][1], w, h);
        ctx.lineTo(p.px, p.py);
      }
      if (fillColor) {
        ctx.closePath();
        ctx.fillStyle = fillColor;
        ctx.fill();
      }
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = 2.2;
      ctx.stroke();
    }

    strokePoly(g.top_wall, "#cbd5e1");
    strokePoly(g.bottom_wall, "#cbd5e1");

    const xFlangeIn = g.x_flange_in_mm ?? (-0.45 * g.dn_mm);
    const xFlangeOut = g.x_flange_out_mm ?? (0.55 * g.dn_mm);
    drawFlange(xFlangeIn, w, h);
    drawFlange(xFlangeOut, w, h);

    const pChev = toScreen(g.x_inlet_mm + (xFlangeIn - g.x_inlet_mm) * 0.25, 0, w, h);
    ctx.save();
    ctx.strokeStyle = "rgba(226, 232, 240, 0.45)";
    ctx.lineWidth = 1.6;
    for (const off of [-6, 2]) {
      ctx.beginPath();
      ctx.moveTo(pChev.px + off - 4, pChev.py - 5);
      ctx.lineTo(pChev.px + off + 2, pChev.py);
      ctx.lineTo(pChev.px + off - 4, pChev.py + 5);
      ctx.stroke();
    }
    ctx.restore();

    const vType = g.valve_type || "globe";
    const rSeat = g.dn_mm * 0.425;
    const yLbl = -(rSeat * 1.15);

    const drawLabelPill = (text, anchorX, y, color, align = "center", font = "11px ui-monospace, monospace") => {
      ctx.save();
      ctx.font = font;
      const padX = 5;
      const boxH = 15;
      const tw = ctx.measureText(text).width;
      const boxW = tw + padX * 2;
      let bx = anchorX - boxW * 0.5;
      if (align === "right") bx = anchorX - boxW;
      else if (align === "left") bx = anchorX;
      bx = Math.max(4, Math.min(w - boxW - 4, bx));
      const baseY = Math.max(boxH, Math.min(h - 4, y));
      const by = baseY - boxH + 3;
      ctx.fillStyle = "rgba(7, 17, 31, 0.84)";
      if (typeof ctx.roundRect === "function") {
        ctx.beginPath();
        ctx.roundRect(bx, by, boxW, boxH, 4);
        ctx.fill();
      } else {
        ctx.fillRect(bx, by, boxW, boxH);
      }
      ctx.fillStyle = color;
      ctx.textAlign = "left";
      ctx.fillText(text, bx + padX, baseY);
      ctx.restore();
    };

    const drawValvePairLabels = (seatText, vcText, color) => {
      const pSeat = toScreen(g.x_seat_mm, yLbl, w, h);
      const pVc = toScreen(g.x_vc_mm, yLbl, w, h);
      const py = Math.min(h - 8, pSeat.py);
      drawLabelPill(seatText, pSeat.px - 8, py, color, "right");
      drawLabelPill(vcText, Math.max(pVc.px + 6, pSeat.px + 8), py, color, "left");
    };

    if (vType === "butterfly") {
      strokePoly(g.seat_top, "#64748b", "rgba(51, 65, 85, 0.95)");
      strokePoly(g.seat_bottom, "#64748b", "rgba(51, 65, 85, 0.95)");
      strokePoly(g.plug, "#38bdf8", "rgba(14, 165, 233, 0.92)");

      const pShaft = toScreen(0, 0, w, h);
      ctx.beginPath();
      ctx.arc(pShaft.px, pShaft.py, 4, 0, Math.PI * 2);
      ctx.fillStyle = "#f8fafc";
      ctx.fill();
      ctx.strokeStyle = "#0284c7";
      ctx.lineWidth = 1.5;
      ctx.stroke();

      drawValvePairLabels("Döner Disk", "Üst & Alt Çift Jet", "#38bdf8");
    } else if (vType === "ball") {
      strokePoly(g.seat_top, "#94a3b8", "rgba(51, 65, 85, 0.96)");
      strokePoly(g.seat_bottom, "#94a3b8", "rgba(51, 65, 85, 0.96)");
      drawStem(g, w, h);
      strokePoly(g.plug, "#fbbf24", "rgba(217, 119, 6, 0.92)");

      drawValvePairLabels("V-Port Segment", "Asimetrik Jet", "#fbbf24");
    } else if (vType === "angle_cage") {
      strokePoly(g.seat_top, "#a855f7", "rgba(88, 28, 135, 0.90)");
      strokePoly(g.seat_bottom, "#a855f7", "rgba(88, 28, 135, 0.90)");
      ctx.save();
      ctx.strokeStyle = "rgba(216, 180, 254, 0.72)";
      ctx.lineWidth = 1.5;
      for (const frac of [-0.65, -0.22, 0.22, 0.65]) {
        const pxSlot = g.x_seat_mm + frac * g.dn_mm * 0.25;
        for (const signY of [-1, 1]) {
          const s0 = toScreen(pxSlot, signY * (rSeat + 1), w, h);
          const s1 = toScreen(pxSlot, signY * (g.dn_mm * 0.49), w, h);
          ctx.beginPath();
          ctx.moveTo(s0.px, s0.py);
          ctx.lineTo(s1.px, s1.py);
          ctx.stroke();
        }
      }
      ctx.restore();
      drawStem(g, w, h);
      strokePoly(g.plug, "#f43f5e", "rgba(225, 29, 72, 0.92)");

      drawValvePairLabels("Kafes Trim", "Dağıtık Mikro-Jet", "#c084fc");
    } else {
      strokePoly(g.seat_top, "#94a3b8", "rgba(51, 65, 85, 0.96)");
      strokePoly(g.seat_bottom, "#94a3b8", "rgba(51, 65, 85, 0.96)");
      drawStem(g, w, h);
      strokePoly(g.plug, "#f87171", "rgba(71, 85, 105, 0.98)");

      drawValvePairLabels("Sit Boğazı", "Vena Contracta", "#cbd5e1");
    }

    const smallFont = "10px ui-monospace, monospace";
    const pInTop = toScreen(g.x_inlet_mm, g.d1_mm / 2, w, h);
    drawLabelPill(`D1: ⌀${Math.round(g.d1_mm)}mm`, pInTop.px + 4, Math.max(16, pInTop.py - 12), "#e2e8f0", "left", smallFont);

    const pValveTop = toScreen(g.x_seat_mm, g.dn_mm / 2, w, h);
    drawLabelPill(`Vana: DN${Math.round(g.dn_mm)}`, pValveTop.px, Math.max(16, pValveTop.py - 12), "#e2e8f0", "center", smallFont);

    const pOutTop = toScreen(g.x_outlet_mm, g.d2_mm / 2, w, h);
    drawLabelPill(`D2: ⌀${Math.round(g.d2_mm)}mm`, pOutTop.px - 4, Math.max(16, pOutTop.py - 12), "#e2e8f0", "right", smallFont);

    if (w >= 460 && Math.abs(g.d1_mm - g.dn_mm) > 1.0) {
      const redText = g.d1_mm > g.dn_mm ? "Redüksiyon (D1→DN)" : "Genişletici (D1→DN)";
      const pMidIn = toScreen((g.x_inlet_mm + g.x_seat_mm) * 0.5, (g.d1_mm + g.dn_mm) * 0.26, w, h);
      drawLabelPill(redText, pMidIn.px, Math.max(32, pMidIn.py - 10), "#e2e8f0", "center", smallFont);
    }

    if (w >= 460 && Math.abs(g.d2_mm - g.dn_mm) > 1.0) {
      const expText = g.d2_mm > g.dn_mm ? "Genişletici (DN→D2)" : "Redüksiyon (DN→D2)";
      const pMidOut = toScreen((g.x_outlet_mm + g.x_vc_mm) * 0.5, (g.d2_mm + g.dn_mm) * 0.26, w, h);
      drawLabelPill(expText, pMidOut.px, Math.max(32, pMidOut.py - 10), "#e2e8f0", "center", smallFont);
    }
  }

  function drawStreamlines(w, h) {
    if (!showStreamlines || !streamlines.length) return;
    ctx.save();
    ctx.strokeStyle = "rgba(224, 242, 254, 0.26)";
    ctx.lineWidth = 1.05;
    ctx.beginPath();
    for (const line of streamlines) {
      const p0 = toScreen(line[0][0], line[0][1], w, h);
      ctx.moveTo(p0.px, p0.py);
      for (let k = 1; k < line.length; k++) {
        const p = toScreen(line[k][0], line[k][1], w, h);
        ctx.lineTo(p.px, p.py);
      }
    }
    ctx.stroke();
    ctx.restore();
  }

  function drawVortices(w, h) {
    const cores = simData?.geometry?.vortex_cores;
    if (!showStreamlines || !Array.isArray(cores) || cores.length === 0) return;

    ctx.save();
    for (const core of cores) {
      const [xv, yv, ax, ay, gamma, strength] = core;
      const alpha = Math.max(0.24, Math.min(0.75, 0.58 * strength));
      ctx.strokeStyle = `rgba(196, 181, 253, ${alpha.toFixed(2)})`;
      ctx.fillStyle = `rgba(216, 180, 254, ${Math.min(0.9, alpha + 0.18).toFixed(2)})`;
      ctx.lineWidth = 1.2;

      for (const rScale of [0.36, 0.66, 0.94]) {
        const pts = [];
        const steps = 32;
        for (let k = 0; k <= steps; k++) {
          const theta = (k / steps) * Math.PI * 2 * (gamma >= 0 ? 1 : -1);
          const wx = xv + ax * rScale * Math.cos(theta);
          const wy = yv + ay * rScale * Math.sin(theta);
          if (sampleField(wx, wy).cell !== 0) {
            pts.push(toScreen(wx, wy, w, h));
          } else if (pts.length > 0) {
            break;
          }
        }
        if (pts.length < 4) continue;
        ctx.beginPath();
        ctx.moveTo(pts[0].px, pts[0].py);
        for (let k = 1; k < pts.length; k++) {
          ctx.lineTo(pts[k].px, pts[k].py);
        }
        ctx.stroke();

        const midIdx = Math.floor(pts.length * 0.45);
        if (midIdx > 0 && midIdx < pts.length) {
          const pPrev = pts[midIdx - 1];
          const pCurr = pts[midIdx];
          const ang = Math.atan2(pCurr.py - pPrev.py, pCurr.px - pPrev.px);
          const head = 4.2;
          ctx.beginPath();
          ctx.moveTo(pCurr.px, pCurr.py);
          ctx.lineTo(pCurr.px - head * Math.cos(ang - 0.55), pCurr.py - head * Math.sin(ang - 0.55));
          ctx.moveTo(pCurr.px, pCurr.py);
          ctx.lineTo(pCurr.px - head * Math.cos(ang + 0.55), pCurr.py - head * Math.sin(ang + 0.55));
          ctx.stroke();
        }
      }

      const eye = toScreen(xv, yv, w, h);
      if (sampleField(xv, yv).cell !== 0) {
        ctx.beginPath();
        ctx.arc(eye.px, eye.py, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function drawShockDiamonds(w, h) {
    const nodes = simData?.geometry?.shock_nodes;
    if (!Array.isArray(nodes) || nodes.length === 0) return;

    const g = simData.geometry;
    const stepLen = nodes.length >= 2 ? Math.max(8, (nodes[1][0] - nodes[0][0]) * 0.44) : Math.max(8, g.dn_mm * 0.28);

    ctx.save();
    for (const node of nodes) {
      const [xsMm, hsMm, amp] = node;
      const alpha = Math.max(0.28, Math.min(0.92, amp));
      const pL = toScreen(xsMm - stepLen, 0, w, h);
      const pR = toScreen(xsMm + stepLen, 0, w, h);
      const pT = toScreen(xsMm, hsMm, w, h);
      const pB = toScreen(xsMm, -hsMm, w, h);
      const pC = toScreen(xsMm, 0, w, h);

      ctx.strokeStyle = `rgba(251, 191, 36, ${alpha.toFixed(2)})`;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(pL.px, pL.py);
      ctx.lineTo(pT.px, pT.py);
      ctx.lineTo(pR.px, pR.py);
      ctx.lineTo(pB.px, pB.py);
      ctx.closePath();
      ctx.moveTo(pT.px, pT.py);
      ctx.lineTo(pB.px, pB.py);
      ctx.stroke();

      ctx.fillStyle = `rgba(254, 240, 138, ${Math.min(0.95, alpha + 0.1).toFixed(2)})`;
      ctx.beginPath();
      ctx.arc(pC.px, pC.py, 2.8, 0, Math.PI * 2);
      ctx.fill();
    }

    if (w >= 540) {
      const lbl = "Şok Elmasları (M > 1)";
      ctx.font = "10px ui-monospace, monospace";
      const tw = ctx.measureText(lbl).width;
      const bx = w - tw - 14;
      const by = h - 8;
      ctx.fillStyle = "rgba(7, 17, 31, 0.85)";
      ctx.fillRect(bx, by - 11, tw + 10, 14);
      ctx.fillStyle = "#fbbf24";
      ctx.textAlign = "left";
      ctx.fillText(lbl, bx + 5, by);
    }
    ctx.restore();
  }

  function drawVectors(w, h) {
    if (!showVectors || !simData?.grid || !simData?.summary) return;
    const { xs, ys, nx, ny, u, v, v_mag, cell_type } = simData.grid;
    const vMax = Math.max(0.5, simData.summary.vena_contracta_velocity_m_s);
    const stepI = Math.max(1, Math.floor(nx / 18));
    const stepJ = Math.max(1, Math.floor(ny / 8));

    ctx.save();
    ctx.lineWidth = 1.3;
    for (let j = Math.floor(stepJ / 2); j < ny; j += stepJ) {
      for (let i = Math.floor(stepI / 2); i < nx; i += stepI) {
        if (cell_type[j][i] === 0) continue;
        const vm = v_mag[j][i];
        if (vm < 1e-4) continue;
        const p0 = toScreen(xs[i], ys[j], w, h);
        const dirX = u[j][i] / vm;
        const dirY = -v[j][i] / vm;
        const len = 7 + 15 * Math.pow(Math.min(1.0, vm / vMax), 0.6);
        const ex = p0.px + dirX * len;
        const ey = p0.py + dirY * len;
        const ratio = Math.min(1.0, vm / vMax);
        ctx.strokeStyle = ratio > 0.65 ? "rgba(251, 191, 36, 0.88)" : "rgba(186, 230, 253, 0.82)";
        ctx.beginPath();
        ctx.moveTo(p0.px, p0.py);
        ctx.lineTo(ex, ey);
        const ang = Math.atan2(ey - p0.py, ex - p0.px);
        const head = 4.2;
        ctx.moveTo(ex, ey);
        ctx.lineTo(ex - head * Math.cos(ang - 0.55), ey - head * Math.sin(ang - 0.55));
        ctx.moveTo(ex, ey);
        ctx.lineTo(ex - head * Math.cos(ang + 0.55), ey - head * Math.sin(ang + 0.55));
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  function drawParticles(w, h, dt = 0.016) {
    if (!showParticles || !simData) return;
    const g = simData.geometry;
    const vMax = Math.max(1.0, simData.summary.vena_contracta_velocity_m_s);
    const domainSpan = Math.max(10.0, g.x_outlet_mm - g.x_inlet_mm);
    const maxStep = domainSpan * 0.025;
    const animate = !isPaused && !prefersReducedMotion;
    const buckets = {
      cav: [],
      wake: [],
      fast: [],
      normal: [],
    };
    const bubbles = [];
    const hasVapPockets = Boolean(simData.summary?.is_cavitating || simData.summary?.is_flashing);

    for (const p of particles) {
      p.prevX = p.x;
      p.prevY = p.y;

      const f = sampleField(p.x, p.y);
      const speedRatio = Math.min(1.0, f.vm / vMax);

      if (animate) {
        const visSpeed = 0.22 + 0.78 * Math.pow(speedRatio, 0.55);
        const stepDist = Math.min(maxStep, domainSpan * 0.42 * visSpeed * dt);
        const next = advanceAlongFlow(p.x, p.y, stepDist, p.wakeTicks || 0);
        p.x = next.x;
        p.y = next.y;
        p.age = (p.age || 0) + 1;
        p.wakeTicks = next.wake ? (p.wakeTicks || 0) + 1 : Math.max(0, (p.wakeTicks || 0) - 2);

        if (p.x >= g.x_outlet_mm || p.age > (p.maxAge || 3600)) {
          Object.assign(p, spawnParticle(g, 0.0, Boolean(p.shearSeeded)));
          continue;
        }
        p.trail.push({ x: p.x, y: p.y });
        if (p.trail.length > 6) p.trail.shift();
      }

      const pts = p.trail.length >= 2 ? p.trail : [{ x: p.prevX, y: p.prevY }, { x: p.x, y: p.y }];
      const screenPts = pts.map((pt) => toScreen(pt.x, pt.y, w, h));
      if (f.cell === 3) {
        buckets.cav.push(screenPts);
        if (hasVapPockets && bubbles.length < 40) bubbles.push(screenPts[screenPts.length - 1]);
      } else if (f.cell === 2) {
        buckets.wake.push(screenPts);
      } else if (speedRatio > 0.65) {
        buckets.fast.push(screenPts);
      } else {
        buckets.normal.push(screenPts);
      }
    }

    ctx.save();
    const styles = [
      ["cav", "#a5f3fc", 2.3],
      ["wake", "rgba(196, 181, 253, 0.85)", 1.5],
      ["fast", "rgba(56, 189, 248, 0.92)", 2.0],
      ["normal", "rgba(255, 255, 255, 0.82)", 1.4],
    ];
    for (const [key, strokeStyle, lineWidth] of styles) {
      const trails = buckets[key];
      if (!trails.length) continue;
      ctx.beginPath();
      for (const tPts of trails) {
        ctx.moveTo(tPts[0].px, tPts[0].py);
        for (let k = 1; k < tPts.length; k++) {
          ctx.lineTo(tPts[k].px, tPts[k].py);
        }
      }
      ctx.strokeStyle = strokeStyle;
      ctx.lineWidth = lineWidth;
      ctx.stroke();
    }

    if (bubbles.length) {
      ctx.strokeStyle = "rgba(224, 242, 254, 0.92)";
      ctx.lineWidth = 1.1;
      for (let bIdx = 0; bIdx < bubbles.length; bIdx++) {
        const pt = bubbles[bIdx];
        ctx.beginPath();
        ctx.arc(pt.px, pt.py, 2.0 + (bIdx % 3) * 0.8, 0, Math.PI * 2);
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  function drawCrosshair(canvasCtx, w, h) {
    if (hoverWorldX === null || !simData?.geometry) return;
    const g = simData.geometry;
    if (hoverWorldX < g.x_inlet_mm || hoverWorldX > g.x_outlet_mm) return;
    const p = toScreen(hoverWorldX, 0, w, h);
    canvasCtx.save();
    canvasCtx.strokeStyle = "rgba(248, 250, 252, 0.65)";
    canvasCtx.lineWidth = 1.2;
    canvasCtx.setLineDash([4, 3]);
    canvasCtx.beginPath();
    canvasCtx.moveTo(p.px, 8);
    canvasCtx.lineTo(p.px, h - 8);
    canvasCtx.stroke();
    canvasCtx.restore();
  }

  function renderProfile() {
    if (!profileCanvas || !profileCtx) return;
    const w = profW || 850;
    const h = profH || 126;
    profileCtx.fillStyle = "#090d16";
    profileCtx.fillRect(0, 0, w, h);

    if (!axialProfile || !simData?.geometry) {
      profileCtx.fillStyle = "#64748b";
      profileCtx.font = "11px sans-serif";
      profileCtx.textAlign = "center";
      profileCtx.fillText("Eksenel profil verisi bekleniyor…", w / 2, h / 2 + 4);
      return;
    }

    const g = simData.geometry;
    const padX = 28;
    const padTop = 14;
    const padBot = 18;
    const plotW = w - padX * 2;
    const plotH = h - padTop - padBot;
    const spanX = Math.max(1.0, g.x_outlet_mm - g.x_inlet_mm);
    const xToPx = (xw) => padX + ((xw - g.x_inlet_mm) / spanX) * plotW;
    const pToPy = (pv) => padTop + (1.0 - (pv - axialProfile.pMin) / Math.max(1e-5, axialProfile.pMax - axialProfile.pMin)) * plotH;
    const vToPy = (vv) => padTop + (1.0 - vv / Math.max(1e-5, axialProfile.vMax)) * plotH;

    profileCtx.save();
    profileCtx.strokeStyle = "rgba(51, 80, 109, 0.45)";
    profileCtx.lineWidth = 1;
    for (const frac of [0.25, 0.5, 0.75]) {
      const gy = padTop + plotH * frac;
      profileCtx.beginPath();
      profileCtx.moveTo(padX, gy);
      profileCtx.lineTo(w - padX, gy);
      profileCtx.stroke();
    }

    const tightMarks = Math.abs(xToPx(g.x_vc_mm) - xToPx(g.x_seat_mm)) < 22;
    for (const [xMark, label, col, align] of [
      [g.x_seat_mm, "Sit", "rgba(148, 163, 184, 0.65)", tightMarks ? "right" : "center"],
      [g.x_vc_mm, "VC", "rgba(251, 191, 36, 0.75)", tightMarks ? "left" : "center"],
    ]) {
      const mx = xToPx(xMark);
      profileCtx.save();
      profileCtx.strokeStyle = col;
      profileCtx.setLineDash([3, 3]);
      profileCtx.beginPath();
      profileCtx.moveTo(mx, padTop);
      profileCtx.lineTo(mx, h - padBot);
      profileCtx.stroke();
      profileCtx.setLineDash([]);
      profileCtx.fillStyle = col;
      profileCtx.font = "9px ui-monospace, monospace";
      profileCtx.textAlign = align;
      const lblX = align === "right" ? mx - 3 : (align === "left" ? mx + 3 : mx);
      profileCtx.fillText(label, lblX, h - 5);
      profileCtx.restore();
    }

    const { xs, p, v, pv, isLiquid } = axialProfile;
    if (isLiquid && pv >= axialProfile.pMin && pv <= axialProfile.pMax) {
      const pvY = pToPy(pv);
      profileCtx.save();
      profileCtx.beginPath();
      let started = false;
      for (let i = 0; i < xs.length; i++) {
        if (p[i] <= pv) {
          const px = xToPx(xs[i]);
          const py = pToPy(p[i]);
          if (!started) {
            profileCtx.moveTo(px, pvY);
            started = true;
          }
          profileCtx.lineTo(px, py);
        } else if (started) {
          profileCtx.lineTo(xToPx(xs[i - 1]), pvY);
          started = false;
        }
      }
      if (started) profileCtx.lineTo(xToPx(xs[xs.length - 1]), pvY);
      profileCtx.closePath();
      profileCtx.fillStyle = "rgba(239, 68, 68, 0.25)";
      profileCtx.fill();

      profileCtx.strokeStyle = "rgba(239, 68, 68, 0.85)";
      profileCtx.lineWidth = 1.2;
      profileCtx.setLineDash([4, 3]);
      profileCtx.beginPath();
      profileCtx.moveTo(padX, pvY);
      profileCtx.lineTo(w - padX, pvY);
      profileCtx.stroke();
      profileCtx.setLineDash([]);
      profileCtx.fillStyle = "#fca5a5";
      profileCtx.font = "9px ui-monospace, monospace";
      profileCtx.textAlign = "left";
      profileCtx.fillText(`Pv ${pv.toFixed(2)}`, padX + 4, Math.max(11, pvY - 3));
      profileCtx.restore();
    }

    profileCtx.beginPath();
    for (let i = 0; i < xs.length; i++) {
      const px = xToPx(xs[i]);
      const py = pToPy(p[i]);
      if (i === 0) profileCtx.moveTo(px, py);
      else profileCtx.lineTo(px, py);
    }
    profileCtx.strokeStyle = "#f59e0b";
    profileCtx.lineWidth = 2.0;
    profileCtx.stroke();
    profileCtx.lineTo(xToPx(xs[xs.length - 1]), h - padBot);
    profileCtx.lineTo(xToPx(xs[0]), h - padBot);
    profileCtx.closePath();
    const gradP = profileCtx.createLinearGradient(0, padTop, 0, h - padBot);
    gradP.addColorStop(0, "rgba(245, 158, 11, 0.22)");
    gradP.addColorStop(1, "rgba(245, 158, 11, 0.0)");
    profileCtx.fillStyle = gradP;
    profileCtx.fill();

    profileCtx.beginPath();
    for (let i = 0; i < xs.length; i++) {
      const px = xToPx(xs[i]);
      const py = vToPy(v[i]);
      if (i === 0) profileCtx.moveTo(px, py);
      else profileCtx.lineTo(px, py);
    }
    profileCtx.strokeStyle = "#38bdf8";
    profileCtx.lineWidth = 1.6;
    profileCtx.setLineDash([5, 3]);
    profileCtx.stroke();
    profileCtx.setLineDash([]);

    profileCtx.font = "9px ui-monospace, monospace";
    profileCtx.fillStyle = "#fbbf24";
    profileCtx.textAlign = "left";
    profileCtx.fillText(`${axialProfile.pMax.toFixed(1)} bar`, 4, padTop + 7);
    profileCtx.fillText(`${axialProfile.pMin.toFixed(1)}`, 4, h - padBot);

    profileCtx.fillStyle = "#7dd3fc";
    profileCtx.textAlign = "right";
    profileCtx.fillText(`${axialProfile.vMax.toFixed(1)} m/s`, w - 4, padTop + 7);
    profileCtx.fillText("0", w - 4, h - padBot);

    drawCrosshair(profileCtx, w, h);
    profileCtx.restore();
  }

  function renderRadialProfile() {
    if (!radialCanvas || !radialCtx) return;
    const w = radW || 230;
    const h = radH || 126;
    radialCtx.fillStyle = "#090d16";
    radialCtx.fillRect(0, 0, w, h);

    if (!simData?.grid || !simData?.geometry) {
      radialCtx.fillStyle = "#64748b";
      radialCtx.font = "10px sans-serif";
      radialCtx.textAlign = "center";
      radialCtx.fillText("u(r) bekleniyor…", w / 2, h / 2 + 4);
      return;
    }

    const { xs, ys, nx, ny, u, cell_type } = simData.grid;
    const g = simData.geometry;
    const targetX = hoverWorldX !== null ? hoverWorldX : g.x_vc_mm;
    const spanX = Math.max(1e-6, xs[nx - 1] - xs[0]);
    const colI = Math.min(nx - 1, Math.max(0, Math.round(((targetX - xs[0]) / spanX) * (nx - 1))));
    if (radialXLabel) {
      radialXLabel.textContent = hoverWorldX !== null
        ? `X=${xs[colI].toFixed(1)}mm`
        : `VC (${xs[colI].toFixed(1)})`;
    }

    let uMin = 0;
    let uMax = 1;
    for (let j = 0; j < ny; j++) {
      if (cell_type[j][colI] !== 0) {
        const uv = u[j][colI];
        if (uv < uMin) uMin = uv;
        if (uv > uMax) uMax = uv;
      }
    }
    const uSpan = Math.max(1.0, uMax - uMin);
    const padL = 10;
    const padR = 10;
    const padT = 14;
    const padB = 18;
    const plotW = Math.max(10, w - padL - padR);
    const plotH = Math.max(10, h - padT - padB);
    const ySpan = Math.max(1e-6, ys[ny - 1] - ys[0]);
    const yToPy = (yw) => padT + (1.0 - (yw - ys[0]) / ySpan) * plotH;
    const uToPx = (uv) => padL + ((uv - uMin) / uSpan) * plotW;
    const xZero = uToPx(0);

    radialCtx.save();
    for (let j = 0; j < ny - 1; j++) {
      const pyA = yToPy(ys[j + 1]);
      const pyB = yToPy(ys[j]);
      const rowH = Math.max(1, pyB - pyA + 0.5);
      if (cell_type[j][colI] === 0 && cell_type[j + 1][colI] === 0) {
        radialCtx.fillStyle = "rgba(51, 65, 85, 0.42)";
        radialCtx.fillRect(padL, pyA, plotW, rowH);
        continue;
      }
      if (cell_type[j][colI] !== 0) {
        const pxU = uToPx(u[j][colI]);
        const isRev = u[j][colI] < 0;
        radialCtx.fillStyle = isRev ? "rgba(192, 132, 252, 0.36)" : "rgba(56, 189, 248, 0.28)";
        radialCtx.fillRect(Math.min(xZero, pxU), pyA, Math.max(1, Math.abs(pxU - xZero)), rowH);
      }
    }

    radialCtx.strokeStyle = "rgba(148, 163, 184, 0.55)";
    radialCtx.lineWidth = 1;
    radialCtx.setLineDash([3, 3]);
    radialCtx.beginPath();
    radialCtx.moveTo(xZero, padT);
    radialCtx.lineTo(xZero, h - padB);
    radialCtx.stroke();
    radialCtx.setLineDash([]);

    for (let j = 0; j < ny - 1; j++) {
      if (cell_type[j][colI] === 0 || cell_type[j + 1][colI] === 0) continue;
      const u0 = u[j][colI];
      const u1 = u[j + 1][colI];
      radialCtx.strokeStyle = (u0 < 0 || u1 < 0) ? "#c084fc" : "#38bdf8";
      radialCtx.lineWidth = 1.8;
      radialCtx.beginPath();
      radialCtx.moveTo(uToPx(u0), yToPy(ys[j]));
      radialCtx.lineTo(uToPx(u1), yToPy(ys[j + 1]));
      radialCtx.stroke();
    }

    radialCtx.font = "9px ui-monospace, monospace";
    radialCtx.fillStyle = uMin < -0.05 ? "#c084fc" : "#94a3b8";
    radialCtx.textAlign = "left";
    radialCtx.fillText(`${uMin.toFixed(1)}`, padL, h - 5);
    radialCtx.fillStyle = "#94a3b8";
    radialCtx.textAlign = "center";
    radialCtx.fillText("0", xZero, h - 5);
    radialCtx.fillStyle = "#7dd3fc";
    radialCtx.textAlign = "right";
    radialCtx.fillText(`${uMax.toFixed(1)} m/s`, w - padR, h - 5);
    radialCtx.restore();
  }

  let isVisible = true;
  let io = null;
  if (typeof IntersectionObserver !== "undefined") {
    io = new IntersectionObserver(([entry]) => {
      isVisible = Boolean(entry?.isIntersecting);
      if (isVisible) scheduleFrame();
    });
    io.observe(canvas);
  }

  function scheduleFrame() {
    if (!animId && isVisible && !document.hidden) {
      animId = requestAnimationFrame(renderFrame);
    }
  }

  function renderFrame(ts = 0) {
    animId = 0;
    if (document.hidden || !isVisible || !canvas.offsetParent) {
      lastFrameTs = 0;
      return;
    }

    const dt = lastFrameTs && ts ? Math.min(0.05, Math.max(0.001, (ts - lastFrameTs) / 1000)) : 0.016;
    if (ts) lastFrameTs = ts;

    const w = cachedW || 850;
    const h = cachedH || 340;
    if (w !== lastW || h !== lastH) {
      heatmapDirty = true;
      lastW = w;
      lastH = h;
    }

    ctx.fillStyle = "#090d16";
    ctx.fillRect(0, 0, w, h);

    if (simData?.grid) {
      if (heatmapDirty) {
        renderHeatmapOffscreen();
      }
      const grid = simData.grid;
      const topLeft = toScreen(grid.xs[0], grid.ys[grid.ny - 1], w, h);
      const botRight = toScreen(grid.xs[grid.nx - 1], grid.ys[0], w, h);
      ctx.save();
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(
        offscreenCanvas,
        topLeft.px,
        topLeft.py,
        Math.max(1, botRight.px - topLeft.px),
        Math.max(1, botRight.py - topLeft.py),
      );
      ctx.restore();
      drawStreamlines(w, h);
      drawVortices(w, h);
      drawShockDiamonds(w, h);
      drawGeometry(w, h);
      drawVectors(w, h);
      drawParticles(w, h, dt);
      drawCrosshair(ctx, w, h);
      if (showParticles && !isPaused && !prefersReducedMotion) {
        scheduleFrame();
      }
    } else {
      ctx.save();
      ctx.fillStyle = "#64748b";
      ctx.font = "13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("Hesaplama bekleniyor…", w / 2, h / 2);
      ctx.restore();
    }
  }

  function setHudLines(px, py, w, h, lines, cellName, zoneColor) {
    if (!hud) return;
    const frag = document.createDocumentFragment();
    for (const [label, text] of lines) {
      const div = document.createElement("div");
      const b = document.createElement("b");
      b.textContent = label;
      div.append(b, document.createTextNode(` ${text}`));
      frag.appendChild(div);
    }
    const zoneEl = document.createElement("div");
    zoneEl.style.color = zoneColor;
    zoneEl.style.fontSize = "0.75rem";
    zoneEl.style.fontWeight = "600";
    zoneEl.style.marginTop = "2px";
    zoneEl.textContent = cellName;
    frag.appendChild(zoneEl);
    hud.replaceChildren(frag);
    hud.hidden = false;
    const hudW = hud.offsetWidth || 240;
    const hudH = hud.offsetHeight || 100;
    hud.style.left = `${Math.min(Math.max(8, w - hudW - 8), Math.max(8, px + 12))}px`;
    hud.style.top = `${Math.min(Math.max(8, h - hudH - 8), Math.max(8, py + 12))}px`;
  }

  function handleMouseMove(evt) {
    if (!simData?.geometry || !simData?.grid || !hud) return;
    const rect = canvas.getBoundingClientRect();
    const px = evt.clientX - rect.left;
    const py = evt.clientY - rect.top;
    const w = rect.width;
    const h = rect.height;

    const { x, y } = toWorld(px, py, w, h);
    const { xs, ys } = simData.grid;
    if (x < xs[0] || x > xs[xs.length - 1] || y < ys[0] || y > ys[ys.length - 1]) {
      hoverWorldX = null;
      hud.hidden = true;
      renderProfile();
      renderRadialProfile();
      if (isPaused || prefersReducedMotion || !showParticles) scheduleFrame();
      return;
    }

    hoverWorldX = x;
    const f = sampleField(x, y);
    const g = simData.geometry;
    const xFlangeIn = g.x_flange_in_mm ?? (-0.45 * g.dn_mm);
    const xFlangeOut = g.x_flange_out_mm ?? (0.55 * g.dn_mm);

    let cellName = "Serbest Boru Akışı";
    let zoneColor = "#34d399";
    if (f.cell === 0) {
      cellName = "Çeper / Klape Katı Metali";
      zoneColor = "#94a3b8";
    } else if (f.cell === 3) {
      cellName = "Kavitasyon Buhar Çekirdeği (P ≤ Pv)";
      zoneColor = "#67e8f9";
    } else if (f.cell === 2) {
      cellName = "Türbülanslı Sirkülasyon Girdabı (Wake)";
      zoneColor = "#c084fc";
    } else if (x < xFlangeIn) {
      cellName = "Giriş / Redüksiyon Akışı (D1→DN)";
      zoneColor = "#38bdf8";
    } else if (x >= xFlangeIn && x <= xFlangeOut) {
      cellName = "Vana Boğazı / Vena Contracta Jeti";
      zoneColor = "#fbbf24";
    } else {
      cellName = "Difüzör / Çıkış Borusu (DN→D2)";
      zoneColor = "#34d399";
    }

    setHudLines(
      px,
      py,
      w,
      h,
      [
        ["Konum:", `X = ${x.toFixed(1)} mm | r = ${Math.abs(y).toFixed(1)} mm`],
        ["Hız:", `${f.vm.toFixed(1)} m/s (u: ${f.u >= 0 ? "+" : ""}${f.u.toFixed(1)}, v: ${f.v >= 0 ? "+" : ""}${f.v.toFixed(1)})`],
        ["Basınç:", `${f.p.toFixed(3)} bar(a) | Mach: ${f.m.toFixed(2)}`],
      ],
      cellName,
      zoneColor,
    );
    renderProfile();
    renderRadialProfile();
    if (isPaused || prefersReducedMotion || !showParticles) scheduleFrame();
  }

  function handleMouseLeave() {
    hoverWorldX = null;
    if (hud) hud.hidden = true;
    renderProfile();
    renderRadialProfile();
    if (isPaused || prefersReducedMotion || !showParticles) scheduleFrame();
  }

  function handleProfileMove(evt) {
    if (!profileCanvas || !axialProfile || !simData?.geometry) return;
    const rect = profileCanvas.getBoundingClientRect();
    const px = evt.clientX - rect.left;
    const g = simData.geometry;
    const { x } = toWorld(px, rect.height * 0.5, rect.width, rect.height);
    if (x < g.x_inlet_mm || x > g.x_outlet_mm) {
      handleMouseLeave();
      return;
    }
    hoverWorldX = x;
    const xs = axialProfile.xs;
    const idx = Math.min(xs.length - 1, Math.max(0, Math.round(((x - xs[0]) / Math.max(1e-6, xs[xs.length - 1] - xs[0])) * (xs.length - 1))));
    const pVal = axialProfile.p[idx];
    const vVal = axialProfile.v[idx];
    const pMain = toScreen(x, 0, cachedW, cachedH);
    setHudLines(
      pMain.px,
      cachedH * 0.5,
      cachedW,
      cachedH,
      [
        ["Kesit Konumu:", `X = ${x.toFixed(1)} mm`],
        ["Min. Statik Basınç:", `${pVal.toFixed(3)} bar(a)`],
        ["Maks. Eksenel Hız:", `${vVal.toFixed(1)} m/s`],
      ],
      "Eksenel Profil İmleci",
      "#38bdf8",
    );
    renderProfile();
    renderRadialProfile();
    if (isPaused || prefersReducedMotion || !showParticles) scheduleFrame();
  }

  canvas.addEventListener("mousemove", handleMouseMove);
  canvas.addEventListener("mouseleave", handleMouseLeave);
  if (profileCanvas) {
    profileCanvas.addEventListener("mousemove", handleProfileMove);
    profileCanvas.addEventListener("mouseleave", handleMouseLeave);
  }

  const handleLayerChange = (e) => {
    activeLayer = e.target.value;
    heatmapDirty = true;
    updateColorbar();
    scheduleFrame();
  };
  if (layerSel) layerSel.addEventListener("change", handleLayerChange);

  const handlePartChange = (e) => {
    showParticles = e.target.checked;
    lastFrameTs = 0;
    scheduleFrame();
  };
  if (partCheck) partCheck.addEventListener("change", handlePartChange);

  const handleStreamChange = (e) => {
    showStreamlines = e.target.checked;
    scheduleFrame();
  };
  if (streamCheck) streamCheck.addEventListener("change", handleStreamChange);

  const handleVecChange = (e) => {
    showVectors = e.target.checked;
    scheduleFrame();
  };
  if (vecCheck) vecCheck.addEventListener("change", handleVecChange);

  const handlePlayToggle = () => {
    isPaused = !isPaused;
    if (playBtn) {
      playBtn.setAttribute("aria-pressed", String(isPaused));
      playBtn.textContent = isPaused ? "▶ Oynat" : "⏸ Duraklat";
    }
    lastFrameTs = 0;
    scheduleFrame();
  };
  if (playBtn) playBtn.addEventListener("click", handlePlayToggle);

  const handleExportPng = () => {
    if (!simData?.summary) return;
    const scale = cachedDpr || 1;
    const headerH = 38;
    const outW = canvas.width;
    const profExportH = profileCanvas ? profileCanvas.height : 0;
    const outH = Math.round(headerH * scale) + canvas.height + profExportH;

    const exp = document.createElement("canvas");
    exp.width = outW;
    exp.height = outH;
    const ectx = exp.getContext("2d");
    ectx.fillStyle = "#090d16";
    ectx.fillRect(0, 0, outW, outH);

    const s = simData.summary;
    ectx.save();
    ectx.scale(scale, scale);
    ectx.fillStyle = "#e2e8f0";
    ectx.font = "600 13px sans-serif";
    ectx.fillText(`2D CFD Akış Kesiti — Vana: ${(s.valve_type || "globe").toUpperCase()} | DN${Math.round(simData.geometry?.dn_mm || 0)}`, 14, 17);
    ectx.fillStyle = "#94a3b8";
    ectx.font = "11px ui-monospace, monospace";
    ectx.fillText(`V1=${s.inlet_velocity_m_s} m/s  V_vc=${s.vena_contracta_velocity_m_s} m/s  P_vc=${s.p_vc_bar} bar  Mach=${s.max_mach}`, 14, 32);
    ectx.restore();

    const yCanvas = Math.round(headerH * scale);
    ectx.drawImage(canvas, 0, yCanvas);
    if (profileCanvas && profExportH > 0) {
      ectx.drawImage(profileCanvas, 0, yCanvas + canvas.height);
    }

    const link = document.createElement("a");
    link.href = exp.toDataURL("image/png");
    link.download = `flow_2d_cfd_${s.valve_type || "globe"}.png`;
    link.click();
  };
  if (pngBtn) pngBtn.addEventListener("click", handleExportPng);

  const handleVisibility = () => {
    if (document.hidden) lastFrameTs = 0;
    else if (isVisible) scheduleFrame();
  };
  document.addEventListener("visibilitychange", handleVisibility);

  const handleResize = () => {
    syncCanvasSize();
    renderProfile();
    renderRadialProfile();
    scheduleFrame();
  };
  window.addEventListener("resize", handleResize);

  scheduleFrame();
  renderProfile();
  renderRadialProfile();

  return {
    update(data) {
      simData = data;
      heatmapDirty = true;
      lastFrameTs = 0;
      initParticles(280);
      buildStreamlines();
      buildAxialProfile();
      updateColorbar();
      renderProfile();
      renderRadialProfile();
      if (shockChip) {
        shockChip.hidden = !(Array.isArray(data?.geometry?.shock_nodes) && data.geometry.shock_nodes.length > 0);
      }
      scheduleFrame();
      if (data?.summary) {
        const s = data.summary;
        const setTxt = (id, val) => {
          const el = document.getElementById(id);
          if (el) el.textContent = val;
        };
        setTxt("f2d-v1", `${s.inlet_velocity_m_s} m/s`);
        setTxt("f2d-vt", `${s.throat_velocity_m_s} m/s`);
        setTxt("f2d-vvc", `${s.vena_contracta_velocity_m_s} m/s`);
        setTxt("f2d-v2", `${s.outlet_velocity_m_s} m/s`);
        setTxt("f2d-pvc", `${s.p_vc_bar} bar`);
        setTxt("f2d-mach", `${Number(s.max_mach ?? 0).toFixed(2)}`);

        const reVal = Number(s.reynolds_inlet ?? 0);
        const reStr = reVal >= 1e4 ? `${(reVal / 1e4).toFixed(1)}×10⁴` : Math.round(reVal).toLocaleString("tr-TR");
        const reRegime = reVal < 2300 ? "Lam." : (reVal < 4000 ? "Geçiş" : "Türb.");
        setTxt("f2d-re", `${reStr} (${reRegime})`);

        if (profPvLeg) {
          profPvLeg.hidden = (s.fluid_type || "liquid") !== "liquid";
        }

        let cavStatus = "Normal Subkritik";
        let cavColor = "#22c55e";
        if (s.is_flashing) {
          cavStatus = "Flashing (İki Faz)";
          cavColor = "#f97316";
        } else if (s.is_cavitating) {
          cavStatus = "Kavitasyon Riski";
          cavColor = "#ef4444";
        } else if (s.is_choked) {
          cavStatus = "Choked (Sonik)";
          cavColor = "#eab308";
        }
        const badge = document.getElementById("f2d-cav");
        if (badge) {
          badge.textContent = cavStatus;
          badge.style.color = cavColor;
        }
      }
    },
    destroy() {
      if (animId) cancelAnimationFrame(animId);
      if (io) io.disconnect();
      if (ro) ro.disconnect();
      canvas.removeEventListener("mousemove", handleMouseMove);
      canvas.removeEventListener("mouseleave", handleMouseLeave);
      if (profileCanvas) {
        profileCanvas.removeEventListener("mousemove", handleProfileMove);
        profileCanvas.removeEventListener("mouseleave", handleMouseLeave);
      }
      if (layerSel) layerSel.removeEventListener("change", handleLayerChange);
      if (partCheck) partCheck.removeEventListener("change", handlePartChange);
      if (streamCheck) streamCheck.removeEventListener("change", handleStreamChange);
      if (vecCheck) vecCheck.removeEventListener("change", handleVecChange);
      if (playBtn) playBtn.removeEventListener("click", handlePlayToggle);
      if (pngBtn) pngBtn.removeEventListener("click", handleExportPng);
      document.removeEventListener("visibilitychange", handleVisibility);
      window.removeEventListener("resize", handleResize);
    },
  };
}

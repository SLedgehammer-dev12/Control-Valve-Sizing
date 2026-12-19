/**
 * High-Resolution 2D Axial Flow Simulation Viewer for Control Valves & Piping.
 * Renders high-fidelity cross-sectional velocity/pressure heatmaps with offscreen caching
 * and 60 FPS multi-streamline particle advection.
 */

export function createFlow2DViewer(canvasId = "flow2d-canvas", hudId = "flow2d-hud") {
  const canvas = document.getElementById(canvasId);
  const hud = document.getElementById(hudId);
  if (!canvas) return null;

  const ctx = canvas.getContext("2d");
  const offscreenCanvas = document.createElement("canvas");
  const offscreenCtx = offscreenCanvas.getContext("2d");

  const layerSel = document.getElementById("flow2d-layer");
  const partCheck = document.getElementById("flow2d-particles");
  const prefersReducedMotion = typeof window !== "undefined" && Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);

  let simData = null;
  let activeLayer = layerSel?.value || "velocity";
  let showParticles = partCheck ? Boolean(partCheck.checked) : true;
  let particles = [];
  let animId = null;
  let lastFrameTs = 0;
  let heatmapDirty = true;
  let heatmapImgData = null;
  let lastW = 0;
  let lastH = 0;
  let cachedDpr = Math.min(window.devicePixelRatio || 1, 2);
  let cachedW = 850;
  let cachedH = 340;

  function syncCanvasSize() {
    const rect = canvas.getBoundingClientRect();
    cachedDpr = Math.min(window.devicePixelRatio || 1, 2);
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
    return { w: cachedW, h: cachedH, dpr: cachedDpr };
  }

  let ro = null;
  if (typeof ResizeObserver !== "undefined") {
    ro = new ResizeObserver(() => {
      syncCanvasSize();
      scheduleFrame();
    });
    ro.observe(canvas);
  }
  syncCanvasSize();

  function initParticles(count = 280) {
    particles = [];
    if (!simData?.geometry) return;
    const g = simData.geometry;
    for (let k = 0; k < count; k++) {
      particles.push(spawnParticle(g, Math.random()));
    }
  }

  function spawnParticle(g, progress = 0.0) {
    const r1 = g.d1_mm / 2.0;
    const xIn = g.x_inlet_mm;
    const xOut = g.x_outlet_mm;
    let x = xIn + (xOut - xIn) * progress;
    let y = (Math.random() * 1.84 - 0.92) * (r1 * 0.88);
    if (simData?.grid) {
      for (let attempt = 0; attempt < 12; attempt++) {
        const candX = xIn + (xOut - xIn) * progress;
        const candY = (Math.random() * 1.84 - 0.92) * (r1 * 0.88);
        if (sampleField(candX, candY).cell !== 0) {
          x = candX;
          y = candY;
          break;
        }
      }
    }
    return {
      x,
      y,
      life: Math.random() * 120,
      maxLife: 90 + Math.random() * 110,
      prevX: x,
      prevY: y,
    };
  }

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

    const fx = ((x - xs[0]) / (xs[nx - 1] - xs[0])) * (nx - 1);
    const fy = ((y - ys[0]) / (ys[ny - 1] - ys[0])) * (ny - 1);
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
    if (t >= 0.92) return [239, 68, 68, 255];
    if (t >= 0.75) return [249, 115, 22, 255];
    if (t >= 0.5) return [234, 179, 8, 255];
    return [34, Math.round(130 + t * 125), 245, 255];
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

    let minVal = 0;
    let maxVal = 1;
    if (activeLayer === "velocity") {
      minVal = 0;
      maxVal = simData.summary.vena_contracta_velocity_m_s * 1.05;
    } else if (activeLayer === "pressure") {
      minVal = simData.summary.min_pressure_bar;
      maxVal = simData.summary.p1_bar;
    } else {
      minVal = 0;
      maxVal = Math.max(1.0, simData.summary.max_mach);
    }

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
        } else if (cType === 3) {
          buf[idx] = 165;
          buf[idx + 1] = 243;
          buf[idx + 2] = 252;
          buf[idx + 3] = 235;
        } else {
          const [r, g, b, a] = getColormapRgba(valRow[i], minVal, maxVal, activeLayer);
          buf[idx] = r;
          buf[idx + 1] = g;
          buf[idx + 2] = b;
          buf[idx + 3] = a;
        }
      }
    }
    offscreenCtx.putImageData(heatmapImgData, 0, 0);
    heatmapDirty = false;
  }

  function drawGeometry(w, h) {
    const g = simData.geometry;

    // Centerline
    ctx.beginPath();
    ctx.setLineDash([5, 5]);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.40)";
    ctx.lineWidth = 1;
    const c0 = toScreen(g.x_inlet_mm, 0, w, h);
    const c1 = toScreen(g.x_outlet_mm, 0, w, h);
    ctx.moveTo(c0.px, c0.py);
    ctx.lineTo(c1.px, c1.py);
    ctx.stroke();
    ctx.setLineDash([]);

    // Solid Pipe Walls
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
      ctx.fillStyle = "rgba(7, 17, 31, 0.80)";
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
      strokePoly(g.plug, "#fbbf24", "rgba(217, 119, 6, 0.92)");

      drawValvePairLabels("V-Port Segment", "Asimetrik Jet", "#fbbf24");

    } else if (vType === "angle_cage") {
      strokePoly(g.seat_top, "#a855f7", "rgba(88, 28, 135, 0.90)");
      strokePoly(g.seat_bottom, "#a855f7", "rgba(88, 28, 135, 0.90)");
      strokePoly(g.plug, "#f43f5e", "rgba(225, 29, 72, 0.92)");

      drawValvePairLabels("Kafes Trim", "Dağıtık Mikro-Jet", "#c084fc");

    } else {
      // Globe
      strokePoly(g.seat_top, "#94a3b8", "rgba(51, 65, 85, 0.96)");
      strokePoly(g.seat_bottom, "#94a3b8", "rgba(51, 65, 85, 0.96)");
      strokePoly(g.plug, "#f87171", "rgba(71, 85, 105, 0.98)");

      drawValvePairLabels("Sit Boğazı", "Vena Contracta", "#cbd5e1");
    }

    // Dimension callouts showing pipe and valve diameters to scale
    const smallFont = "10px ui-monospace, monospace";
    const pInTop = toScreen(g.x_inlet_mm, g.d1_mm / 2, w, h);
    drawLabelPill(`D1: ⌀${Math.round(g.d1_mm)}mm`, pInTop.px + 4, Math.max(16, pInTop.py - 6), "#e2e8f0", "left", smallFont);

    const pValveTop = toScreen(g.x_seat_mm, g.dn_mm / 2, w, h);
    drawLabelPill(`Vana: DN${Math.round(g.dn_mm)}`, pValveTop.px, Math.max(16, pValveTop.py - 6), "#e2e8f0", "center", smallFont);

    const pOutTop = toScreen(g.x_outlet_mm, g.d2_mm / 2, w, h);
    drawLabelPill(`D2: ⌀${Math.round(g.d2_mm)}mm`, pOutTop.px - 4, Math.max(16, pOutTop.py - 6), "#e2e8f0", "right", smallFont);

    if (Math.abs(g.d1_mm - g.dn_mm) > 1.0) {
      const redText = g.d1_mm > g.dn_mm ? "Redüksiyon (D1→DN)" : "Genişletici (D1→DN)";
      const pMidIn = toScreen((g.x_inlet_mm + g.x_seat_mm) * 0.5, (g.d1_mm + g.dn_mm) * 0.26, w, h);
      drawLabelPill(redText, pMidIn.px, Math.max(32, pMidIn.py - 4), "#e2e8f0", "center", smallFont);
    }

    if (Math.abs(g.d2_mm - g.dn_mm) > 1.0) {
      const expText = g.d2_mm > g.dn_mm ? "Genişletici (DN→D2)" : "Redüksiyon (DN→D2)";
      const pMidOut = toScreen((g.x_outlet_mm + g.x_vc_mm) * 0.5, (g.d2_mm + g.dn_mm) * 0.26, w, h);
      drawLabelPill(expText, pMidOut.px, Math.max(32, pMidOut.py - 4), "#e2e8f0", "center", smallFont);
    }
  }

  function drawParticles(w, h, dt = 0.016) {
    if (!showParticles || !simData) return;
    const g = simData.geometry;
    const vMax = Math.max(1.0, simData.summary.vena_contracta_velocity_m_s);
    const domainSpan = Math.max(10.0, g.x_outlet_mm - g.x_inlet_mm);
    const speedScale = (domainSpan / vMax) * 0.45;
    const maxStep = domainSpan * 0.04;
    const buckets = {
      cav: [],
      wake: [],
      fast: [],
      normal: [],
    };

    for (const p of particles) {
      p.prevX = p.x;
      p.prevY = p.y;

      const f = sampleField(p.x, p.y);
      if (f.cell === 0) {
        Object.assign(p, spawnParticle(g, 0.0));
        continue;
      }

      if (!prefersReducedMotion) {
        let dx = f.u * dt * speedScale;
        let dy = f.v * dt * speedScale;
        const step = Math.hypot(dx, dy);
        if (step > maxStep && step > 0) {
          const factor = maxStep / step;
          dx *= factor;
          dy *= factor;
        }
        p.x += dx;
        p.y += dy;
        p.life += 1;

        if (p.x > g.x_outlet_mm || p.life > p.maxLife) {
          Object.assign(p, spawnParticle(g, 0.0));
          continue;
        }
      }

      const p0 = toScreen(p.prevX, p.prevY, w, h);
      const p1 = toScreen(p.x, p.y, w, h);
      const speedRatio = Math.min(1.0, f.vm / vMax);
      const seg = [p0.px, p0.py, p1.px, p1.py];
      if (f.cell === 3) buckets.cav.push(seg);
      else if (f.cell === 2) buckets.wake.push(seg);
      else if (speedRatio > 0.65) buckets.fast.push(seg);
      else buckets.normal.push(seg);
    }

    ctx.save();
    const styles = [
      ["cav", "#a5f3fc", 2.4],
      ["wake", "rgba(165, 180, 252, 0.85)", 1.4],
      ["fast", "rgba(56, 189, 248, 0.95)", 2.0],
      ["normal", "rgba(255, 255, 255, 0.85)", 1.4],
    ];
    for (const [key, strokeStyle, lineWidth] of styles) {
      const segs = buckets[key];
      if (!segs.length) continue;
      ctx.beginPath();
      for (const [x0, y0, x1, y1] of segs) {
        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);
      }
      ctx.strokeStyle = strokeStyle;
      ctx.lineWidth = lineWidth;
      ctx.stroke();
    }
    ctx.restore();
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
      drawGeometry(w, h);
      drawParticles(w, h, dt);
      if (showParticles && !prefersReducedMotion) {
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
      hud.hidden = true;
      return;
    }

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

    const makeHudLine = (label, text) => {
      const div = document.createElement("div");
      const b = document.createElement("b");
      b.textContent = label;
      div.append(b, document.createTextNode(` ${text}`));
      return div;
    };
    const zoneEl = document.createElement("div");
    zoneEl.style.color = zoneColor;
    zoneEl.style.fontSize = "0.75rem";
    zoneEl.style.fontWeight = "600";
    zoneEl.style.marginTop = "2px";
    zoneEl.textContent = cellName;
    hud.replaceChildren(
      makeHudLine("Konum:", `X = ${x.toFixed(1)} mm | r = ${Math.abs(y).toFixed(1)} mm`),
      makeHudLine("Hız:", `${f.vm.toFixed(1)} m/s (u: ${f.u >= 0 ? "+" : ""}${f.u.toFixed(1)}, v: ${f.v >= 0 ? "+" : ""}${f.v.toFixed(1)})`),
      makeHudLine("Basınç:", `${f.p.toFixed(3)} bar(a) | Mach: ${f.m.toFixed(2)}`),
      zoneEl,
    );
    hud.hidden = false;
    const hudW = hud.offsetWidth || 240;
    const hudH = hud.offsetHeight || 100;
    hud.style.left = `${Math.min(Math.max(8, w - hudW - 8), Math.max(8, px + 12))}px`;
    hud.style.top = `${Math.min(Math.max(8, h - hudH - 8), Math.max(8, py + 12))}px`;
  }

  function handleMouseLeave() {
    if (hud) hud.hidden = true;
  }

  canvas.addEventListener("mousemove", handleMouseMove);
  canvas.addEventListener("mouseleave", handleMouseLeave);

  const handleLayerChange = (e) => {
    activeLayer = e.target.value;
    heatmapDirty = true;
    scheduleFrame();
  };
  if (layerSel) layerSel.addEventListener("change", handleLayerChange);

  const handlePartChange = (e) => {
    showParticles = e.target.checked;
    lastFrameTs = 0;
    scheduleFrame();
  };
  if (partCheck) partCheck.addEventListener("change", handlePartChange);

  const handleVisibility = () => {
    if (document.hidden) lastFrameTs = 0;
    else if (isVisible) scheduleFrame();
  };
  document.addEventListener("visibilitychange", handleVisibility);
  window.addEventListener("resize", scheduleFrame);

  // Initial render
  scheduleFrame();

  return {
    update(data) {
      simData = data;
      heatmapDirty = true;
      lastFrameTs = 0;
      initParticles(280);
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
      if (layerSel) layerSel.removeEventListener("change", handleLayerChange);
      if (partCheck) partCheck.removeEventListener("change", handlePartChange);
      document.removeEventListener("visibilitychange", handleVisibility);
      window.removeEventListener("resize", scheduleFrame);
    },
  };
}

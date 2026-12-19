/**
 * 3D Valve Visual Effects, Studio PBR Materials, Procedural Internal Trim & Live 3D Flow.
 * Pure math/geometry helpers are exported without Three.js dependency for Node unit testing.
 */

export const OUTER_CASING_PARTS = new Set([
  "Gövde",
  "Giriş",
  "Çıkış",
  "Giriş flanşı",
  "Çıkış flanşı",
  "Bonnet",
  "Aktüatör",
]);

export function normalizeValveStyle(valveType) {
  const key = String(valveType || "globe").toLowerCase().trim();
  if (key.includes("butterfly") || key.includes("wafer") || key.includes("lug")) return "butterfly";
  if (key.includes("ball") || key.includes("vport") || key.includes("v-port") || key.includes("eccentric") || key.includes("segment")) {
    return "ball";
  }
  if (key.includes("angle") || key.includes("cage") || key.includes("anti")) return "angle_cage";
  return "globe";
}

export function buildCreasedNormals(positions, indices, creaseAngleDeg = 42) {
  const posArr = positions || [];
  const idxArr = indices || [];
  const triCount = Math.floor(idxArr.length / 3);
  const outPos = new Float32Array(triCount * 9);
  const faceNormals = new Float32Array(triCount * 3);
  const keys = new Array(triCount * 3);
  const buckets = new Map();

  for (let t = 0; t < triCount; t += 1) {
    const i0 = idxArr[t * 3] * 3;
    const i1 = idxArr[t * 3 + 1] * 3;
    const i2 = idxArr[t * 3 + 2] * 3;
    const ax = posArr[i0];
    const ay = posArr[i0 + 1];
    const az = posArr[i0 + 2];
    const bx = posArr[i1];
    const by = posArr[i1 + 1];
    const bz = posArr[i1 + 2];
    const cx = posArr[i2];
    const cy = posArr[i2 + 1];
    const cz = posArr[i2 + 2];

    const base = t * 9;
    outPos[base] = ax;
    outPos[base + 1] = ay;
    outPos[base + 2] = az;
    outPos[base + 3] = bx;
    outPos[base + 4] = by;
    outPos[base + 5] = bz;
    outPos[base + 6] = cx;
    outPos[base + 7] = cy;
    outPos[base + 8] = cz;

    const e1x = bx - ax;
    const e1y = by - ay;
    const e1z = bz - az;
    const e2x = cx - ax;
    const e2y = cy - ay;
    const e2z = cz - az;
    let nx = e1y * e2z - e1z * e2y;
    let ny = e1z * e2x - e1x * e2z;
    let nz = e1x * e2y - e1y * e2x;
    const len = Math.hypot(nx, ny, nz) || 1;
    nx /= len;
    ny /= len;
    nz /= len;
    faceNormals[t * 3] = nx;
    faceNormals[t * 3 + 1] = ny;
    faceNormals[t * 3 + 2] = nz;

    const verts = [
      [ax, ay, az],
      [bx, by, bz],
      [cx, cy, cz],
    ];
    for (let v = 0; v < 3; v += 1) {
      const vi = t * 3 + v;
      const key = `${Math.round(verts[v][0] * 1e4)},${Math.round(verts[v][1] * 1e4)},${Math.round(verts[v][2] * 1e4)}`;
      keys[vi] = key;
      let list = buckets.get(key);
      if (!list) {
        list = [];
        buckets.set(key, list);
      }
      list.push(t);
    }
  }

  const cosThresh = Math.cos((creaseAngleDeg * Math.PI) / 180);
  const outNorm = new Float32Array(triCount * 9);
  for (let t = 0; t < triCount; t += 1) {
    const fnx = faceNormals[t * 3];
    const fny = faceNormals[t * 3 + 1];
    const fnz = faceNormals[t * 3 + 2];
    for (let v = 0; v < 3; v += 1) {
      const neighbors = buckets.get(keys[t * 3 + v]) || [t];
      let sx = 0;
      let sy = 0;
      let sz = 0;
      for (let n = 0; n < neighbors.length; n += 1) {
        const nt = neighbors[n];
        const nnx = faceNormals[nt * 3];
        const nny = faceNormals[nt * 3 + 1];
        const nnz = faceNormals[nt * 3 + 2];
        if (fnx * nnx + fny * nny + fnz * nnz >= cosThresh) {
          sx += nnx;
          sy += nny;
          sz += nnz;
        }
      }
      const sl = Math.hypot(sx, sy, sz) || 1;
      const base = (t * 3 + v) * 3;
      outNorm[base] = sx / sl;
      outNorm[base + 1] = sy / sl;
      outNorm[base + 2] = sz / sl;
    }
  }

  return { positions: outPos, normals: outNorm };
}

export function computeCreasedGeometry(THREE, positions, indices, creaseAngleDeg = 42) {
  const { positions: outPos, normals: outNorm } = buildCreasedNormals(positions, indices, creaseAngleDeg);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(outPos, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(outNorm, 3));
  return geometry;
}

export function sampleStreamlinePoints(valveType, s, openingFrac, laneIdx, laneCount) {
  const style = normalizeValveStyle(valveType);
  const op = Math.max(0.05, Math.min(1.0, Number(openingFrac) || 0.5));
  const count = Math.max(1, Math.round(Number(laneCount) || 7));
  const idx = Math.max(0, Math.min(count - 1, Math.round(Number(laneIdx) || 0)));
  const rel = count === 1 ? 0 : (idx / (count - 1)) * 2 - 1;
  const angle = rel * 2.15;
  const radialScale = count === 1 ? 0 : (0.18 + 0.68 * Math.abs(rel));
  const y0 = Math.sin(angle) * radialScale;
  const z0 = Math.cos(angle * 0.85) * radialScale * (rel === 0 ? 0 : 0.72);

  if (style === "butterfly") {
    const rPipe = 0.44 * s;
    const deflectSign = idx % 2 === 0 ? 1 : -1;
    const deflect = deflectSign * (0.14 + 0.24 * (1 - op)) * s;
    const yD = y0 * rPipe * 0.72 + deflect;
    const zD = z0 * rPipe * 0.72;
    return [
      [-1.58 * s, y0 * rPipe, z0 * rPipe],
      [-1.08 * s, y0 * rPipe * 0.96, z0 * rPipe * 0.96],
      [-0.58 * s, y0 * rPipe * 0.88, z0 * rPipe * 0.90],
      [-0.22 * s, yD * 0.75, zD * 0.92],
      [0.0, yD, zD],
      [0.24 * s, yD * 0.92 + 0.05 * s * Math.cos(angle), zD + 0.05 * s * Math.sin(angle)],
      [0.54 * s, y0 * rPipe * 0.70 + 0.09 * s * deflectSign, z0 * rPipe * 0.75 - 0.06 * s * deflectSign],
      [0.88 * s, y0 * rPipe * 0.82, z0 * rPipe * 0.84],
      [1.22 * s, y0 * rPipe * 0.94, z0 * rPipe * 0.94],
      [1.58 * s, y0 * rPipe, z0 * rPipe],
    ];
  }

  if (style === "ball") {
    const rPipe = 0.36 * s;
    const throatScale = 0.20 + 0.65 * op;
    const yT = y0 * rPipe * throatScale;
    const zT = z0 * rPipe * throatScale;
    const swirl = (idx % 2 === 0 ? 1 : -1) * (1 - op) * 0.08 * s;
    return [
      [-1.95 * s, y0 * rPipe, z0 * rPipe],
      [-1.35 * s, y0 * rPipe * 0.94, z0 * rPipe * 0.94],
      [-0.78 * s, y0 * rPipe * 0.78, z0 * rPipe * 0.78],
      [-0.36 * s, yT * 1.15, zT * 1.15],
      [0.0, yT, zT],
      [0.34 * s, yT * 1.12 + swirl, zT * 1.12 - swirl * 0.7],
      [0.72 * s, y0 * rPipe * 0.72 - swirl * 0.6, z0 * rPipe * 0.74 + swirl * 0.6],
      [1.15 * s, y0 * rPipe * 0.88, z0 * rPipe * 0.88],
      [1.55 * s, y0 * rPipe * 0.96, z0 * rPipe * 0.96],
      [1.95 * s, y0 * rPipe, z0 * rPipe],
    ];
  }

  if (style === "angle_cage") {
    const rPipe = 0.34 * s;
    const zPort = (0.14 + 0.48 * op) * s;
    const sideY = y0 * 0.34 * s;
    return [
      [-2.05 * s, y0 * rPipe, z0 * rPipe],
      [-1.40 * s, y0 * rPipe * 0.92, z0 * rPipe * 0.92],
      [-0.80 * s, y0 * rPipe * 0.82, -0.06 * s + z0 * 0.14 * s],
      [-0.40 * s, y0 * 0.24 * s, -0.14 * s],
      [-0.12 * s, y0 * 0.16 * s, 0.06 * s],
      [0.06 * s, sideY * 0.72, zPort],
      [0.34 * s, sideY * 0.95, zPort * 0.62],
      [0.75 * s, y0 * rPipe * 0.80, 0.10 * s + z0 * rPipe * 0.65],
      [1.35 * s, y0 * rPipe * 0.94, z0 * rPipe * 0.92],
      [2.05 * s, y0 * rPipe, z0 * rPipe],
    ];
  }

  // Globe S-channel path: enters -X, drops into lower gallery, rises through seat/plug throat, exits +X
  const rPipe = 0.34 * s;
  const zThroat = (0.04 + 0.26 * op) * s;
  const yBypass = (idx % 2 === 0 ? 1 : -1) * (0.16 + 0.10 * Math.abs(rel)) * s;
  return [
    [-2.05 * s, y0 * rPipe, z0 * rPipe],
    [-1.35 * s, y0 * rPipe * 0.92, z0 * rPipe * 0.90],
    [-0.78 * s, y0 * rPipe * 0.78, -0.10 * s + z0 * 0.14 * s],
    [-0.40 * s, yBypass * 0.65, -0.24 * s + z0 * 0.08 * s],
    [-0.10 * s, yBypass, zThroat - 0.08 * s],
    [0.10 * s, yBypass * 0.92, zThroat + 0.08 * s],
    [0.42 * s, yBypass * 0.60, 0.22 * s + z0 * 0.10 * s],
    [0.82 * s, y0 * rPipe * 0.76 - yBypass * 0.15, 0.08 * s + z0 * 0.18 * s],
    [1.38 * s, y0 * rPipe * 0.93, z0 * rPipe * 0.92],
    [2.05 * s, y0 * rPipe, z0 * rPipe],
  ];
}

export function computeFlowSpeedFactor(u, openingFrac) {
  const pos = Math.max(0, Math.min(1, Number(u) || 0));
  const op = Math.max(0.05, Math.min(1.0, Number(openingFrac) || 0.5));
  const peak = 1.15 + 1.85 * (1.0 - op);
  return 1.0 + peak * Math.exp(-Math.pow((pos - 0.5) / 0.15, 2));
}

function lerpColor(a, b, t) {
  const u = Math.max(0, Math.min(1, t));
  return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
}

export function flowColorRgb(u, openingFrac, regime = "normal") {
  const pos = Math.max(0, Math.min(1, Number(u) || 0));
  const speedNorm = Math.max(0, Math.min(1, (computeFlowSpeedFactor(pos, openingFrac) - 1.0) / 2.6));
  const cBlue = [0.22, 0.74, 0.97];
  const cCyan = [0.13, 0.86, 0.78];
  const cAmber = [0.96, 0.64, 0.12];
  const cRed = [0.96, 0.28, 0.24];

  if (regime === "danger" && pos >= 0.38 && pos <= 0.78) {
    const heat = Math.exp(-Math.pow((pos - 0.54) / 0.15, 2));
    return lerpColor(cAmber, cRed, heat);
  }
  if (regime === "warn" && pos >= 0.40 && pos <= 0.74) {
    const heat = Math.exp(-Math.pow((pos - 0.52) / 0.15, 2));
    return lerpColor(cCyan, cAmber, 0.45 + 0.55 * heat);
  }
  if (speedNorm < 0.5) {
    return lerpColor(cBlue, cCyan, speedNorm * 2);
  }
  return lerpColor(cCyan, cAmber, (speedNorm - 0.5) * 1.6);
}

export function classifyFlowRegime(resultData) {
  if (!resultData || typeof resultData !== "object") {
    return { level: "normal", label: "Nominal akış", baseSpeed: 0.42 };
  }
  const cavStatus = String(resultData.cavitation_status || "").toLowerCase();
  const isFlashing = Boolean(resultData.is_flashing) || cavStatus.includes("flash");
  const isChoked = Boolean(resultData.is_choked);
  const isCav = Boolean(resultData.is_cavitating) || (cavStatus.includes("kavitasyon") && !cavStatus.includes("yok"));
  const vValve = Number(resultData.velocity?.valve_outlet_m_s ?? resultData.velocity_m_s ?? 0) || 0;
  const speedScale = Math.max(0.32, Math.min(0.95, 0.36 + Math.min(vValve, 40) / 70));

  if (isFlashing) return { level: "danger", label: "Flaşlama / İki Fazlı", baseSpeed: speedScale * 1.2 };
  if (isChoked) return { level: "danger", label: "Tıkanmış (Choked) Akış", baseSpeed: speedScale * 1.22 };
  if (isCav) return { level: "danger", label: "Kavitasyon Riski", baseSpeed: speedScale * 1.15 };
  if (cavStatus.includes("incipient") || cavStatus.includes("başlang")) {
    return { level: "warn", label: "Erken Kavitasyon", baseSpeed: speedScale * 1.05 };
  }
  return { level: "normal", label: "Normal Akış Rejimi", baseSpeed: speedScale };
}

export function createStudioEnvMap(THREE, renderer) {
  try {
    if (typeof THREE.PMREMGenerator !== "function") return null;
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(0x0b1626);
    const panels = [
      { pos: [0, 8, 0], rot: [Math.PI / 2, 0, 0], scale: [14, 14, 1], color: 0xf8fafc, intensity: 3.2 },
      { pos: [8, 4, 6], rot: [0, -Math.PI / 2.6, 0], scale: [10, 10, 1], color: 0xfff1dc, intensity: 2.6 },
      { pos: [-8, 3, -5], rot: [0, Math.PI / 2.4, 0], scale: [10, 9, 1], color: 0x38bdf8, intensity: 2.2 },
      { pos: [0, -6, 0], rot: [-Math.PI / 2, 0, 0], scale: [16, 16, 1], color: 0x16253b, intensity: 0.9 },
    ];
    const disposables = [];
    for (const p of panels) {
      const geo = new THREE.PlaneGeometry(p.scale[0], p.scale[1]);
      const col = new THREE.Color(p.color).multiplyScalar(p.intensity);
      const mat = new THREE.MeshBasicMaterial({ color: col, side: THREE.DoubleSide });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(p.pos[0], p.pos[1], p.pos[2]);
      mesh.rotation.set(p.rot[0], p.rot[1], p.rot[2]);
      envScene.add(mesh);
      disposables.push(geo, mat);
    }
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader?.();
    const renderTarget = pmrem.fromScene(envScene, 0.04);
    pmrem.dispose();
    for (const item of disposables) item.dispose();
    return {
      texture: renderTarget.texture,
      dispose() {
        renderTarget.dispose();
      },
    };
  } catch (_) {
    return null;
  }
}

export function createPartMaterial(THREE, partName, fallbackColor = "#94a3b8") {
  let color = fallbackColor;
  let metalness = 0.72;
  let roughness = 0.34;
  let envMapIntensity = 1.15;
  let emissive = 0x000000;
  let emissiveIntensity = 0;
  let usePhysical = false;
  let clearcoat = 0;
  let clearcoatRoughness = 0.25;

  if (partName === "Mil" || partName === "İç Mil") {
    color = "#dbe4ee";
    metalness = 0.92;
    roughness = 0.16;
    envMapIntensity = 1.45;
  } else if (partName === "El çarkı") {
    color = "#dc2626";
    metalness = 0.32;
    roughness = 0.28;
    usePhysical = true;
    clearcoat = 0.7;
    clearcoatRoughness = 0.16;
  } else if (partName === "Giriş flanşı" || partName === "Çıkış flanşı") {
    color = "#3b82f6";
    metalness = 0.76;
    roughness = 0.28;
    envMapIntensity = 1.25;
  } else if (partName === "Bonnet" || partName === "Aktüatör") {
    color = "#52657d";
    metalness = 0.62;
    roughness = 0.42;
  } else if (
    partName === "Klape/Disk"
    || partName === "Küresel Klape"
    || partName === "Kafes"
    || partName === "İç Klape"
    || partName === "Sit Halkası"
  ) {
    color = "#f59e0b";
    metalness = 0.86;
    roughness = 0.22;
    envMapIntensity = 1.35;
  } else if (partName === "PTFE Yatak") {
    color = "#e2e8f0";
    metalness = 0.08;
    roughness = 0.45;
    envMapIntensity = 0.6;
  } else if (partName === "Akış yönü") {
    color = "#10b981";
    metalness = 0.2;
    roughness = 0.35;
    emissive = 0x059669;
    emissiveIntensity = 0.45;
  } else {
    color = "#94a3b8";
    metalness = 0.74;
    roughness = 0.36;
  }

  const Ctor = usePhysical && THREE.MeshPhysicalMaterial ? THREE.MeshPhysicalMaterial : THREE.MeshStandardMaterial;
  const opts = {
    color,
    metalness,
    roughness,
    envMapIntensity,
    emissive,
    emissiveIntensity,
    side: THREE.DoubleSide,
  };
  if (usePhysical && THREE.MeshPhysicalMaterial) {
    opts.clearcoat = clearcoat;
    opts.clearcoatRoughness = clearcoatRoughness;
  }
  const mat = new Ctor(opts);
  mat.userData.baseProps = { metalness, roughness, opacity: 1.0, envMapIntensity };
  return mat;
}

export function applyValveViewMode(THREE, viewer, viewMode = "cutaway") {
  if (!viewer || !viewer.group) return;
  const mode = viewMode === "xray" || viewMode === "solid" ? viewMode : "cutaway";
  if (!viewer.cutPlane) {
    viewer.cutPlane = new THREE.Plane(new THREE.Vector3(0, 0, -1), 0.015);
  }
  viewer.cutPlane.normal.set(0, 0, -1);
  viewer.cutPlane.constant = (viewer.group.position?.z || 0) + 0.015;
  if (viewer.renderer) {
    viewer.renderer.localClippingEnabled = mode === "cutaway";
  }

  viewer.group.traverse((child) => {
    const partName = child.userData?.partName;
    if (!partName && !child.userData?.isOutline) return;
    const isCasing = OUTER_CASING_PARTS.has(partName);
    const clipCutaway = isCasing || Boolean(child.userData?.clipInCutaway);

    if (child.isMesh && child.material) {
      const mat = child.material;
      const base = mat.userData?.baseProps || { metalness: mat.metalness, roughness: mat.roughness, opacity: 1.0 };
      if (mode === "xray" && isCasing) {
        mat.transparent = true;
        mat.opacity = 0.22;
        mat.depthWrite = false;
        mat.side = THREE.FrontSide;
        mat.clippingPlanes = null;
        mat.roughness = 0.16;
      } else if (mode === "cutaway" && clipCutaway) {
        mat.transparent = false;
        mat.opacity = 1.0;
        mat.depthWrite = true;
        mat.side = THREE.DoubleSide;
        mat.clippingPlanes = [viewer.cutPlane];
        mat.clipShadows = true;
        mat.roughness = base.roughness;
      } else {
        mat.transparent = false;
        mat.opacity = base.opacity ?? 1.0;
        mat.depthWrite = true;
        mat.side = THREE.DoubleSide;
        mat.clippingPlanes = null;
        mat.roughness = base.roughness;
      }
      mat.needsUpdate = true;
    } else if (child.isLineSegments && child.material) {
      const mat = child.material;
      if (mode === "xray" && isCasing) {
        mat.opacity = 0.16;
        mat.clippingPlanes = null;
      } else if (mode === "cutaway" && clipCutaway) {
        mat.opacity = 0.48;
        mat.clippingPlanes = [viewer.cutPlane];
      } else {
        mat.opacity = 0.36;
        mat.clippingPlanes = null;
      }
      mat.needsUpdate = true;
    }
  });
}

export function buildInternalTrimGroup(THREE, dn = 50, valveType = "globe") {
  const s = Math.max(0.4, Math.min(2.5, Number(dn) / 100.0));
  const style = normalizeValveStyle(valveType);
  const trimGroup = new THREE.Group();
  trimGroup.userData.isInternalTrim = true;

  if (style === "globe") {
    const seatGeo = new THREE.TorusGeometry(0.30 * s, 0.05 * s, 14, 32);
    const seatMat = createPartMaterial(THREE, "Sit Halkası");
    const seat = new THREE.Mesh(seatGeo, seatMat);
    seat.position.set(0, 0, -0.04 * s);
    seat.userData.partName = "Sit Halkası";
    trimGroup.add(seat);

    const profile = [
      new THREE.Vector2(0.0, -0.14 * s),
      new THREE.Vector2(0.11 * s, -0.12 * s),
      new THREE.Vector2(0.24 * s, -0.02 * s),
      new THREE.Vector2(0.28 * s, 0.14 * s),
      new THREE.Vector2(0.12 * s, 0.24 * s),
      new THREE.Vector2(0.065 * s, 0.27 * s),
      new THREE.Vector2(0.065 * s, 1.32 * s),
      new THREE.Vector2(0.0, 1.32 * s),
    ];
    const plugGeo = new THREE.LatheGeometry(profile, 28);
    plugGeo.rotateX(Math.PI / 2);
    const plugMat = createPartMaterial(THREE, "İç Klape");
    const plug = new THREE.Mesh(plugGeo, plugMat);
    plug.position.set(0, 0, 0.0);
    plug.userData.partName = "İç Klape";
    plug.userData.internalPlug = true;
    plug.userData.baseZ = 0.0;
    plug.userData.strokeZ = 0.30 * s;
    trimGroup.add(plug);

    const webGeo = new THREE.BoxGeometry(0.56 * s, 0.08 * s, 0.42 * s);
    const webMat = createPartMaterial(THREE, "Bonnet");
    const web = new THREE.Mesh(webGeo, webMat);
    web.position.set(-0.32 * s, 0, 0.26 * s);
    web.userData.partName = "Bonnet";
    web.userData.clipInCutaway = true;
    trimGroup.add(web);
  } else if (style === "butterfly") {
    const linerGeo = new THREE.TorusGeometry(0.54 * s, 0.055 * s, 14, 36);
    linerGeo.rotateY(Math.PI / 2);
    const linerMat = createPartMaterial(THREE, "PTFE Yatak");
    const liner = new THREE.Mesh(linerGeo, linerMat);
    liner.userData.partName = "PTFE Yatak";
    trimGroup.add(liner);

    const ringGeo = new THREE.TorusGeometry(0.50 * s, 0.025 * s, 10, 32);
    ringGeo.rotateY(Math.PI / 2);
    const ringMat = createPartMaterial(THREE, "Sit Halkası");
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.userData.partName = "Klape/Disk";
    ring.userData.rotatesWithDisc = true;
    trimGroup.add(ring);
  } else if (style === "ball") {
    for (const sx of [-0.46 * s, 0.46 * s]) {
      const seatGeo = new THREE.TorusGeometry(0.41 * s, 0.045 * s, 12, 32);
      seatGeo.rotateY(Math.PI / 2);
      const seatMat = createPartMaterial(THREE, "PTFE Yatak");
      const seat = new THREE.Mesh(seatGeo, seatMat);
      seat.position.set(sx, 0, 0);
      seat.userData.partName = "PTFE Yatak";
      trimGroup.add(seat);
    }
    const boreGeo = new THREE.CylinderGeometry(0.24 * s, 0.24 * s, 1.02 * s, 24);
    const boreMat = new THREE.MeshStandardMaterial({
      color: 0x0b1628,
      metalness: 0.25,
      roughness: 0.5,
      side: THREE.DoubleSide,
    });
    boreMat.userData.baseProps = { metalness: 0.25, roughness: 0.5, opacity: 1.0 };
    const bore = new THREE.Mesh(boreGeo, boreMat);
    bore.userData.partName = "Küresel Klape";
    bore.userData.rotatesWithDisc = true;
    trimGroup.add(bore);
  } else if (style === "angle_cage") {
    const seatGeo = new THREE.TorusGeometry(0.38 * s, 0.05 * s, 12, 32);
    const seatMat = createPartMaterial(THREE, "Sit Halkası");
    const seat = new THREE.Mesh(seatGeo, seatMat);
    seat.position.set(0, 0, -0.04 * s);
    seat.userData.partName = "Sit Halkası";
    trimGroup.add(seat);

    for (const zRing of [0.18 * s, 0.42 * s, 0.66 * s]) {
      const ringGeo = new THREE.TorusGeometry(0.56 * s, 0.025 * s, 10, 32);
      const ringMat = createPartMaterial(THREE, "Sit Halkası");
      const ring = new THREE.Mesh(ringGeo, ringMat);
      ring.position.set(0, 0, zRing);
      ring.userData.partName = "Sit Halkası";
      ring.userData.clipInCutaway = true;
      trimGroup.add(ring);
    }

    const pistonProfile = [
      new THREE.Vector2(0.0, -0.02 * s),
      new THREE.Vector2(0.35 * s, -0.02 * s),
      new THREE.Vector2(0.38 * s, 0.34 * s),
      new THREE.Vector2(0.10 * s, 0.38 * s),
      new THREE.Vector2(0.075 * s, 1.50 * s),
      new THREE.Vector2(0.0, 1.50 * s),
    ];
    const pistonGeo = new THREE.LatheGeometry(pistonProfile, 28);
    pistonGeo.rotateX(Math.PI / 2);
    const pistonMat = createPartMaterial(THREE, "İç Klape");
    const piston = new THREE.Mesh(pistonGeo, pistonMat);
    piston.userData.partName = "İç Klape";
    piston.userData.internalPlug = true;
    piston.userData.baseZ = 0.0;
    piston.userData.strokeZ = 0.48 * s;
    trimGroup.add(piston);
  }

  return trimGroup;
}

export function buildValveFlow3D(THREE, dn = 50, valveType = "globe", openingPct = 70, resultData = null) {
  const s = Math.max(0.4, Math.min(2.5, Number(dn) / 100.0));
  const opFrac = Math.max(0.05, Math.min(1.0, (Number(openingPct) || 0) / 100));
  const { level: regime, label: regimeLabel, baseSpeed } = classifyFlowRegime(resultData);

  const flowGroup = new THREE.Group();
  flowGroup.userData.isValveFlow = true;

  const laneCount = 7;
  const curves = [];
  const tmpColor = new THREE.Color();

  for (let lane = 0; lane < laneCount; lane += 1) {
    const rawPts = sampleStreamlinePoints(valveType, s, opFrac, lane, laneCount);
    const vecPts = rawPts.map((p) => new THREE.Vector3(p[0], p[1], p[2]));
    const curve = new THREE.CatmullRomCurve3(vecPts);
    curves.push(curve);

    const tubularSegs = 40;
    const radialSegs = 5;
    const radius = 0.014 * s;
    const tubeGeo = new THREE.TubeGeometry(curve, tubularSegs, radius, radialSegs, false);
    const posAttr = tubeGeo.getAttribute("position");
    const colors = new Float32Array(posAttr.count * 3);
    const ringVerts = radialSegs + 1;
    for (let i = 0; i <= tubularSegs; i += 1) {
      const u = i / tubularSegs;
      const [r, g, b] = flowColorRgb(u, opFrac, regime);
      for (let j = 0; j < ringVerts; j += 1) {
        const vi = (i * ringVerts + j) * 3;
        if (vi + 2 < colors.length) {
          colors[vi] = r;
          colors[vi + 1] = g;
          colors[vi + 2] = b;
        }
      }
    }
    tubeGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));

    const tubeMat = new THREE.MeshBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: regime === "danger" ? 0.42 : 0.30,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const tube = new THREE.Mesh(tubeGeo, tubeMat);
    flowGroup.add(tube);
  }

  const perLane = 20;
  const particleCount = laneCount * perLane;
  const pGeo = new THREE.SphereGeometry(0.032 * s, 8, 8);
  pGeo.scale(1.9, 0.72, 0.72);
  const pMat = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 0.92,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const instanced = new THREE.InstancedMesh(pGeo, pMat, particleCount);
  instanced.instanceMatrix.setUsage(THREE.DynamicDrawUsage);

  const particles = [];
  for (let lane = 0; lane < laneCount; lane += 1) {
    for (let k = 0; k < perLane; k += 1) {
      const idx = lane * perLane + k;
      const u = (k / perLane + lane * 0.037) % 1;
      particles.push({
        idx,
        lane,
        u,
        phase: idx * 0.73,
      });
    }
  }
  flowGroup.add(instanced);

  const scratchPos = new THREE.Vector3();
  const scratchTan = new THREE.Vector3();
  const scratchQuat = new THREE.Quaternion();
  const scratchScale = new THREE.Vector3(1, 1, 1);
  const scratchMat4 = new THREE.Matrix4();
  const xAxis = new THREE.Vector3(1, 0, 0);

  const state = {
    group: flowGroup,
    curves,
    instanced,
    particles,
    opFrac,
    regime,
    regimeLabel,
    baseSpeed,
    s,
    time: 0,
    scratchPos,
    scratchTan,
    scratchQuat,
    scratchScale,
    scratchMat4,
    xAxis,
    tmpColor,
  };

  stepValveFlow3D(state, 0);
  return state;
}

export function stepValveFlow3D(flowState, dt = 0.016) {
  if (!flowState || !flowState.instanced || !flowState.curves?.length) return;
  const clampedDt = Math.max(0, Math.min(0.05, Number(dt) || 0));
  flowState.time += clampedDt;

  const {
    curves,
    instanced,
    particles,
    opFrac,
    regime,
    baseSpeed,
    s,
    time,
    scratchPos,
    scratchTan,
    scratchQuat,
    scratchScale,
    scratchMat4,
    xAxis,
    tmpColor,
  } = flowState;

  for (let i = 0; i < particles.length; i += 1) {
    const p = particles[i];
    const speedFactor = computeFlowSpeedFactor(p.u, opFrac);
    p.u = (p.u + clampedDt * baseSpeed * 0.55 * speedFactor) % 1.0;

    const curve = curves[p.lane];
    curve.getPointAt(p.u, scratchPos);
    curve.getTangentAt(p.u, scratchTan).normalize();

    if (p.u > 0.50 && p.u < 0.84) {
      const wakeEnv = Math.sin(((p.u - 0.50) / 0.34) * Math.PI);
      const swirlAmp = (0.04 + 0.04 * (1 - opFrac)) * s * wakeEnv;
      const theta = time * 8.0 + p.phase;
      scratchPos.y += Math.cos(theta) * swirlAmp;
      scratchPos.z += Math.sin(theta) * swirlAmp;
    }

    scratchQuat.setFromUnitVectors(xAxis, scratchTan);
    const stretch = 0.85 + 0.45 * (speedFactor - 1.0);
    scratchScale.set(stretch, 1.0, 1.0);
    scratchMat4.compose(scratchPos, scratchQuat, scratchScale);
    instanced.setMatrixAt(p.idx, scratchMat4);

    const [r, g, b] = flowColorRgb(p.u, opFrac, regime);
    tmpColor.setRGB(r, g, b);
    instanced.setColorAt(p.idx, tmpColor);
  }

  instanced.instanceMatrix.needsUpdate = true;
  if (instanced.instanceColor) instanced.instanceColor.needsUpdate = true;
}

import assert from "node:assert/strict";
import test from "node:test";

import {
  OUTER_CASING_PARTS,
  buildCreasedNormals,
  classifyFlowRegime,
  computeFlowSpeedFactor,
  flowColorRgb,
  normalizeValveStyle,
  sampleStreamlinePoints,
} from "./valve_3d_fx.js";

test("OUTER_CASING_PARTS keeps internal trim unclipped", () => {
  assert.equal(OUTER_CASING_PARTS.has("Gövde"), true);
  assert.equal(OUTER_CASING_PARTS.has("Bonnet"), true);
  assert.equal(OUTER_CASING_PARTS.has("Mil"), false);
  assert.equal(OUTER_CASING_PARTS.has("Klape/Disk"), false);
  assert.equal(OUTER_CASING_PARTS.has("Küresel Klape"), false);
});

test("normalizeValveStyle maps aliases consistently", () => {
  assert.equal(normalizeValveStyle("globe"), "globe");
  assert.equal(normalizeValveStyle("wafer"), "butterfly");
  assert.equal(normalizeValveStyle("v-port"), "ball");
  assert.equal(normalizeValveStyle("anti_cavitation"), "angle_cage");
});

test("buildCreasedNormals separates hard 90-degree edges cleanly", () => {
  // Two triangles meeting at a 90-degree dihedral along X axis
  const positions = [
    0, 0, 0,
    1, 0, 0,
    0, 1, 0,
    0, 0, 1,
  ];
  const indices = [
    0, 1, 2,
    0, 3, 1,
  ];
  const { positions: outPos, normals: outNorm } = buildCreasedNormals(positions, indices, 42);
  assert.equal(outPos.length, 18);
  assert.equal(outNorm.length, 18);
  // First triangle normal points +Z (0, 0, 1); second points +Y (0, 1, 0)
  assert.ok(Math.abs(outNorm[2] - 1) < 1e-6);
  assert.ok(Math.abs(outNorm[10] - 1) < 1e-6);
});

test("sampleStreamlinePoints produces continuous inlet-to-outlet curves for all valve types", () => {
  for (const style of ["globe", "butterfly", "ball", "angle_cage"]) {
    for (const op of [0.15, 0.7, 1.0]) {
      const pts = sampleStreamlinePoints(style, 1.0, op, 3, 7);
      assert.equal(pts.length, 10);
      assert.ok(pts[0][0] < -1.0, `${style} inlet X should be negative`);
      assert.ok(pts[pts.length - 1][0] > 1.0, `${style} outlet X should be positive`);
      for (const p of pts) {
        assert.ok(p.every((n) => Number.isFinite(n)), `${style} coordinates must be finite`);
      }
    }
  }
});

test("computeFlowSpeedFactor peaks at throat and increases at smaller openings", () => {
  const inlet = computeFlowSpeedFactor(0.05, 0.4);
  const throat = computeFlowSpeedFactor(0.5, 0.4);
  const outlet = computeFlowSpeedFactor(0.95, 0.4);
  const wideThroat = computeFlowSpeedFactor(0.5, 0.9);
  assert.ok(throat > inlet && throat > outlet);
  assert.ok(throat > wideThroat);
});

test("flowColorRgb shifts toward red/amber in danger cavitation throat zone", () => {
  const safeThroat = flowColorRgb(0.52, 0.75, "normal");
  const dangerThroat = flowColorRgb(0.54, 0.4, "danger");
  assert.ok(dangerThroat[0] > safeThroat[0]);
  for (const ch of [...safeThroat, ...dangerThroat]) {
    assert.ok(ch >= 0 && ch <= 1);
  }
});

test("classifyFlowRegime detects normal, warning, flashing, choked, and cavitating states", () => {
  assert.equal(classifyFlowRegime(null).level, "normal");
  assert.equal(classifyFlowRegime({ is_flashing: true }).level, "danger");
  assert.equal(classifyFlowRegime({ is_choked: true }).level, "danger");
  assert.equal(classifyFlowRegime({ is_cavitating: true }).level, "danger");
  assert.equal(classifyFlowRegime({ cavitation_status: "Incipient cavitation" }).level, "warn");
  assert.equal(classifyFlowRegime({ cavitation_status: "Kavitasyon yok", velocity: { valve_outlet_m_s: 12 } }).level, "normal");
});

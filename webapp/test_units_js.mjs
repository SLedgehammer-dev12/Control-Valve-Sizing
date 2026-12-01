import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const appJsPath = path.resolve(import.meta.dirname, "app.js");
const src = fs.readFileSync(appJsPath, "utf8");

function extractFn(name) {
  const start = src.indexOf(`function ${name}(`);
  assert.notEqual(start, -1, `${name} not found in webapp/app.js`);
  let depth = 0;
  let inBody = false;
  for (let i = start; i < src.length; i += 1) {
    const ch = src[i];
    if (ch === "{") {
      depth += 1;
      inBody = true;
    } else if (ch === "}") {
      depth -= 1;
      if (inBody && depth === 0) {
        return src.slice(start, i + 1);
      }
    }
  }
  throw new Error(`Could not extract ${name}`);
}

const context = vm.createContext({});
vm.runInContext(`${extractFn("_toBarA")}\n${extractFn("_toCelsius")}`, context);

test("_toBarA handles all units.py pressure keys accurately", () => {
  assert.ok(Math.abs(context._toBarA(10, "bar_a") - 10) < 1e-9);
  assert.ok(Math.abs(context._toBarA(0, "bar_g") - 1.01325) < 1e-6);
  assert.ok(Math.abs(context._toBarA(1200, "kPa_a") - 12) < 1e-6);
  assert.ok(Math.abs(context._toBarA(100, "kPa_g") - 2.01325) < 1e-6);
  assert.ok(Math.abs(context._toBarA(1.2, "MPa_a") - 12) < 1e-6);
  assert.ok(Math.abs(context._toBarA(1.0, "MPa_g") - 11.01325) < 1e-6);
  assert.ok(Math.abs(context._toBarA(1, "atm_a") - 1.01325) < 1e-6);
  assert.ok(Math.abs(context._toBarA(14.50377, "psi_a") - 1.0) < 1e-4);
  assert.ok(Math.abs(context._toBarA(0, "psi_g") - 1.01325) < 1e-6);
});

test("_toCelsius handles C, F, and K", () => {
  assert.equal(context._toCelsius(25, "C"), 25);
  assert.ok(Math.abs(context._toCelsius(212, "F") - 100) < 1e-6);
  assert.ok(Math.abs(context._toCelsius(273.15, "K") - 0) < 1e-6);
});

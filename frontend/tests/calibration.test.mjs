import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/calibration.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const C = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const base = { significance: 84.4, changed: true, calibration_floor: 0.0234, significance_with_floor: 4.1, snr_a: 30, snr_b: 31 };

test("a control star 10% from unity with a 2.3% floor is not called stable", () => {
  const p = { ...base, control_star: { ratio: 0.9, significance: -1.1 }, control_check: "outside_floor" };
  const t = C.controlLine(p, 14, 24);
  assert.equal(t.tone, "bad");
  assert.doesNotMatch(t.text, /stable/i);
  assert.match(t.text, /×0\.90, 10\.0% from 1/);
  assert.match(t.text, /More than the calibration floor of 2\.3%/);
  assert.match(t.text, /Its own statistical error is 9\.1%/);
});

test("a control star within the floor is stable at that level only", () => {
  const t = C.controlLine({ ...base, control_star: { ratio: 0.99, significance: -0.3 }, control_check: "within_floor" });
  assert.equal(t.tone, "ok");
  assert.match(t.text, /Within the calibration floor of 2\.3%: stable at that level\./);
});

test("a change without a control star says its calibration was not checked", () => {
  const t = C.controlLine({ ...base, control_star: null, control_check: "no_control_star" });
  assert.equal(t.tone, "warn");
  assert.match(t.text, /^No control star, calibration not checked/);
  assert.equal(C.controlCell({ ...base, control_star: null }), "none (not checked)");
});

test("without a measured floor stability is not claimed", () => {
  const t = C.controlLine({ ...base, calibration_floor: null, control_star: { ratio: 1.0, significance: 0.1 }, control_check: "floor_unknown" });
  assert.doesNotMatch(t.text, /stable at that level/);
  assert.match(t.text, /stability is not claimed/);
});

test("a source at S/N below 3 is barely detected, never 'no change'", () => {
  const p = { significance: 0.5, changed: false, snr_a: 1.2, snr_b: 2.4, barely_detected: true, control_star: null };
  const v = C.verdictLine(p);
  assert.equal(v.tone, "warn");
  assert.match(v.text, /^Barely detected: the source is at S\/N 1\.2/);
  assert.doesNotMatch(v.text, /No significant change/);
  assert.match(C.verdictLine({ significance: 0.5, changed: false, snr_a: 20, snr_b: 25, barely_detected: false, control_star: null }).text, /^No significant change \(0\.5σ\)$/);
});

test("both significances are written side by side, the statistical one first", () => {
  assert.equal(C.floorLine(base), "With the calibration floor of 2.3%: 4.1σ (statistical only: 84.4σ)");
  assert.equal(C.floorLine({ ...base, significance_with_floor: null }), null);
  assert.match(C.verdictLine(base).text, /statistical errors only/);
});

test("the pair table and the pair view use these sentences", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  for (const s of ["verdictLine(p)", "controlLine(p", "floorLine(p)", "controlCell(p)", "With floor", "Significance (statistical)", 'data-testid="floor-note"']) assert.ok(app.includes(s), s);
  assert.doesNotMatch(app, /stable, so the calibration of the two epochs agrees/);
});

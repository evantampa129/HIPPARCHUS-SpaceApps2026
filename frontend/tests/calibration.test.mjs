// Guards the calibration sentences: control-star stability, barely detected sources and the null-test summary.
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

test("zero null tests is 'not possible', with the reason, and never a pass", () => {
  const r = { null_tests: [], null_test_status: { possible: false, ran: 0, reason: "of 7 same-visit pairs, 7 fall at wavelengths further apart than half a channel; none could be compared" } };
  const t = C.nullTestText(r);
  assert.equal(t.ran, false);
  assert.equal(t.headline, "null test not possible");
  assert.match(t.detail, /^Null test not possible for this target, because of 7 same-visit pairs/);
  assert.match(t.detail, /not a pass/);
  assert.doesNotMatch(t.detail, /passed|0 same-visit null tests/);
});

test("stored evidence without the status still says it was not possible, and a run is counted", () => {
  assert.match(C.nullTestText({ null_tests: [] }).detail, /half-channel wavelength rule/);
  assert.deepEqual(C.nullTestText({ null_tests: [1, 2] }), { ran: true, headline: "2 same-visit null tests", detail: "" });
  assert.equal(C.nullTestText({ null_tests: [1] }).headline, "1 same-visit null test");
});

test("the summary shows the status instead of a zero", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  assert.ok(app.includes('data-testid="null-test-status"') && app.includes("null test not possible"));
  assert.doesNotMatch(app, /\{r\.null_tests\.length\}<\/b><span>same-visit null tests/);
});

test("the conservative floor decides and the central value is shown beside it", async () => {
  const p = { significance: 18.5, changed: true, control_star: null, significance_with_floor: 12.1, calibration_floor: 0.0234,
    significance_with_floor_conservative: 6.4, calibration_floor_conservative: 0.1003 };
  const t = C.floorLine(p);
  assert.match(t, /conservative calibration floor of 10\.0% \(95% upper limit\): 6\.4σ/);
  assert.match(t, /central floor 2\.3%: 12\.1σ/);
  assert.match(t, /statistical only: 18\.5σ/);
  assert.equal(C.significantWithFloor(p), true);
  assert.equal(C.significantWithFloor({ ...p, significance_with_floor_conservative: 0.8 }), false);
  assert.equal(C.significantWithFloor({ significance: 3, changed: false, control_star: null }), null);
});

// "1 have flagged pixels" must read "1 has flagged pixels". The grammar is set in the app because the frozen pipeline code is not edited.
test("one same-visit pair reads has and falls, not have and fall", () => {
  const reason = "of 2 same-visit pairs, 1 fall at wavelengths further apart than half a channel and 1 have flagged pixels or another refusal; none could be compared";
  const t = C.nullTestText({ null_tests: [], null_test_status: { possible: false, ran: 0, reason } });
  assert.ok(t.detail.includes("1 falls at wavelengths") && t.detail.includes("1 has flagged pixels"), t.detail);
  const many = C.nullTestText({ null_tests: [], null_test_status: { possible: false, ran: 0, reason: "of 12 same-visit pairs, 11 fall at x and 11 have y" } });
  assert.ok(many.detail.includes("11 fall at x") && many.detail.includes("11 have y"), many.detail);
});

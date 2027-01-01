// Guards the shift-and-stack texts and the validity rule for its summary.
import assert from "node:assert/strict";
import { test } from "node:test";
import ts from "typescript";
import { readFileSync } from "node:fs";

// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/shiftStack.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const S = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
const set = { id: "G", name: "RW Aur, the pairs that pass the checks", frames: 2, baseline_days_min: 1, baseline_days_max: 2,
  real_no_injection: { n_searches: 8, false_alarms: 3, ci95: [0.137, 0.694], max_snr_median: 5.65 },
  noise_only: { n_searches: 104, false_alarms: 0, ci95: [0, 0.036], max_snr_median: 3.6 }, time_shuffled: null,
  recovery: [{ flux: 2, n: 96, recovered: 8 }, { flux: 8, n: 96, recovered: 96 }] };

test("shift and stack: the false-alarm sentence uses the stored counts and interval", () => {
  assert.equal(S.falseAlarmSentence(set, 6), "RW Aur, the pairs that pass the checks: with nothing injected, 3 of 8 searches of the real frames reached a stacked S/N of 6 or more (95% interval 14% to 69%).");
});
test("shift and stack: controls and recovery sentences", () => {
  assert.equal(S.controlsSentence(set, 6), "0 of 104 searches of pure noise reached 6.");
  assert.match(S.recoverySentence(set), /2 → 8 of 96; 8 → 96 of 96/);
});
test("shift and stack: a summary is valid only when EXPERIMENTAL and non-empty", () => {
  assert.ok(S.validShiftStack({ label: "EXPERIMENTAL", sets: [set] }));
  assert.ok(!S.validShiftStack({ label: "FINAL", sets: [set] }));
  assert.ok(!S.validShiftStack(null));
});
test("shift and stack: the headline says it is not a detection and the texts have no digits-as-dates", () => {
  assert.match(S.PANEL_HEADLINE, /not a detection/);
  for (const t of [S.PANEL_HEADLINE, S.PANEL_NOTE, S.PSF_NOTE]) assert.ok(!/\b20\d\d-\d\d-\d\d\b/.test(t));
});

// Guards the two-sentence meaning given for each verdict.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/calibration.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const C = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
// Build a pair with default values that a test can override.
const p = (x) => ({ significance: 2, changed: false, control_star: null, ...x });

test("every verdict gets exactly two sentences", () => {
  for (const x of [p({}), p({ barely_detected: true }), p({ changed: true, significance: 9 }), p({ changed: true, significance: 9, significance_with_floor_conservative: 7, calibration_floor_conservative: 0.1 })]) {
    const m = C.meaningLines(x);
    assert.equal(m.length, 2);
    assert.ok(m.every((t) => t.length > 30 && t.endsWith(".")));
  }
});

test("the second sentence follows the calibration floor and the control star", () => {
  const ch = { changed: true, significance: 175 };
  assert.match(C.meaningLines(p({ ...ch, significance_with_floor_conservative: 7, calibration_floor_conservative: 0.1 }))[1], /stays at 5σ or more/);
  assert.match(C.meaningLines(p({ ...ch, significance_with_floor_conservative: 3, calibration_floor_conservative: 0.1 }))[1], /falls below 5σ/);
  assert.match(C.meaningLines(p(ch))[1], /No calibration floor was measured/);
  assert.match(C.meaningLines(p({ ...ch, control_check: "outside_floor" }))[1], /unconfirmed/);
});

test("no change is never presented as proof, and a faint source is not read as no change", () => {
  assert.match(C.meaningLines(p({}))[1], /not proof/);
  assert.match(C.meaningLines(p({ barely_detected: true }))[1], /not a safe reading/);
});

test("the sentences contain no number from a particular result", () => {
  const all = [p({}), p({ barely_detected: true }), p({ changed: true })].flatMap((x) => C.meaningLines(x)).join(" ");
  assert.deepEqual(all.match(/\d+/g), ["5", "5"]);
});

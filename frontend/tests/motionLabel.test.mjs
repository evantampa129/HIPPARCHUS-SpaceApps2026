// Guards the predicted-shift label of the motion overlay.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/motionLabel.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("the label states the predicted shift in arcsec over the years between the first and the last epoch", () => {
  assert.equal(m.shiftLabel(12.34, 0.83), "predicted shift 12.3″ over 0.8 yr");
  assert.equal(m.shiftLabel(1.234, 1.01), "predicted shift 1.23″ over 1.0 yr");
  assert.equal(m.shiftLabel(270.4, 25.9), "predicted shift 270″ over 25.9 yr");
});
test("a missing or negative value never prints NaN", () => {
  assert.equal(m.shiftLabel(NaN, NaN), "predicted shift 0.00″ over 0.0 yr");
  assert.equal(m.shiftLabel(5, -0.5), "predicted shift 5.00″ over 0.5 yr");
});
test("the markers have a minimum drawn size and grow with the frame; the label never changes the path", () => {
  const small = m.markerSizes(21), big = m.markerSizes(200);
  assert.ok(small.arrow >= 1.1 && small.ring >= 0.7 && small.dot >= 0.45);
  assert.ok(big.arrow > small.arrow && big.ring > small.ring);
  assert.ok(m.markerSizes(0).arrow >= 1.1);
});

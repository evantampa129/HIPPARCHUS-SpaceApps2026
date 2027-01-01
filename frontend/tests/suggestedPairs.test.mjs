// Guards the pairs suggested for comparison: order, limit and the line that describes each.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/suggestedPairs.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const S = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
const P = (id, la, lb, dt = 30) => ({ pair_id: id, a: `a${id}`, b: `b${id}`, dt_days: dt, lambda_a_um: la, lambda_b_um: lb });

test("valid comparisons come first, closest in wavelength first, then the same-visit controls", () => {
  const out = S.suggestedPairs([P(1, 1.0, 1.02), P(2, 1.0, 1.001), P(3, 1.0, 1.01)], [P(9, 1.0, 1.0, 0.01)]);
  assert.deepEqual(out.map((s) => s.pair.pair_id), [2, 3, 1, 9]);
  assert.deepEqual(out.map((s) => s.valid), [true, true, true, false]);
});
test("at most five, a tie in wavelength goes to the longer time between the photos", () => {
  const many = Array.from({ length: 8 }, (_, i) => P(i + 1, 1.0, 1.0, i + 1));
  const out = S.suggestedPairs(many, []);
  assert.equal(out.length, 5); assert.equal(out[0].pair.pair_id, 8);
});
test("nothing to suggest gives an empty list", () => assert.deepEqual(S.suggestedPairs([], []), []));
test("the line names the dates, the wavelength and the gap, and marks a control", () => {
  const [s, c] = S.suggestedPairs([P(1, 1.1, 1.1204)], [P(2, 0.9, 0.9, 0.01)]);
  const dateOf = (id) => ({ a1: "2025-09-02", b1: "2026-09-08", a2: "2025-09-02", b2: "2025-09-02" })[id];
  assert.equal(S.suggestedLabel(s, dateOf), "2025-09-02 and 2026-09-08, 1.100 µm, wavelengths 20 nm apart");
  assert.match(S.suggestedLabel(c, dateOf), /wavelengths equal \(same visit, a control\)$/);
});

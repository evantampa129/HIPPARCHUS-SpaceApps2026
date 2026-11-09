// Guards the optical-versus-infrared check: its sentence and plotted points.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/opticalCheck.ts", import.meta.url), "utf8");
const m = await import("data:text/javascript;base64," + Buffer.from(ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText).toString("base64"));
const o = { name: "R Draconis", days: [{ date: "2025-06-02", g: 8.69, n: 3 }, { date: "2025-10-19", g: 12.13, n: 4 }, { date: "2026-06-07", g: 13.35, n: 2 }, { date: "2026-07-16", g: 11.1, n: 3 }],
  first: { date: "2025-06-02", g: 8.69, n: 3 }, last: { date: "2026-07-16", g: 11.1, n: 3 }, faintest: { date: "2026-06-07", g: 13.35, n: 2 }, faded_mag: 4.66, brightened_after_faintest_mag: 2.25, net_fainter_mag: 2.41, spherex: "SPHEREx gives no brightness measurement of R Draconis." };
test("valid", () => { assert.ok(m.validOptical(o)); assert.ok(!m.validOptical({})); });
test("sentence says there is no SPHEREx result and does not claim agreement", () => {
  const s = m.opticalSentence(o);
  assert.match(s, /no brightness measurement/); assert.match(s, /faded by 4\.66 mag/); assert.match(s, /neither confirms nor contradicts/);
});
test("points: brighter is higher, ends span the width", () => {
  const p = m.opticalPoints(o.days, 100, 50);
  assert.equal(p[0].x, 0); assert.equal(p[3].x, 100); assert.equal(p[0].y, 0); assert.equal(p[2].y, 50);
});

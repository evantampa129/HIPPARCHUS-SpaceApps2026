// Guards the plan for the sound version of a light curve: length, pitch and clicks.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/listenPlan.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const L = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
// n evenly spaced magnitude points.
const pts = (n) => Array.from({ length: n }, (_, i) => ({ mjd: 60000 + i * 10, m: 15 + (i % 3) * 0.1 }));
test("the length is 10 to 20 seconds whatever the number of points", () => {
  for (const n of [2, 5, 20, 40, 400]) { const p = L.listenPlan(pts(n), []); assert.ok(p.seconds >= 10 && p.seconds <= 20, `${n}: ${p.seconds}`); }
});
test("brighter is higher: the smallest magnitude is the highest note", () => {
  assert.equal(L.freqOf(15, 15, 16), L.HIGH_HZ); assert.ok(Math.abs(L.freqOf(16, 15, 16) - L.LOW_HZ) < 1e-9);
  assert.ok(L.freqOf(15.2, 15, 16) > L.freqOf(15.8, 15, 16));
  assert.ok(Math.abs(L.freqOf(5, 5, 5) - Math.sqrt(L.LOW_HZ * L.HIGH_HZ)) < 1e-9, "all equal: the middle note");
});
test("every point is a tone, every flagged photo a click, all inside the length, in time order", () => {
  const p = L.listenPlan(pts(6), [60015, 60033]);
  assert.equal(p.events.filter((e) => e.kind === "tone").length, 6); assert.equal(p.events.filter((e) => e.kind === "click").length, 2);
  for (const e of p.events) assert.ok(e.t >= 0 && e.t < p.seconds);
  assert.deepEqual(p.events.map((e) => e.t), [...p.events.map((e) => e.t)].sort((a, b) => a - b));
});
test("fewer than two points: nothing to play", () => assert.equal(L.listenPlan(pts(1), []), null));

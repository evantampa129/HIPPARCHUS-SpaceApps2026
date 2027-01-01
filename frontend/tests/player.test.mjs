// Guards the frame player pace: speeds and the crossfade length.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/player.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("1× keeps the pace the players always had, and the other speeds scale it", () => {
  assert.equal(m.frameDelay(1), 700);
  assert.equal(m.frameDelay(2), 350);
  assert.equal(m.frameDelay(4), 175);
  assert.equal(m.frameDelay(0.5), 1400);
});

test("an unknown speed is treated as 1×, never as zero or negative", () => {
  for (const s of [0, -3, NaN, 7, Infinity]) assert.equal(m.frameDelay(s), 700);
});

test("the speeds offered are 0.5×, 1×, 2× and 4×", () => {
  assert.deepEqual([...m.SPEEDS], [0.5, 1, 2, 4]);
  assert.deepEqual(m.SPEEDS.map(m.speedLabel), ["0.5×", "1×", "2×", "4×"]);
});

test("the crossfade is shorter than a frame, capped at 0.6 s, and absent with reduced motion", () => {
  for (const s of m.SPEEDS) { assert.ok(m.fadeMs(s, false) < m.frameDelay(s)); assert.ok(m.fadeMs(s, false) <= 600); assert.equal(m.fadeMs(s, true), 0); }
  assert.equal(m.fadeMs(4, false), 105);
});

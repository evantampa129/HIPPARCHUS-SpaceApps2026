// Guards the step trail of a live run, including the time-left estimate.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/progressTrail.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const T = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
// Build a progress object with the given overrides.
const P = (o) => ({ stage: "download", downloaded: 0, checked: 0, n: 8, pairs_done: 0, pairs_total: 0, ...o });
test("downloads show the count and the later steps are next", () => {
  const t = T.trail(P({ downloaded: 3 }));
  assert.deepEqual(t.map((s) => s.label), ["Asking the archive", "Downloading images 3 of 8", "Measuring", "Comparing"]);
  assert.deepEqual(t.map((s) => s.state), ["done", "now", "next", "next"]);
});
test("measuring starts when every image is downloaded; comparing shows its pairs", () => {
  assert.equal(T.trail(P({ downloaded: 8, checked: 2 }))[2].label, "Measuring 2 of 8");
  const c = T.trail(P({ stage: "pairs", downloaded: 8, checked: 8, pairs_done: 5, pairs_total: 28 }));
  assert.equal(c[3].label, "Comparing 5 of 28"); assert.equal(c[2].state, "done");
});
test("no trail for a stored result, a finished run or no data", () => {
  assert.equal(T.trail(P({ stored: true })), null); assert.equal(T.trail(P({ stage: "done" })), null); assert.equal(T.trail(null), null);
});
test("time left is silent until the pace means something and never promises", () => {
  assert.equal(T.timeLeftText(null, 60), null); assert.equal(T.timeLeftText(0.05, 60), null); assert.equal(T.timeLeftText(0.5, 5), null); assert.equal(T.timeLeftText(1, 60), null);
  assert.equal(T.timeLeftText(Number.NaN, 60), null);
  assert.match(T.timeLeftText(0.5, 120), /^About 2 minutes left, by this run's own pace; this can change\.$/);
  assert.match(T.timeLeftText(0.9, 100), /^Less than half a minute left/);
});

// Guards the time-left line of a live run.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/progressTrail.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const P = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("round A8 item 8: estimating until the pace can be told, then the estimate, nothing at the end", () => {
  assert.equal(P.timeLeftLine(null, 1, true), "Time left: estimating…");
  assert.equal(P.timeLeftLine(0.05, 30, true), "Time left: estimating…");
  assert.equal(P.timeLeftLine(0.5, 5, true), "Time left: estimating…");
  assert.match(P.timeLeftLine(0.5, 60, true), /left, by this run's own pace/);
  assert.equal(P.timeLeftLine(0.999, 60, true), null);
  assert.equal(P.timeLeftLine(null, 1, false), null);
});

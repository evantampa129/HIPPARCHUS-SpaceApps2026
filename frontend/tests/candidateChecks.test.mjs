// Guards the candidate checks: the server's reasons decide them, and nothing speaks of a probability of discovery.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const source = await readFile(new URL("../src/candidateChecks.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const C = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const reasons = ["the control sample cannot resolve the adjusted p-value for this family (independent units too few)", "fewer than two independent flagged measurements", "negative controls were not run"];
const stored = { reasons, threshold: 5, max: 10.09, flagged: 0, measurements: 4 };
test("the stored reasons give the checks and the first step", () => {
  assert.deepEqual(C.checksOf(stored).map((c) => c.result), ["passed", "not passed", "not passed", "not run"]);
  assert.match(C.nextStep(stored), /second, independent pair/);
  assert.match(C.whyListed(stored), /10\.1.*threshold of 5/);
});
test("no reason means a person looks; no wording gives a probability", () => {
  assert.match(C.nextStep({ ...stored, reasons: [] }), /A person reads/);
  assert.doesNotMatch(source, /probabilit|discover/i);
});

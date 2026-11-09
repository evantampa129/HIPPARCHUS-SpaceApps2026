// Guards the message shown while a run is still finishing.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/stillFinishing.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const W = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("one sentence with the seconds, then 'now' with what a repeat refusal means", () => {
  assert.equal(W.stillFinishingText(30), "Your previous run is still finishing on the server; you can start another in 30 s.");
  assert.equal(W.stillFinishingText(75), "Your previous run is still finishing on the server; you can start another in 1 min 15 s.");
  assert.match(W.stillFinishingText(0), /^You can start another live run now\. If the server still says one is running/);
  assert.doesNotMatch(W.stillFinishingText(0), /still finishing/);
  assert.equal(W.FINISH_WAIT_SECONDS, 30);
});

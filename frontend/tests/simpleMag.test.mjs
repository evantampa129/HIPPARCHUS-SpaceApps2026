// Guards the one-line ratio and magnitude text.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/simpleMag.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const M = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("the ratio and its magnitude in one short line", () => {
  assert.equal(M.simpleMagLine("×2.56", "−1.02 mag, brighter"), "×2.56 is −1.02 mag (brighter)");
  assert.equal(M.simpleMagLine("×0.60", "+0.55 mag, fainter"), "×0.60 is +0.55 mag (fainter)");
  assert.equal(M.simpleMagLine("×1.00", null), null);
});

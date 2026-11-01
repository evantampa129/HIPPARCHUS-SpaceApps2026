import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const src = await readFile(new URL("../src/typography.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const M = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("stored strings show µm, × and ≥", () => {
  assert.equal(M.typo("SPHEREx is 0.75 to 5 micron"), "SPHEREx is 0.75 to 5 µm");
  assert.equal(M.typo("0.4 to 0.55 um and 0.75 to 1.12 um"), "0.4 to 0.55 µm and 0.75 to 1.12 µm");
  assert.equal(M.typo("brightened by at least x1.5 at >= 5 sigma in some pair"), "brightened by at least ×1.5 at ≥ 5 sigma in some pair");
  assert.equal(M.typo("no pair changes by >= 5 sigma"), "no pair changes by ≥ 5 sigma");
  assert.equal(M.typo("six pairs"), "six pairs");
});

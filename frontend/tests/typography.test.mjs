// Guards the typography of stored display strings (units, signs and plain reason words).
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/typography.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const M = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("stored strings show µm, × and ≥", () => {
  assert.equal(M.typo("SPHEREx is 0.75 to 5 micron"), "SPHEREx is 0.75 to 5 µm");
  assert.equal(M.typo("0.4 to 0.55 um and 0.75 to 1.12 um"), "0.4 to 0.55 µm and 0.75 to 1.12 µm");
  assert.equal(M.typo("brightened by at least x1.5 at >= 5 sigma in some pair"), "brightened by at least ×1.5 at ≥ 5σ in some pair");
  assert.equal(M.typo("no pair changes by >= 5 sigma"), "no pair changes by ≥ 5σ");
  assert.equal(M.typo("six pairs"), "six pairs");
});

test("item 0.2: epsilon Indi, nan pixels and reason codes in words", () => {
  assert.equal(M.typo("the Gaia row of epsilon Indi B has nan pixels, 8.1 +/- 0.1"), "the Gaia row of ε Indi B has pixels with no data (NaN), 8.1 ± 0.1");
  assert.equal(M.words("nan_pixels"), "pixels with no data (NaN)");
  assert.equal(M.words("wavelength_mismatch"), "wavelength mismatch");
});

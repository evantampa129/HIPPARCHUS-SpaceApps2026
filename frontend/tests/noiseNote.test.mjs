// Guards the sentence used when a difference is within the calibration allowance.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/noiseNote.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const N = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const cases = JSON.parse(await readFile(new URL("./fixtures/noise_note_cases.json", import.meta.url), "utf8"));
for (const c of cases) test(c.name, () => assert.equal(N.noiseKind({ significance: c.significance, significanceWithFloor: c.significanceWithFloor, within: c.within, ruleSigma: 5 }), c.kind));
test("the sentence of the allowance case, in both forms", () => {
  const i = { significance: 18.5, significanceWithFloor: 3.6, floorPercent: "2.3", floorMagText: "0.025" };
  assert.equal(N.allowanceSentence(i, false), "Statistically clear (18.5σ on photon noise), but within the calibration allowance (3.6σ with the 2.3% (0.025 mag) floor): not a confirmed change.");
  const e = N.allowanceSentence(i, true);
  assert.match(e, /^Clear on the photos' own noise, but within the calibration allowance \(2\.3%, 0\.025 mag\): not a confirmed change\.$/);
  assert.doesNotMatch(e, /σ|sigma|floor|PSF|epoch|flux/i);
});

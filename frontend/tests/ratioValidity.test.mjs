// The "ratio is noise" limit is one number, and the outputs that save or print a ratio obey it.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const load = async (f) => {
  const src = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return import(`data:text/javascript,${encodeURIComponent(outputText)}`);
};
const N = await load("noiseNote.ts"), M = await load("magnitude.ts"), P = await load("pairs.ts");
const pair = (snr) => ({ flux_ratio: 0.51, snr_a: snr, snr_b: 30, delta_flux_err: 0.1, flux_a: { flux: 1, flux_err: 0.1 }, flux_b: { flux: 0.51, flux_err: 0.1 } });

test("the same limit everywhere: below S/N 5 there is no magnitude difference and no error split", () => {
  for (const [snr, noisy] of [[1.2, true], [4.99, true], [5, false], [40, false]]) {
    assert.equal(N.ratioNoiseDominated(snr, 30), noisy);
    assert.equal(M.pairMagnitudes(pair(snr)) === null, noisy, `magnitude ${snr}`);
    assert.equal(P.uncertaintySplit(pair(snr)) === null, noisy, `split ${snr}`);
  }
});

test("the CSV keeps the raw ratio and says whether to read it", () => {
  const [head, row] = P.pairsCsv([pair(1.2)], "WISE 0855", "x").split("\n").filter((l) => l && !l.startsWith("#"));
  assert.ok(head.endsWith("flux_ratio_valid") && row.includes("0.51") && row.endsWith("false"));
});

test("the plain bars are not drawn for a noise-dominated ratio", async () => {
  const src = await readFile(new URL("../src/plain.ts", import.meta.url), "utf8");
  assert.ok(/Math\.abs\(s\) < 5/.test(src) && src.includes("noisy(p.snr_a, p.snr_b)) return null"));
});

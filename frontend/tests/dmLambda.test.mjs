import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const tr = async (f, map = {}) => {
  let src = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  for (const [k, v] of Object.entries(map)) src = src.replace(`from "./${k}"`, `from "${v}"`);
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return `data:text/javascript,${encodeURIComponent(outputText)}`;
};
const D = await import(await tr("dmLambda.ts", { magnitude: await tr("magnitude.ts") }));
const pr = (a, b, lam, ratio) => ({ a, b, lambda_a_um: lam, lambda_b_um: lam, flux_ratio: ratio, delta_flux_err: 0.02, flux_a: { flux: 1, flux_err: 0.01 }, calibration_floor: 0.023, dt_days: 100 });
test("points are sorted by wavelength; a fainter star has a positive change", () => {
  const p = D.dmPoints([pr("a", "b", 3, 0.8), pr("c", "d", 1, 1.25), pr("e", "f", 2, 1)]);
  assert.deepEqual(p.map((q) => q.lam), [1, 2, 3]);
  assert.ok(p[2].dm > 0 && p[0].dm < 0 && p[1].dm === 0);
  assert.ok(Math.abs(p[2].dm - -2.5 * Math.log10(0.8)) < 1e-12);
});
test("a pair without a usable ratio is left out", () => assert.equal(D.dmPoints([pr("a", "b", 1, 0), pr("c", "d", 1, null)]).length, 0));
test("too few pairs or one wavelength is not enough; the band is the central floor in magnitudes", () => {
  assert.equal(D.enough(D.dmPoints([pr("a", "b", 1, 1.1), pr("c", "d", 2, 1.1)])), false);
  assert.equal(D.enough(D.dmPoints([pr("a", "b", 1, 1.1), pr("c", "d", 1, 1.1), pr("e", "f", 1, 1.1)])), false);
  const ok = D.dmPoints([pr("a", "b", 1, 1.1), pr("c", "d", 2, 1.1), pr("e", "f", 3, 1.1)]);
  assert.equal(D.enough(ok), true); assert.ok(Math.abs(D.bandHalf(ok) - 2.5 * Math.log10(1.023)) < 1e-12);
});
test("the caption is the owner's sentence", () => assert.equal(D.DM_CAPTION, "Dust passing in front of a star usually dims it more at short wavelengths; a change intrinsic to the star can look different. This plot shows the data, not the cause."));

test("A8 item 10: one time baseline at a time, default holds the headline pair, never mixed", () => {
  const mk = (a, lam, dt) => ({ ...pr(a, a + "x", lam, 1.1), dt_days: dt });
  const pts = D.dmPoints([mk("a", 1, 100), mk("b", 2, 100), mk("c", 3, 100), mk("d", 4, 30), mk("e", 5, null)]);
  const { groups, noGap } = D.baselines(pts);
  assert.equal(noGap, 1); assert.deepEqual(groups.map((g) => g.days), [100, 30]);
  assert.equal(D.defaultBaseline(groups, "d|dx").days, 30);
  assert.equal(D.defaultBaseline(groups, null).days, 100);
});
test("A8 item 10: wavelength range fits the data with a small margin", () => {
  const pts = D.dmPoints([pr("a", "b", 1.2, 1.1), pr("c", "d", 2.4, 1.1), pr("e", "f", 3.2, 1.1)]);
  const [lo, hi] = D.lamRange(pts);
  assert.ok(lo < 1.2 && lo > 0.9 && hi > 3.2 && hi < 3.5);
  assert.equal(D.spanCaption(100, 3), "Drawn: 3 pairs with the same time gap of 100 days between the two photos.");
});

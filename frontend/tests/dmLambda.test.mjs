// Guards the change-versus-wavelength plot data: ordering, time-gap groups and the caption.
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
// Build a comparison pair at one wavelength with the given flux ratio.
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

test("A8 item 10: time gaps within 10 days are one group labelled by its range; never mixed; no stored gap is counted", () => {
  const mk = (a, lam, dt) => ({ ...pr(a, a + "x", lam, 1.1), dt_days: dt });
  const pts = D.dmPoints([mk("a", 1, 182), mk("b", 2, 184), mk("c", 3, 188), mk("d", 4, 371), mk("e", 5, 371), mk("f", 2, null)]);
  const { groups, noGap } = D.baselines(pts);
  assert.equal(noGap, 1);
  assert.deepEqual(groups.map((g) => [g.label, g.points.length]), [["182\u2013188 days", 3], ["371 days", 2]]);
});
test("A8 item 10: the headline group is the default when it has enough points; otherwise the largest enough group, said so; null when none", () => {
  const mk = (a, lam, dt) => ({ ...pr(a, a + "x", lam, 1.1), dt_days: dt });
  const pts = D.dmPoints([mk("a", 1, 182), mk("b", 2, 184), mk("c", 3, 188), mk("d", 4, 371), mk("e", 5, 371)]);
  const { groups } = D.baselines(pts);
  const own = D.defaultBaseline(groups, "a|ax");
  assert.equal(own.group.label, "182\u2013188 days"); assert.equal(own.fellBack, false);
  const fb = D.defaultBaseline(groups, "d|dx");
  assert.equal(fb.group.label, "182\u2013188 days"); assert.equal(fb.fellBack, true); assert.equal(fb.headlineLabel, "371 days");
  assert.match(D.fallbackCaption(fb.headlineLabel, fb.group.label, 3), /^The time gap of the headline pair \(371 days\) has too few pairs; showing 182\u2013188 days \(3 pairs\)\.$/);
  assert.equal(D.defaultBaseline(D.baselines(D.dmPoints([mk("a", 1, 10), mk("b", 2, 400)])).groups, "a|ax"), null);
});
test("A8 item 10: wavelength range fits the data with a small margin", () => {
  const pts = D.dmPoints([pr("a", "b", 1.2, 1.1), pr("c", "d", 2.4, 1.1), pr("e", "f", 3.2, 1.1)]);
  const [lo, hi] = D.lamRange(pts);
  assert.ok(lo < 1.2 && lo > 0.9 && hi > 3.2 && hi < 3.5);
  assert.equal(D.spanCaption("100 days", 3), "Drawn: 3 pairs with the same time gap, 100 days, between the two photos.");
});
test("A8 item 10: on the stored RW Aurigae pairs (8 pairs at 182, 184, 188, 371, 371 days...) the headline's own gap has too few, so the largest enough group is drawn", () => {
  const mk = (a, lam, dt) => ({ ...pr(a, a + "x", lam, 1.1), dt_days: dt });
  const rw = [[1.0, 188], [2.0, 188], [3.0, 188], [1.5, 182], [2.5, 182], [3.5, 184], [1.2, 371.2], [2.2, 371.2]].map(([l, d], i) => mk("p" + i, l, d));
  const { groups } = D.baselines(D.dmPoints(rw));
  assert.deepEqual(groups.map((g) => [g.label, g.points.length]), [["182\u2013188 days", 6], ["371 days", 2]]);
  assert.equal(D.defaultBaseline(groups, "p6|p6x").fellBack, true);
});

test("brighter is plotted up: a brightening pair sits above zero, a fading pair below, and the label says so", () => {
  const [bright, faded] = D.dmPoints([pr("a", "b", 1, 1.25), pr("c", "d", 2, 0.8)]);
  assert.ok(bright.dm < 0 && faded.dm > 0);
  const y = (m) => D.dmY(m, -0.5, 0.5, 10, 210);   // SVG y grows downwards
  assert.ok(y(bright.dm) < y(0) && y(faded.dm) > y(0));
  assert.equal(y(-0.5), 10); assert.equal(y(0.5), 210); assert.equal(y(0), 110);
  assert.match(D.DM_Y_LABEL, /\(brighter is up\)$/);
});
test("the calibration band of this plot has its own fill rule (without one an SVG rect renders black)", async () => {
  const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");
  assert.match(css, /\.dm-lambda \.band\s*\{[^}]*fill:\s*var\(--accent\)/);
});

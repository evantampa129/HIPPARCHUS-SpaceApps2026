// Guards the magnitude curve built from pairs: ordering, band and flagged epochs.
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
const mag = await tr("magnitude.ts"), ser = await tr("series.ts");
const C = await import(await tr("magCurve.ts", { magnitude: mag, series: ser }));
const M = await import(mag);
const ep = (id, mjd, usable, issues = []) => ({ obs_id: id, mjd, date_obs: "2025-09-01T00:00:00", wavelength_um: 1.07, bandwidth_um: 0.03, usable, issues });
// Build a pair from the two fluxes.
const pr = (a, b, fa, fb) => ({ a, b, flux_a: { flux: fa, flux_err: fa * 0.01 }, flux_b: { flux: fb, flux_err: fb * 0.01 }, sr_per_pixel: 2.3e-11, calibration_floor: 0.1, flux_ratio: fb / fa, significance: 1 });
const epochs = [ep("a", 60900, true), ep("b", 60910, true), ep("c", 60920, true), ep("x", 60915, false, [{ code: "flagged_pixels" }])];
const pairs = [pr("a", "b", 100, 125), pr("b", "c", 125, 100), pr("a", "c", 100, 100)];
test("a brighter epoch has a smaller magnitude and sits nearer the top", () => {
  const c = C.magCurve(epochs, pairs, { a: "a", b: "b" });
  const A = c.points.find((q) => q.id === "a"), B = c.points.find((q) => q.id === "b");
  assert.ok(B.m < A.m, "125 is brighter than 100");
  assert.ok(Math.abs((A.m - B.m) - 2.5 * Math.log10(1.25)) < 1e-9);
  const s = C.yScale(c, 10, 200);
  assert.ok(s.y(B.m) < s.y(A.m), "brighter is higher on the page (smaller y)");
});
test("the band is the floor in magnitudes and the error is the module's", () => {
  const c = C.magCurve(epochs, pairs, { a: "a", b: "b" });
  assert.equal(c.floor, M.floorMag(0.1));
  const A = c.points.find((q) => q.id === "a"); assert.equal(A.err, M.sigmaMag(1, 100));
});
test("a flagged epoch at this wavelength is listed with its reason and has no magnitude", () => {
  const c = C.magCurve(epochs, pairs, { a: "a", b: "b" });
  assert.deepEqual(c.flagged.map((f) => [f.id, f.reason]), [["x", "flagged pixels"]]);
  assert.ok(!c.points.some((q) => q.id === "x"));
});
test("no pixel size, no magnitude curve", () => assert.equal(C.magCurve(epochs, pairs.map((p) => ({ ...p, sr_per_pixel: null })), { a: "a", b: "b" }), null));

import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// The exporter imports two import-free modules; each is transpiled and the import is pointed at its data URL.
const tr = async (f, map = {}) => {
  let src = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  for (const [k, v] of Object.entries(map)) src = src.replace(`from "./${k}"`, `from "${v}"`);
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return `data:text/javascript,${encodeURIComponent(outputText)}`;
};
const mag = await tr("magnitude.ts"), ser = await tr("series.ts");
const X = await import(await tr("photometryExport.ts", { magnitude: mag, series: ser }));
const M = await import(mag), S = await import(ser);

const ep = (id, mjd, usable, issues = []) => ({ obs_id: id, mjd, date_obs: `2025-09-0${id.slice(-1)}T10:00:00.000`, wavelength_um: 1.0685, usable, issues, provenance: { obs: { detector: "SPHEREx-D1" } } });
const input = {
  name: "Sample Star", ra: 76.956, dec: 30.401, detector: "SPHEREx-D1", methodVersion: "the frozen pair check", citation: "Data: SPHEREx spherex_dr1 (https://doi.org/10.26131/IRSA678)", source: "stored",
  epochs: [ep("e1", 60900.4, true), ep("e2", 60910.5, true), ep("e3", 60920.6, false, [{ code: "flagged_pixels" }])],
  pairs: [{ a: "e1", b: "e2", flux_a: { flux: 120.5, flux_err: 1.5 }, flux_b: { flux: 130.25, flux_err: 1.75 }, sr_per_pixel: 2.3e-11 }],
};
test("rows carry the same flux the light curve draws, the magnitudes of the module, and the plain flag", () => {
  const rows = X.photometryRows(input);
  const fs = S.fluxSeries(input.epochs, input.pairs);
  assert.equal(rows.length, 3);
  assert.equal(rows[0].flux_mjy_sr, fs.find((q) => q.id === "e1").y);
  assert.equal(rows[0].m_ab, M.abMag(M.apertureMicroJy(120.5, 2.3e-11)));
  assert.equal(rows[0].m_ab_err, M.sigmaMag(1.5, 120.5));
  assert.deepEqual([rows[0].used, rows[2].used, rows[2].flux_mjy_sr, rows[2].m_ab], ["yes", "no", null, null]);
  assert.equal(rows[2].flag, "flagged pixels on the target"); assert.equal(rows[0].flag, "none");
});
test("a code that is not in the table is written, never hidden", () => assert.equal(X.plainFlag("something_new"), "something new"));
test("the CSV and the VOTable equal the committed samples (set UPDATE_SAMPLES=1 to rewrite them)", async () => {
  const rows = X.photometryRows(input), csv = X.photometryCsv(rows), vot = X.photometryVotable(input, rows);
  const dir = new URL("./fixtures/", import.meta.url);
  if (process.env.UPDATE_SAMPLES) { await writeFile(new URL("photometry_sample.csv", dir), csv); await writeFile(new URL("photometry_sample.vot", dir), vot); }
  assert.equal(csv, await readFile(new URL("photometry_sample.csv", dir), "utf8"));
  assert.equal(vot, await readFile(new URL("photometry_sample.vot", dir), "utf8"));
  assert.match(csv.split("\n")[0], /^date_utc,mjd,detector,wavelength_um,flux_mjy_per_sr_aperture_sum/);
  assert.match(vot, /<PARAM name="method_version"[^>]*value="the frozen pair check"/);
});
test("text with quotes or markup is escaped in both files", () => {
  const i2 = { ...input, name: 'A "b" <c> & d' };
  assert.match(X.photometryVotable(i2, X.photometryRows(i2)), /value="A &quot;b&quot; &lt;c&gt; &amp; d"/);
  assert.equal(X.photometryCsv([{ date_utc: "x", mjd: 1, detector: "d,e", wavelength_um: 1, flux_mjy_sr: null, flux_err_mjy_sr: null, m_ab: null, m_ab_err: null, flag: 'a"b', used: "no" }]).split("\n")[1], 'x,1,"d,e",1,,,,,"a""b",no');
});

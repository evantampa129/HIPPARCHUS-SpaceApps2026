// The light-curve caption speaks for the pair on screen, not for the run: stored RW Aur pair 2025-09-03 / 2026-03-04.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const tr = async (f, map = {}) => {
  let src = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  for (const [k, v] of Object.entries(map)) src = src.replaceAll(`from "./${k}"`, `from "${v}"`);
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return `data:text/javascript,${encodeURIComponent(outputText)}`;
};
const cases = await readFile(new URL("../src/homeCases.json", import.meta.url), "utf8");
const plain = await tr("plain.ts", { "homeCases.json": `data:text/javascript,${encodeURIComponent(`export default ${cases}`)}` });
const verdictUrl = await tr("verdict.ts", { plain });
const V = await import(verdictUrl);
const { lightCurveChange } = await import(await tr("lightCurveNote.ts", { verdict: verdictUrl, noiseNote: await tr("noiseNote.ts") }));
const json = async (p) => JSON.parse(await readFile(new URL(`../../submission/evidence/${p}`, import.meta.url), "utf8"));
const run = await json("rw_aur_spherex-d1.json"), floor = await json("calibration_floor.json");
const day = Object.fromEntries(run.epochs.map((e) => [e.obs_id, e.date_obs.slice(0, 10)]));
// Annotate a stored pair with the two floor significances, by the same formula as calibration_floor.py.
const sf = (c, f) => (c.flux_ratio - 1) / Math.hypot(c.delta_flux_err / c.flux_a.flux, f * c.flux_ratio);
const pairs = run.comparisons.map((c) => ({ ...c, pair_id: `${c.a}|${c.b}`, snr_a: c.flux_a.flux / c.flux_a.flux_err, snr_b: c.flux_b.flux / c.flux_b.flux_err,
  significance_with_floor: sf(c, floor.floor), significance_with_floor_conservative: sf(c, floor.upper_95),
  control_check: c.control_star ? (Math.abs(c.control_star.ratio - 1) <= floor.floor ? "within_floor" : "outside_floor") : null }));
const r = { comparisons: pairs };

test("a weak pair picked inside a run with a stronger verdict gets its own caption", () => {
  const p = pairs.find((c) => day[c.a] === "2025-09-03" && day[c.b] === "2026-03-04");
  assert.equal(p.flux_ratio.toFixed(2), "1.09");
  assert.equal(p.significance_with_floor.toFixed(1), "3.3");
  const kind = V.runVerdict(r);
  assert.notEqual(kind, "notsig");                       // the run says something changed
  const { pkind, pr } = V.pairView(r, p, kind);
  assert.equal(pkind, "notsig");                         // this pair does not
  assert.equal(lightCurveChange(p, pkind, pr), "there is no clear change");
});
test("the card is given the pair's verdict, not the run's", async () => {
  const src = await readFile(new URL("../src/ResultView.tsx", import.meta.url), "utf8");
  assert.match(src, /<LightCurveCard r=\{r\} p=\{p\} pkind=\{pkind \?\? kind\} pr=\{pr\}/);
});

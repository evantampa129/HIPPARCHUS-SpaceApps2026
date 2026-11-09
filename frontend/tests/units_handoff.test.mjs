// Guards the flux unit labels and the hand-off of a resolved name's motion to the form.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile a source file from src/ and import it.
const load = async (f) => {
  const { outputText } = ts.transpileModule(await readFile(new URL(`../src/${f}`, import.meta.url), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return import(`data:text/javascript,${encodeURIComponent(outputText)}`);
};
const U = await load("units.ts");
const H = await load("handoff.ts");
const SR = (6.15 / 206265) ** 2;

test("the aperture sum is labelled as a surface-brightness sum, not a flux density", () => {
  assert.match(U.unitLabel("native"), /aperture sum of surface brightness, not a flux density/);
  assert.match(U.unitLabel("mjy"), /pixel solid angle; not total flux/);
});

test("mJy is the aperture sum times the pixel solid angle times 1e9", () => {
  const v = U.inUnit(100, SR, "mjy");
  assert.ok(Math.abs(v - 100 * SR * 1e9) < 1e-9);
  assert.equal(U.inUnit(100, SR, "native"), 100);
  assert.equal(U.inUnit(100, null, "mjy"), null, "without the solid angle nothing is converted");
  assert.equal(U.inUnit(null, SR, "mjy"), null);
  assert.equal(U.fmtFlux(null, "mjy"), "n/a");
});

test("a resolved name keeps its proper motion while the map is still at that position, and only then", () => {
  const res = { ra: 279.2347, dec: 38.7837, epoch: 2026, pm_ra_masyr: 200.94, pm_dec_masyr: 286.23 };
  assert.deepEqual(H.motionForCentre(res, { ra: 279.2347, dec: 38.7837 }), { epoch: 2026, pmRa: 200.94, pmDec: 286.23 });
  assert.equal(H.motionForCentre(res, { ra: 279.3, dec: 38.7837 }), null, "panned away: no proper motion is claimed");
  assert.equal(H.motionForCentre({ ...res, pm_ra_masyr: null, pm_dec_masyr: null }, { ra: 279.2347, dec: 38.7837 }), null);
  assert.equal(H.motionForCentre(undefined, { ra: 1, dec: 2 }), null);
});

test("the page hands the motion to the form, offers the unit, and names the preset epoch 2026.0", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  assert.match(app, /setPmRa\(motion \? String\(motion\.pmRa\)/);
  assert.match(app, /data-testid="flux-unit"/);
  const sky = await readFile(new URL("../src/SkyExplorer.tsx", import.meta.url), "utf8");
  assert.match(sky, /motionForCentre\(lookup\.res, centre\)/);
  assert.match(sky, /epoch 2026\.0/);
  assert.doesNotMatch(sky, /2025\.9/);
});

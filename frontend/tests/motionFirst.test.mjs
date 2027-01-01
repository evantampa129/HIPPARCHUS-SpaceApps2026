// Guards the motion-first wording: speed and direction in plain words next to the catalogue value.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/motionFirst.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const M = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const barnard = { name: "Barnard's Star", label: "EXPERIMENTAL", speed_arcsec_yr: 10.288977, speed_err: 0.2558, bearing_deg: 356.15, compass: "north", baseline_days: 370.04, n_epochs: 46,
  parallax_mas: 546.9759, parallax_source: "Gaia DR3 4472832130942575872", old_speed_arcsec_yr: 10.3002, old_speed_err: 0.2483,
  catalogues: [{ label: "Gaia DR3", source: "Gaia DR3 4472832130942575872", reliable: true, speed_arcsec_yr: 10.3933, bearing_deg: 355.58, difference_sigma: -0.408, agrees: true }], gaia_note: null };

test("the sentence has speed and direction in plain words", () => {
  assert.equal(M.motionSentence(barnard), "Moves 10.3″ per year toward the north.");
  assert.equal(M.motionSentence({ ...barnard, speed_arcsec_yr: 4.684, compass: "east-south-east" }), "Moves 4.7″ per year toward the east south east.");
});
test("the catalogue value is next to it, with agreement and an unreliable row said as such", () => {
  assert.match(M.catalogueLine(barnard.catalogues[0]), /^Gaia DR3: 10\.39″ per year \(agrees with the fit; largest difference on one axis −0\.4σ\)\.$/);  // RULE CHANGE: owner-approved typography
  assert.match(M.catalogueLine({ ...barnard.catalogues[0], reliable: false }), /not a valid check/);
  assert.match(M.catalogueLine({ ...barnard.catalogues[0], agrees: false }), /does not agree/);
});
test("the earlier fit is kept and labelled, the fit line names the parallax step", () => {
  assert.match(M.oldFitLine(barnard), /Without the parallax term the earlier fit gave 10\.30 ± 0\.25/);
  assert.match(M.fitDetailLine(barnard), /46 SPHEREx positions over 370 days.*parallax shift \(547\.0 mas\)/);
});
test("validSummary rejects anything else", () => {
  assert.equal(M.validSummary(barnard), true);
  assert.equal(M.validSummary(null), false);
  assert.equal(M.validSummary({ speed_arcsec_yr: 1 }), false);
});

test("Barnard's Star says its frames are saturated at the core and the centroid uses the wings", () => {
  const t = M.saturationNote("barnard", { n_epochs: 46 });
  assert.match(t, /All 46 frames/); assert.match(t, /saturated at the core/); assert.match(t, /wings/);
  assert.equal(M.saturationNote("wise0855", { n_epochs: 21 }), null);
});

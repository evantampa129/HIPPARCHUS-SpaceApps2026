// Guards the visible-text fixes of the strict live check (frontend part): each test names its item.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const load = async (rel) => {
  const src = await readFile(new URL(`../src/${rel}`, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return import(`data:text/javascript,${encodeURIComponent(outputText)}`);
};
const text = (rel) => readFile(new URL(`../src/${rel}`, import.meta.url), "utf8");

test("1.3: no 'a real brightness change' anywhere in the frontend; RW Aurigae uses the shared verdict words", async () => {
  const { MEANING } = await load("whatItMeans.ts");
  const all = JSON.stringify(MEANING);
  assert.doesNotMatch(all, /real brightness change/i);
  assert.match(all, /likely changed, not confirmed/);
  for (const f of ["App.tsx", "ResultView.tsx", "CandidateExplorer.tsx", "CandidateEvidence.tsx", "calibration.ts", "plain.ts", "whatItMeans.ts"]) assert.doesNotMatch(await text(f), /real brightness change/i, f);
});

test("3.5: Barnard's four planets are 'less massive than Earth' (radial velocities give masses, not sizes) and the card keeps its no-numbers rule", async () => {
  const { MEANING } = await load("whatItMeans.ts");
  const t = MEANING.barnard.lines.map((l) => l.text).join(" ");
  assert.match(t, /four planets, all with minimum masses below Earth's/);
  assert.doesNotMatch(t, /smaller than Earth/);
});

test("3.4: the too-bright line says SPHEREx cannot measure a change here, not that nobody can", async () => {
  const rv = await text("ResultView.tsx");
  assert.match(rv, /so SPHEREx cannot measure a change here\./);
  assert.doesNotMatch(rv, /nobody can measure/);
});

test("3.3: a pair that fails only the cautious allowance is 'not significant once ... is counted (x.xσ)'", async () => {
  const note = await text("lightCurveNote.ts"), rv = await text("ResultView.tsx");   // the caption clause lives in lightCurveNote.ts
  assert.match(note, /not significant once the cautious calibration allowance is counted/);
  assert.doesNotMatch(rv + note, /within the cautious calibration allowance: not confirmed/);
});

test("3.1/3.2: one pair's reason speaks of 'this pair'; the comparison star is named only when it is outside its floor", async () => {
  const rv = await text("ResultView.tsx");
  assert.match(rv, /This pair changes by \$\{rule\}σ or more on photon noise alone/);
  assert.match(await text("verdict.ts"), /c\.control_star && c\.control_check === "outside_floor"/);
  assert.match(rv, /no comparison star could confirm the calibration/);
  const bh = await load("bh.ts");
  assert.match(bh.bhLine([1, 2], false), /this star's 2 pairs/);
  assert.match(bh.bhLine([1], false), /this star's 1 pair,/);
  assert.doesNotMatch(bh.bhLine([1], false), /1 pairs/);
  const v = await text("verdict.ts");
  assert.match(v, /single: true/);
});

test("3.9: when the list stops at 25, the rest is 'at least N more'", async () => {
  const N = await load("neossat.ts");
  const o = (i) => ({ observation_id: "O" + i, date: "2023-01-01 00:00", exposure_s: 1, url: "u" });
  const mk = (n) => ({ status: "ok", reason: null, archive: "", credit: "", note: "", radius_deg: 0.1, observations: Array.from({ length: n }, (_, i) => o(i)) });
  assert.match(N.shownObservations(mk(25)).more, /^At least 22 more are listed at CADC; the 3 newest are shown\.$/);
  assert.match(N.shownObservations(mk(5)).more, /^2 more are listed at CADC/);
  assert.match(N.neossatSummary(mk(25)), /the list stops at 25, so there may be more/);
});

test("3.11: a ratio with S/N below 5 in either photo is shown as noise-dominated, like Judge Mode", async () => {
  const n = await load("noiseNote.ts");
  assert.equal(n.ratioNoiseDominated(2.7, 8), true);
  assert.equal(n.ratioNoiseDominated(9, 4.9), true);
  assert.equal(n.ratioNoiseDominated(5, 12), false);
  assert.equal(n.ratioNoiseDominated(null, undefined), false);
  assert.equal(n.RATIO_NOISE_DOMINATED, "n/a (S/N<5)");
  const rv = await text("ResultView.tsx");
  assert.match(rv, /ratioNoiseDominated\(p\.snr_a, p\.snr_b\) \? RATIO_NOISE_DOMINATED/);
});

test("3.11: the G = 16.3 star is named on the WISE card only because the stored evidence has it, and the numbers equal the evidence", async () => {
  const n = await load("noiseNote.ts");
  const ev = JSON.parse(await readFile(new URL("../../submission/evidence/catalog_match.json", import.meta.url), "utf8"));
  const inAp = ev.targets.wise0855.gaia_in_aperture;
  assert.equal(inAp.length, 1);
  assert.equal(inAp[0].g.toFixed(1), n.APERTURE_NEIGHBOUR.wise0855.g.toFixed(1));
  assert.equal(inAp[0].sep_from_target_arcsec.toFixed(1), n.APERTURE_NEIGHBOUR.wise0855.sepArcsec.toFixed(1));
  assert.deepEqual(Object.keys(n.APERTURE_NEIGHBOUR), ["wise0855"]);
  assert.match(n.neighbourSentence("WISE 0855-0714", n.APERTURE_NEIGHBOUR.wise0855), /G = 16\.3 lies 6\.8″ from WISE 0855-0714, inside the measuring aperture/);
});

test("2.1: the Tools stability table puts magnitudes beside every floor percentage", async () => {
  const app = await text("App.tsx");
  assert.match(app, /floorsInMag\(`\$\{d\.source\}\. Rule: \$\{d\.settings\.rule\}`, fl\)/);
  assert.match(app, /floorsInMag\(typo\(c\.claim\), fl\)/);
  assert.match(app, /floorsInMag\(d\.floor_note \?\? "", fl\)/);
});

test("3.7: the official-targets panel says 'Stored cutouts on this server', not 'Observations available'", async () => {
  const p = await text("PositionNotice.tsx");
  assert.match(p, /OBSERVATIONS_AVAILABLE: "Stored cutouts on this server"/);
  assert.doesNotMatch(p, /"Observations available"/);
});

test("2.3: the time-gap buttons wrap instead of widening the page", async () => {
  const css = await text("styles.css");
  assert.match(css, /\.seg\.dm-baselines \{[^}]*flex-wrap: wrap[^}]*max-width: 100%/);
});

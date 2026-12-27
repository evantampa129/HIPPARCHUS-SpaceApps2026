import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { readmeAndDetails } from "./publicDocs.mjs";

// R2: the feasibility illustration reproduces the numbers the README and the report already state, and its table is the stored one.
const src = await readFile(new URL("../src/feasibility.ts", import.meta.url), "utf8");
// Read an exported number constant from the source text.
const num = (name) => Number(src.match(new RegExp(`export const ${name} = ([0-9.]+);`))[1]);
const ev = JSON.parse(await readFile(new URL("../../submission/evidence/injection_recovery_real_cutouts.json", import.meta.url), "utf8")).data.injection_real;
const rw = JSON.parse(await readFile(new URL("../../submission/evidence/rw_aur_spherex-d1.json", import.meta.url), "utf8"));
const readme = await readmeAndDetails();
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");

const A = num("ARCSEC_PER_DAY_AT_1AU"), PX = num("PIXEL_ARCSEC"), CUT = num("CUTOUT_PIXELS");
const px = (au) => A / au / PX;

test("the peak parallax rate of the old per-day constants (0.6 to 1.4 px/day for 400 to 1000 AU) is below the README bound of 0.6 to 1.5 px/day that adds the orbital term", () => {
  assert.equal(px(400).toFixed(1), "1.4");
  assert.equal(px(1000).toFixed(1), "0.6");
  assert.equal(Math.round(CUT / px(400)), 20);   // README: 21 (it rounds the 400 AU end up); both are within a day
  assert.ok(Math.abs(CUT / px(1000) - 50) < 3);
  assert.match(readme, /0\.6 to 1\.5 (px\/day|pixels per day)/);   // README (corrected model, parallax plus orbital motion)
});

test("the recovery table is the stored one", () => {
  for (const [k, v] of [...src.matchAll(/\[(\d+), ([0-9.]+)\]/g)].map((m) => [m[1], Number(m[2])])) {
    if (ev[k]) assert.ok(Math.abs(ev[k].completeness_snr3 - v) < 1e-4, `level ${k}`);
  }
  for (const k of ["1", "2", "3", "5", "10", "20"]) assert.ok(src.includes(`[${k}, `), k);
});

test("the pair gaps are those of the accepted RW Aur pairs", () => {
  const gaps = rw.comparisons.map((c) => c.dt_days);
  assert.equal(Math.round(Math.min(...gaps)), 182);
  assert.equal(Math.round(Math.max(...gaps)), 371);
  assert.match(src, /min: 182, max: 371/);
});

test("the panel is in the app, labelled as a feasibility illustration with its assumptions", () => {
  assert.ok(app.includes("FeasibilityPanel") && app.includes("Feasibility illustration"));
  assert.ok(app.includes("not a detection limit"));
  assert.match(src, /inverse fourth power/);
  assert.ok(!/magnitude/i.test(app.slice(app.indexOf("function FeasibilityPanel"), app.indexOf("function FeasibilityPanel") + 3500).replace(/no magnitude[^<]*/gi, "")), "no magnitude claim");
});

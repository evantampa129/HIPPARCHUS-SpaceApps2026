// Written mostly by an AI coding assistant (Anthropic Claude).
// The SIMULATED Planet X of the sky film: the same parallax and orbit as the existing model, projected at the film's position.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const load = async (name, swap = {}) => {
  let { outputText } = ts.transpileModule(await readFile(new URL(`../src/${name}.ts`, import.meta.url), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  for (const [from, to] of Object.entries(swap)) outputText = outputText.replaceAll(from, to);
  return `data:text/javascript,${encodeURIComponent(outputText)}`;
};
const ephemeris = await load("earthEphemeris");
const feasibility = await load("feasibility", { '"./earthEphemeris"': JSON.stringify(ephemeris) });
const F = await import(feasibility);
const P = await import(await load("planetX", { '"./feasibility"': JSON.stringify(feasibility) }));

// [ra, dec, mjd, f_east, f_north] from backend/hipparchus/motion_parallax.parallax_factors (astropy, built-in ephemeris).
const ASTROPY = [
  [269.4463, 4.7667, 60800, 0.7189, 0.3364], [269.4463, 4.7667, 60950, -0.9844, -0.0699], [269.4463, 4.7667, 61100, 0.9368, -0.1566], [269.4463, 4.7667, 61300, -0.999, 0.0532],
  [133.76, -7.2424, 60800, -0.975, 0.2765], [133.76, -7.2424, 60950, 0.8045, 0.016], [133.76, -7.2424, 61100, -0.4634, -0.2406], [133.76, -7.2424, 61300, 0.6482, 0.1416],
  [331.1, -56.8, 60800, 0.9217, 0.4222], [331.1, -56.8, 60950, -0.5936, -0.6998], [331.1, -56.8, 61100, 0.1842, 0.735], [331.1, -56.8, 61300, -0.3904, -0.7487],
];

test("the parallax agrees with the backend's astropy parallax factors, in size and in direction", () => {
  const au = 500, scale = F.ARCSEC_PER_RAD / au;
  for (const [ra, dec, mjd, east, north] of ASTROPY) {
    const o = P.planetXOffset(ra, dec, au, mjd, mjd);   // at the middle date the orbit adds nothing
    assert.ok(Math.abs(o.east / scale - east) < 0.03 && Math.abs(o.north / scale - north) < 0.03, `${ra} ${dec} ${mjd}: ${o.east / scale} ${o.north / scale}`);
  }
});

test("on the ecliptic the change between two dates is the existing model's parallax and orbit", () => {
  const e = (23.4392911 * Math.PI) / 180, au = 700, gap = 120, start = 61000;
  for (const lon of [10, 100, 250]) {
    const l = (lon * Math.PI) / 180;
    const ra = ((Math.atan2(Math.sin(l) * Math.cos(e), Math.cos(l)) * 180) / Math.PI + 360) % 360;
    const dec = (Math.asin(Math.sin(e) * Math.sin(l)) * 180) / Math.PI;
    const a = P.planetXOffset(ra, dec, au, start, start), b = P.planetXOffset(ra, dec, au, start + gap, start);
    const want = F.displacement(au, gap, start - 51544, lon);
    const orbit = want.orbitalArcsec;
    const total = Math.hypot(b.east - a.east, b.north - a.north);
    // the two terms lie along one line on the ecliptic: they add or cancel, depending on the season
    assert.ok([want.parallaxArcsec + orbit, Math.abs(want.parallaxArcsec - orbit)].some((v) => Math.abs(total - v) < 0.5), `${lon}: ${total} against ${want.parallaxArcsec} and ${orbit}`);
  }
});

test("a farther body swings less, and the swing is 1 AU seen from its distance", () => {
  assert.ok(Math.abs(P.planetXSwing(1000) - 206.26) < 0.01);
  assert.ok(P.planetXSwing(P.PLANET_X_AU.max) < P.planetXSwing(P.PLANET_X_AU.min));
});

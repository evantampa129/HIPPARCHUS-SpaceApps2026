import assert from "node:assert/strict";
import { test } from "node:test";
import { build } from "esbuild";

// Item 1.5: the frontend displacement uses the Earth table generated from astropy and gives the same numbers as the backend module.
const out = await build({ entryPoints: [new URL("../src/feasibility.ts", import.meta.url).pathname], bundle: true, write: false, format: "esm", platform: "node" });
const mod = await import("data:text/javascript;base64," + Buffer.from(out.outputFiles[0].text).toString("base64"));
const { displacement, assess } = mod;

test("1000 AU over a full year: parallax about 0, orbital about 41 arcsec", () => {
  const d = displacement(1000, 365.25, 0, 0);
  assert.ok(d.parallaxArcsec < 3);
  assert.ok(Math.abs(d.orbitalArcsec - 41) < 0.5);
});

test("1000 AU at half a year: peak about 2 x 206 arcsec times the projection factor", () => {
  const d = displacement(1000, 182.625, 0, 0);
  assert.ok(Math.abs(d.maxArcsec - d.orbitalArcsec - 2 * 206.265) < 3);
  assert.ok(Math.abs(d.parallaxArcsec - 2 * 206.265 * d.projection) < 3);
});

test("500 AU in 182 days: parallax at most about 134 px, and the verdict follows the corrected number", () => {
  let peak = 0;
  for (let s = 0; s < 365; s += 15) for (let l = 0; l < 360; l += 15) peak = Math.max(peak, displacement(500, 182, s, l).parallaxArcsec / 6.15);
  assert.ok(peak > 130 && peak <= 134.5);
  assert.equal(assess(500, 182, 20, 0, 0).stays, false);
  assert.equal(assess(1500, 2, 20, 0, 0).stays, true);
  assert.match(assess(500, 182, 20, 0, 0).motion, /left the 29-pixel cutout/);
});

test("the aperture, the cutout and outside the cutout are told apart, and one day is singular", () => {
  const near = assess(1500, 1, 20, 0, 0), mid = assess(1000, 10, 20, 0, 90), far = assess(500, 182, 20, 0, 0);
  assert.ok(near.inAperture && near.stays);
  assert.ok(!mid.inAperture && mid.stays);
  assert.match(mid.motion, /outside the 2-pixel aperture, and photometry at a fixed position does not recover it/);
  assert.ok(!far.inAperture && !far.stays);
  assert.match(near.motion, /in 1 day,/);
  for (const v of [near, mid, far]) assert.ok(!/caught/.test(v.summary));
});

test("matches the backend module for a sample", () => {
  const d = displacement(400, 100, 40, 90);
  assert.ok(Math.abs(d.actualArcsec - 170.768) < 0.01, String(d.actualArcsec)); // value from backend hipparchus.distant_displacement
  assert.ok(d.actualArcsec <= d.maxArcsec + 1e-9);
});

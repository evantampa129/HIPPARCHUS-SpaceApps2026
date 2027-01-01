// Guards the flux-ratio to magnitude conversions and the notes that go with them.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/magnitude.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const M = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const near = (a, b, e = 0.006) => assert.ok(Math.abs(a - b) < e, `${a} vs ${b}`);

test("a ratio of 2.56 is about -1.02 mag, brighter; a ratio of 1/2.56 is +1.02 mag, fainter", () => {
  near(M.deltaMag(2.56), -1.02);
  near(M.deltaMag(1 / 2.56), 1.02);
  assert.equal(M.deltaMag(1), 0);
  assert.equal(M.deltaMagText(2.56), "\u22121.02 mag, brighter");
  assert.equal(M.deltaMagText(1 / 2.56), "+1.02 mag, fainter");
  assert.equal(M.deltaMagText(1), "0.00 mag, no change");
});

test("a floor of 10% is 0.10 mag and a floor of 2.3% is 0.025 mag", () => {
  assert.equal(M.fmtSize(M.floorMag(0.10)), "0.10");
  assert.equal(M.fmtSize(M.floorMag(0.023)), "0.025");
  assert.equal(M.floorMag(0), 0);
});

test("the error in magnitudes is 1.0857 sigma_f / f", () => {
  near(M.sigmaMag(0.1, 1), 0.10857, 1e-4);
  near(M.sigmaMag(5, 50), 0.10857, 1e-4);
  near(M.MAG_PER_LN, 1.0857, 1e-4);
});

test("the AB magnitude of 1 uJy is 23.9 and 100 uJy is 18.9", () => {
  near(M.abMag(1), 23.9, 1e-9);
  near(M.abMag(100), 18.9, 1e-9);
  assert.equal(M.apertureMicroJy(1e-12, 1), 1);
});

test("a ratio at or below zero, a missing value or a value that is not finite gives no magnitude, never NaN", () => {
  for (const bad of [0, -1, -0.5, null, undefined, NaN, Infinity, -Infinity]) {
    assert.equal(M.deltaMag(bad), null, String(bad));
    assert.equal(M.deltaMagText(bad), null, String(bad));
    assert.equal(M.abMag(bad), null, String(bad));
    assert.equal(M.floorMag(bad === 0 ? -1 : bad), null, String(bad));
    assert.equal(M.sigmaMag(1, bad), null, String(bad));
    assert.equal(M.pairMagnitudes({ flux_ratio: bad }), null, String(bad));
    assert.equal(M.magLine({ flux_ratio: bad }), null, String(bad));
  }
  assert.equal(M.sigmaMag(NaN, 1), null);
  assert.equal(M.sigmaMag(-1, 1), null);
  assert.equal(M.apertureMicroJy(1, null), null);
  assert.equal(M.apertureMicroJy(1, 0), null);
  assert.equal(M.pairMagnitudes(null), null);
});

test("a pair gives the change, its photon-noise error, the two floors and, only with a pixel solid angle, the absolute magnitudes", () => {
  const p = { flux_ratio: 2.56, delta_flux_err: 0.5, flux_a: { flux: 10, flux_err: 0.3 }, flux_b: { flux: 25.6, flux_err: 0.4 }, lambda_a_um: 3.12, lambda_b_um: 3.15, calibration_floor: 0.023, calibration_floor_conservative: 0.10 };
  const m = M.pairMagnitudes(p);
  near(m.dm, -1.02);
  near(m.dmErr, 1.0857 * (0.5 / 10) / 2.56, 1e-6);
  assert.equal(M.fmtSize(m.floorCentral), "0.025");
  assert.equal(M.fmtSize(m.floorConservative), "0.10");
  assert.equal(m.ab, null);
  assert.equal(M.abLine(p), null);
  assert.match(M.magLine(p), /^In magnitudes: \u22121\.02 mag, brighter, \u00B10\.\d+ mag from photon noise\. Calibration allowance: 0\.025 mag \(central\), 0\.10 mag \(cautious\)\.$/);
  const q = { ...p, sr_per_pixel: 1e-12 / 1e1 };
  const mq = M.pairMagnitudes(q);
  assert.ok(mq.ab && mq.ab.b < mq.ab.a, "the later photo is brighter, so its magnitude is smaller");
  assert.match(M.abLine(q), /AB magnitude at \u03BB = 3\.12 \u00B5m \(SPHEREx\), aperture only: .* earlier; AB magnitude at \u03BB = 3\.15 \u00B5m \(SPHEREx\), aperture only: .* later\./);
  assert.ok(!/NaN|undefined|Infinity/.test(M.magLine(q) + M.abLine(q)));
});

test("a pair with no floor or no error still gives the change and says nothing false about the rest", () => {
  const m = M.pairMagnitudes({ flux_ratio: 0.5 });
  near(m.dm, 0.7526, 1e-3);
  assert.equal(m.dmErr, null);
  assert.equal(m.floorCentral, null);
  assert.equal(M.magLine({ flux_ratio: 0.5 }), "In magnitudes: +0.75 mag, fainter.");
});

test("the optical against infrared note is worded as the plan says", () => {
  assert.equal(M.OPTICAL_VS_INFRARED_NOTE, "Optical (ASAS-SN) and infrared (SPHEREx) magnitude changes are not directly comparable; the comparison is qualitative.");
});

test("floorsInMag puts the size in magnitudes beside each floor percentage, once, and touches nothing else", () => {
  assert.equal(M.floorsInMag("central floor 2.3%, cautious 10.0%"), "central floor 2.3% (0.025 mag), cautious 10.0% (0.10 mag)");
  assert.equal(M.floorsInMag("the cautious 10% calibration allowance and the 2.3% one"), "the cautious 10% (0.10 mag) calibration allowance and the 2.3% (0.025 mag) one");
  assert.equal(M.floorsInMag("Within the calibration floor of 2.3%: stable at that level."), "Within the calibration floor of 2.3% (0.025 mag): stable at that level.");
  const once = M.floorsInMag("floor 2.3%");
  assert.equal(M.floorsInMag(once), once, "a text that already carries the magnitude is left as it is");
  assert.equal(M.floorsInMag("68% interval, 12.3% and 42.3%, 5σ"), "68% interval, 12.3% and 42.3%, 5σ", "other percentages are not floors");
  assert.equal(M.floorsInMag("floor 3.1%", [0.031]), "floor 3.1% (0.033 mag)", "a pair's own floor");
  assert.equal(M.floorsInMag("floor 2.3%", [null, undefined, -1]), "floor 2.3%");
});

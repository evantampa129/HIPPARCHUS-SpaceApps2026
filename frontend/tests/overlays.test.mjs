import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// overlays.ts has only type imports, so it is transpiled and loaded on its own.
const source = await readFile(new URL("../src/overlays.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const O = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const geom = { x: 2, y: 2, aperture_radius_px: 2, sky_annulus_px: [4, 7], n_aperture_px: 13, n_annulus_px: 0, aperture_runs: [7, 3, 11, 3, 17, 3, 22, 1], annulus_runs: [] };
const plane = (name, runs, n_set, n_in_aperture = 0, extra = {}) => ({ name, bit: 4, named: true, role: "reject", meaning: "m", pipeline_definition: "", n_set, n_in_aperture, n_in_annulus: 0, runs, ...extra });
const u = (extra = {}) => ({ available: true, unit: "MJy/sr", quantity: "q", note: "n", message: null, grid: [[1]], min: 0.02, median: 0.03, max: 0.5, n_finite: 1, n_nonfinite: 0, n_negative: 0, ...extra });

test("the overlay URL is the epoch pixel route with /overlays", () => {
  assert.equal(O.overlaysPath("0123456789abcdef", "OBS_1"), "/explore/pixels/0123456789abcdef/epoch/OBS_1/overlays");
});

test("runs are validated and expanded in row-major order; an invalid list draws nothing", () => {
  assert.equal(O.runsValid([3, 3, 10, 1], 12), true);
  for (const bad of [[0], [0, 0], [-1, 2], [3, 3, 11, 2], [0.5, 1], "x"]) assert.equal(O.runsValid(bad, 12), false, JSON.stringify(bad));
  assert.deepEqual([...O.runIndexSet([3, 3, 10, 1], 4, 3)], [3, 4, 5, 10]);
  assert.equal(O.runIndexSet([3, 3, 11, 2], 4, 3).size, 0);
});

test("planePixels gives column and row, and the aperture membership comes from the backend's aperture runs", () => {
  // 5 x 5 grid; the aperture runs cover flat indices 7-9, 11-13, 17-19 and 22 (a hand-made cross); flat 12 = (col 2, row 2), 3 = (3, 0), 22 = (2, 4)
  const px = O.planePixels(plane("HOT", [3, 1, 12, 1, 22, 1], 3, 2), geom, [5, 5]);
  assert.deepEqual(px, [{ i: 3, j: 0, inAperture: false }, { i: 2, j: 2, inAperture: true }, { i: 2, j: 4, inAperture: true }]);
  assert.deepEqual(O.planePixels(plane("X", [], 0), geom, [5, 5]), []);
});

test("sigma scale and legend use the backend's own numbers and never an invented one", () => {
  assert.deepEqual(O.sigmaScale(u()), { lo: 0.02, hi: 0.5 });
  assert.equal(O.sigmaScale(u({ available: false, grid: null, min: null, max: null })), null);
  assert.equal(O.sigmaScale(null), null);
  const t = O.sigmaLegend(u({ n_nonfinite: 2, n_negative: 1 }));
  assert.match(t, /from 0\.0200 \(dark\) to 0\.5000 \(bright\) MJy\/sr; median 0\.0300 MJy\/sr/);
  assert.match(t, /3 pixels without a value \(shown grey\): 2 missing or not finite, 1 with a negative variance/);
  assert.doesNotMatch(O.sigmaLegend(u()), /without a value/);
  assert.equal(O.fmtSigma(null), "no value"); assert.equal(O.fmtSigma(NaN), "no value"); assert.equal(O.fmtSigma(0), "0.0000"); assert.equal(O.fmtSigma(0.0001), "1.00e-4");
});

test("plane texts: counts, role, option label, default plane", () => {
  assert.match(O.planeCounts(plane("HOT", [0, 4], 4, 1), { ...geom }), /4 pixels set in the cutout: 1 inside the photometry aperture \(r = 2 px\) and 0 in the sky annulus \(4–7 px\)/);
  assert.equal(O.planeCounts(plane("HOT", [], 0), geom), "No pixel of this cutout has this flag set.");
  assert.match(O.planeRoleText(plane("HOT", [], 0)), /reject-level/);
  assert.match(O.planeRoleText(plane("DICHROIC", [], 0, 0, { role: "warning" })), /warning, not a rejection/);
  assert.match(O.planeRoleText(plane("SOURCE", [], 0, 0, { role: "other" })), /do not use this plane/);
  assert.match(O.planeRoleText(plane("unnamed bit 5", [], 0, 0, { named: false, role: "other" })), /Not named/);
  assert.equal(O.planeOptionLabel(plane("HOT", [], 3)), "HOT (bit value 4) · 3 px");
  assert.equal(O.defaultPlane([plane("A", [], 0), plane("B", [0, 1], 1)]), "B");
  assert.equal(O.defaultPlane([plane("A", [], 0)]), "A"); assert.equal(O.defaultPlane([]), "");
});

const data = (extra = {}) => ({ uncertainty: u(), flags: { available: true, message: null, planes: [plane("HOT", [0, 2], 2, 1)] }, ...extra });
// Build an overlay state with the given overrides.
const st = (extra) => ({ sigmaOn: false, flagOn: false, plane: "HOT", data: null, loading: false, error: null, ...extra });

test("status line: silent when off, loading, error, and each overlay's own message", () => {
  assert.equal(O.overlayStatus(st({})), "");
  assert.equal(O.overlayStatus(st({ sigmaOn: true, loading: true })), "Loading overlay data…");
  assert.equal(O.overlayStatus(st({ sigmaOn: true, error: "404 Not Found" })), "Overlay data unavailable (404 Not Found).");
  const s = O.overlayStatus(st({ sigmaOn: true, data: data() }));
  assert.match(s, /Showing the stored 1σ uncertainty, 0\.0200 to 0\.5000 MJy\/sr/); assert.match(s, /not a measurement and not a calibrated error bar/);
  assert.equal(O.overlayStatus(st({ flagOn: true, data: data() })), "HOT: 2 pixels outlined, 1 of them inside the aperture.");
  assert.equal(O.overlayStatus(st({ flagOn: true, plane: "HOT", data: data({ flags: { available: true, message: null, planes: [plane("HOT", [], 0)] } }) })), "HOT: no pixel is set; nothing is outlined.");
});

test("epochs without variance or without named planes get a plain message, never an empty widget", () => {
  const noVar = data({ uncertainty: u({ available: false, grid: null, min: null, max: null, median: null, message: "No pixel of this epoch has a finite, non-negative variance, so no uncertainty map can be drawn." }) });
  assert.match(O.overlayStatus(st({ sigmaOn: true, data: noVar })), /no uncertainty map can be drawn/);
  assert.match(O.overlayStatus(st({ flagOn: true, data: data({ flags: { available: false, message: "The stored cutout could not be re-read.", planes: [] } }) })), /could not be re-read/);
  assert.match(O.overlayStatus(st({ flagOn: true, data: data({ flags: { available: true, message: "The FLAGS extension of this cutout names no plane and sets no bit.", planes: [] } }) })), /names no plane/);
  assert.equal(O.overlayStatus(st({ flagOn: true, data: data({ flags: { available: true, message: null, planes: [] } }) })), "The file names no flag plane.");
  assert.equal(O.overlayStatus(st({ flagOn: true, plane: "", data: data() })), "Choose a flag plane.");
});

test("both overlays on at once: the two sentences are joined", () => {
  const s = O.overlayStatus(st({ sigmaOn: true, flagOn: true, data: data() }));
  assert.match(s, /Showing the stored 1σ.*HOT: 2 pixels outlined/s);
});

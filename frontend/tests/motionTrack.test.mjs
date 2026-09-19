import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// motionTrack.ts has no imports, so it is transpiled and loaded on its own.
const source = await readFile(new URL("../src/motionTrack.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const M = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const ra0 = 150, dec0 = 0, t0 = 60000;
// Three selected epochs moving 2 arcsec/yr east and -1 arcsec/yr north, plus one unselected outlier.
const at = (yr, sel = true, obs = "E") => ({ obs_id: `${obs}${yr}`, mjd: t0 + yr * 365.25, ra: ra0 + (2 * yr) / 3600, dec: dec0 - (1 * yr) / 3600, sx_px: 0.1, sy_px: 0.2, pix_arcsec: 6, selected: sel });
const track = (extra = {}) => ({
  label: "EXPERIMENTAL", name: "T", published: null,
  fit: { status: "measured", ref_ra_deg: ra0, ref_dec_deg: dec0, t0_mjd: t0, mu_E_arcsec_yr: 2, mu_N_arcsec_yr: -1, mu_E_err: 0.1, mu_N_err: 0.2, n_selected: 3, baseline_days: 365 },
  epochs: [at(1), at(-1), at(0), at(0.5, false, "X")], ...extra,
});

test("points are the selected epochs, oldest first, in arcsec from the reference with errors in arcsec", () => {
  const p = M.trackPoints(track());
  assert.deepEqual(p.map((x) => x.obs_id), ["E-1", "E0", "E1"]);
  assert.ok(Math.abs(p[0].e + 2) < 1e-6 && Math.abs(p[0].n - 1) < 1e-6);
  assert.ok(Math.abs(p[2].e - 2) < 1e-6 && Math.abs(p[2].n + 1) < 1e-6);
  assert.ok(Math.abs(p[0].se - 0.6) < 1e-9 && Math.abs(p[0].sn - 1.2) < 1e-9);
});

test("the fitted line passes through the points of an exact straight motion", () => {
  const t = track(), p = M.trackPoints(t);
  for (const q of p) {
    const f = M.fitAt(t, p, q.mjd);
    assert.ok(Math.abs(f.e - q.e) < 1e-6 && Math.abs(f.n - q.n) < 1e-6);
  }
});

test("the view box is square, covers every point and the line, and puts east on the left", () => {
  const t = track(), p = M.trackPoints(t), line = [M.fitAt(t, p, p[0].mjd), M.fitAt(t, p, p[2].mjd)];
  const v = M.viewBox(p, line);
  for (const q of p) { assert.ok(-q.e >= v.x && -q.e <= v.x + v.size); assert.ok(-q.n >= v.y && -q.n <= v.y + v.size); }
  assert.ok(v.size >= 4);
  assert.deepEqual(M.viewBox([], []), { x: -1, y: -1, size: 2 });
});

test("a frame never shows fewer than one or more than all points", () => {
  assert.equal(M.visibleCount(0, 5), 1);
  assert.equal(M.visibleCount(4, 5), 5);
  assert.equal(M.visibleCount(99, 5), 5);
  assert.equal(M.visibleCount(-3, 5), 1);
  assert.equal(M.visibleCount(2.9, 5), 3);
  assert.equal(M.visibleCount(0, 0), 0);
});

test("a response is drawn only when EXPERIMENTAL, measured and with two selected epochs", () => {
  assert.equal(M.validTrack(track()), true);
  assert.equal(M.validTrack(track({ label: "measured" })), false);
  assert.equal(M.validTrack(track({ fit: { ...track().fit, status: "not measurable" } })), false);
  assert.equal(M.validTrack(track({ epochs: [at(0)] })), false);
  assert.equal(M.validTrack(null), false);
});

test("the summary states the fit and, when stored, the published value", () => {
  assert.match(M.summary(track()), /2\.00 ± 0\.10 arcsec\/yr east, -1\.00 ± 0\.20 north \(2\.24 in total\) from 3 epochs over 365 days/);
  const withPub = track({ published: { source: "s", published_mu_E_arcsec_yr: 1.9, published_mu_N_arcsec_yr: -1.1 } });
  assert.match(M.summary(withPub), /Published: 1\.90 east, -1\.10 north/);
  assert.match(M.summary(track({ published: { source: "s", published_mu_total_arcsec_yr: 8.1 } })), /Published total: 8\.10 arcsec\/yr/);
});

test("mjdDate gives the calendar day", () => {
  assert.equal(M.mjdDate(60000), "2023-02-25");
});

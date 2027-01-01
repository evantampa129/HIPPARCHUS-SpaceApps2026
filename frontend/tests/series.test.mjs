// Guards the chart data series (wavelength, flux, light curve, timeline) and their frames.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/series.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
const ep = (id, mjd, wl, usable = true) => ({ obs_id: id, mjd, date_obs: `2025-09-0${mjd - 60000}T00:00:00`, wavelength_um: wl, usable });
const E = [ep("a", 60001, 0.75), ep("b", 60003, 0.75), ep("c", 60005, 0.9, false), ep("d", 60006, 0.75)];
// A photometry value with its error.
const ph = (flux, err) => ({ flux, flux_err: err });
const P = [{ a: "a", b: "b", flux_a: ph(10, 0.5), flux_b: ph(14, 0.6) }, { a: "a", b: "d", flux_a: ph(12, 0.4), flux_b: ph(15, 0.2) }];

test("the wavelength series has every epoch, rejected ones marked, with the values of the analysis", () => {
  const s = m.wavelengthSeries(E);
  assert.equal(s.length, 4);
  assert.deepEqual(s.map((p) => p.y), [0.75, 0.75, 0.9, 0.75]);
  assert.equal(s[2].usable, false);
  assert.match(s[2].label, /^c, 2025-09-05, 0\.900 µm, rejected$/);
});

test("the flux series has only epochs in a valid pair, the mean over their pairs and the largest error", () => {
  const s = m.fluxSeries(E, P);
  assert.deepEqual(s.map((p) => p.id), ["a", "b", "d"], "epoch c is in no valid pair");
  assert.equal(s[0].y, 11);          // mean of 10 and 12
  assert.equal(s[0].err, 0.5);       // larger of 0.5 and 0.4
  assert.equal(s[1].y, 14);
  assert.match(s[0].label, /in 2 valid pairs$/);
  assert.match(s[1].label, /in 1 valid pair$/);
  assert.deepEqual(m.fluxSeries(E, []), []);
});

test("the frame maps the data inside the margins, earlier to the left and larger values up, and pads so nothing sits on the edge", () => {
  const pts = m.fluxSeries(E, P);
  const f = m.frame(pts, 900, 230, { l: 60, r: 10, t: 10, b: 30 });
  assert.ok(f.x(60001) >= 60 && f.x(60006) <= 890 && f.x(60001) < f.x(60006));
  assert.ok(f.y(15) < f.y(10), "a larger flux is drawn higher (smaller y)");
  for (const p of pts) { const y = f.y(p.y); assert.ok(y > 10 && y < 200, `y ${y}`); }
  assert.ok(f.xTicks.length >= 2 && f.yTicks.length >= 2);
  assert.ok(f.yTicks.every((t) => t >= f.yMin && t <= f.yMax));
});

test("a single point and an empty list do not break the frame", () => {
  assert.equal(m.frame([], 900, 230, { l: 1, r: 1, t: 1, b: 1 }), null);
  const f = m.frame([{ id: "x", mjd: 60000, y: 3, err: null, usable: true, label: "" }], 900, 230, { l: 60, r: 10, t: 10, b: 30 });
  assert.ok(Number.isFinite(f.x(60000)) && Number.isFinite(f.y(3)));
});

test("item 16: the light curve uses only the epochs paired with the shown pair, with the pairs' own flux and error, dates not MJD", () => {
  assert.equal(m.mjdDate(40587), "1970-01-01");
  assert.equal(m.mjdDate(60920), "2025-09-02");
  const lc = m.lightCurve(E, P.map((p) => ({ ...p, calibration_floor: 0.03 })), { a: "a", b: "b" });
  assert.deepEqual(lc.points.map((q) => q.id), ["a", "b", "d"], "c is rejected and in no pair");
  assert.equal(lc.lamMin, 0.75); assert.equal(lc.lamMax, 0.75);
  assert.equal(lc.floor, 0.03);
  assert.equal(lc.first, m.mjdDate(60001)); assert.equal(lc.last, m.mjdDate(60006));
  assert.equal(m.lightCurve(E, [], { a: "a", b: "b" }), null, "no valid pair, no curve");
  assert.equal(m.lightCurve(E, P, null), null);
});

test("the flux axis ends on labelled gridlines, so the lowest points are never below the lowest label (audit 2026-12-16)", () => {
  const pts = [80.3, 83.2, 99.9, 150, 212.9].map((y, i) => ({ id: `p${i}`, mjd: 60920 + i * 80, y, err: 0.6, usable: true, label: "" }));
  const f = m.frame(pts, 900, 230, { l: 62, r: 16, t: 12, b: 34 });
  assert.ok(f.yTicks[0] <= Math.min(...pts.map((p) => p.y - 0.6)), "a labelled line below the lowest point");
  assert.ok(f.yTicks[f.yTicks.length - 1] >= Math.max(...pts.map((p) => p.y + 0.6)), "a labelled line above the highest point");
  for (const p of pts) assert.ok(f.y(p.y) > 12 + 5 && f.y(p.y) < 230 - 34 - 5, "no point touches the edge");
});

test("the timeline layout keeps every dot at its own date and separates dots that would overlap (audit 2026-12-16)", () => {
  // 56 epochs in 3 visits: 19, 19 and 18 dots within a few pixels of each other.
  const xs = [...Array(19).keys()].map((k) => 100 + k * 0.4).concat([...Array(19).keys()].map((k) => 400 + k * 0.3), [...Array(18).keys()].map((k) => 800 + k * 0.2));
  const { offsets, rows } = m.beeswarm(xs, 11, 11);
  assert.equal(offsets.length, 56);
  for (let a = 0; a < xs.length; a++) for (let b = a + 1; b < xs.length; b++) {
    const near = Math.abs(xs[a] - xs[b]) < 11 && Math.abs(offsets[a] - offsets[b]) < 11;
    assert.ok(!near, `dots ${a} and ${b} overlap`);
  }
  assert.ok(rows >= 19 && rows <= 20);
  assert.deepEqual(m.beeswarm([5, 500], 11, 11).offsets, [0, 0], "dots that do not collide stay on the axis");
});

test("a long axis label is wrapped so it fits along the axis (audit 2026-12-16: it was cut at '...aperture pi')", () => {
  const label = "Brightness (MJy/sr summed over aperture pixels)";
  const lines = m.wrapLabel(label, 34);
  assert.ok(lines.length >= 2 && lines.every((l) => l.length <= 34), JSON.stringify(lines));
  assert.equal(lines.join(" "), label);
  assert.deepEqual(m.wrapLabel("Date", 34), ["Date"]);
  assert.deepEqual(m.wrapLabel("Supercalifragilisticexpialidocious-and-more-and-more", 34), ["Supercalifragilisticexpialidocious-and-more-and-more"]);
});

// Frontend tests of the exploratory combination views: pure helpers (combine.ts) and server-side rendering of the components (no browser, no network).
// The TypeScript sources are transpiled into node_modules/.cache (so that `react` resolves) with their relative imports pointed at the .mjs outputs.
import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import ts from "typescript";

const here = dirname(fileURLToPath(import.meta.url));
const src = join(here, "..", "src");
const out = join(here, "..", "node_modules", ".cache", "hipparchus-combine-tests");
mkdirSync(out, { recursive: true });
for (const f of ["combine.ts", "imaging.ts", "MotionOverlay.tsx", "CombinePanel.tsx", "CoaddSpectrum.tsx", "TargetEvidence.tsx", "api.ts", "targetEvidence.ts", "formMotion.ts", "motionLabel.ts"]) {
  const code = readFileSync(join(src, f), "utf8").replace(/^import ["']\.\/[^"']+\.css["'];?$/gm, "");
  const js = ts.transpileModule(code, { fileName: f, compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText
    .replace(/from "\.\/([A-Za-z]+)"/g, 'from "./$1.mjs"');
  writeFileSync(join(out, f.replace(/\.tsx?$/, ".mjs")), js);
}
// Import one of the transpiled modules from the cache folder.
const load = (n) => import(pathToFileURL(join(out, n)).href);
const C = await load("combine.mjs");
const { renderToStaticMarkup } = await import("react-dom/server");
const React = await import("react");
const h = React.createElement;
const Motion = (await load("MotionOverlay.mjs"));
const Panel = (await load("CombinePanel.mjs"));
const Coadd = (await load("CoaddSpectrum.mjs"));

const motion = {
  label: "prediction from stored proper motion, not a detection",
  objects: [{ id: "wise0855", name: "WISE 0855", pm_ra_masyr: -8123.7, pm_dec_masyr: 673.2, source: "submission/evidence/catalog_match.json",
    positions: [{ obs_id: "a", date_obs: "2025-08-01T00:00:00", mjd: 60888, year: 2025.6, ra: 1, dec: 1, x: 10, y: 12, in_image: true },
      { obs_id: "b", date_obs: "2026-08-01T00:00:00", mjd: 61253, year: 2026.6, ra: 1, dec: 1, x: 11.3, y: 12.1, in_image: true }],
    shift_first_to_last: { years: 1, east_arcsec: -8.12, north_arcsec: 0.67, total_arcsec: 8.15 } }],
  not_in_field: [], reason: null,
};
const combo = (over = {}) => ({
  analysis_id: "0123456789abcdef", op: "sum", weights_used: "ivar", background: "median", background_levels: [], ref: "A", shape: [21, 21],
  epochs: [{ obs_id: "A", detector: "SPHEREx-D1", mjd: 1, date_obs: "2025-01-01", wavelength_um: 1.1, bandwidth_um: 0.04, usable: true },
    { obs_id: "B", detector: "SPHEREx-D1", mjd: 2, date_obs: "2025-02-01", wavelength_um: 1.1, bandwidth_um: 0.04, usable: true }],
  compat: { detectors: ["SPHEREx-D1"], mixes_detectors: false, mixes_wavelengths: false, wavelength_span_um: 0, half_channel_limit_um: 0.02, mjd_span_days: 1,
    min_separation_days: 1, n_same_visit_pairs: 0, passes_measurement_rule: true, rejected_epochs: [], pairs: [] },
  visual_only: false, is_measurement: false, notice: "", warnings: [], notes: [], stats: { n_pixels: 441, n_valid: 400, valid_fraction: 0.907, median: 1, robust_sigma: 0.5, min: 0, max: 2, max_abs_z: null },
  excluded_pixels: [{ obs_id: "A", n_pixels: 441, flagged: 2, outside_footprint: 0, nonfinite: 0, no_variance: 0 }, { obs_id: "B", n_pixels: 441, flagged: 0, outside_footprint: 41, nonfinite: 0, no_variance: 0 }],
  bad_planes: ["HOT", "OUTLIER"], display: { kind: "flux", unit: "MJy/sr", lo: 0, hi: 10, stretch: "asinh", scale: "own" }, measured_pair_id: null, motion, pixels: null, ...over,
});
// A small combination spec used by the CSV tests.
const spec = () => ({
  analysis_ids: ["0123456789abcdef"], detectors: ["SPHEREx-D1"], ra: 76.956, dec: 30.401, n_empty_bins: 1, n_used: 4, n_input: 5, excluded: [{ obs_id: "x", reason: "rejected by the quality checks: saturated" }],
  mjd_min: 60000, mjd_max: 60200, date_min: "2023-02-25", date_max: "2023-09-13", weights: "inverse variance (1 / flux_err^2)", bin_um_requested: null, window_requested: [null, null],
  windows: [{ mjd_min: 60000, mjd_max: 60004, n: 3, date_min: "2023-02-25", date_max: "2023-03-01" }], releases: ["DR1"], dois: ["10.26131/IRSA678"], aperture_radius_px: 2, sky_annulus_px: [4, 7],
  units: { native: "MJy/sr summed over the aperture pixels", converted: "mJy inside the aperture, not the total flux" }, is_snapshot: false, notice: "",
  bins: [{ detector: "SPHEREx-D1", lambda_um: 1.1, lambda_lo_um: 1.08, lambda_hi_um: 1.12, n: 3, flux_mjy: 10.8, flux_err_mjy: 0.9, chi2_red_mjy: 3.2, flux: 108, flux_err: 9, chi2_red: 3.2,
    native_note: null, mjd_min: 60000, mjd_max: 60004, date_min: "2023-02-25", date_max: "2023-03-01", obs_ids: ["a", "b", "c"] },
  { detector: "SPHEREx-D1", lambda_um: 1.25, lambda_lo_um: 1.24, lambda_hi_um: 1.26, n: 1, flux_mjy: 5, flux_err_mjy: 1, chi2_red_mjy: null, flux: null, flux_err: null, chi2_red: null,
    native_note: "different n_pix", mjd_min: 60200, mjd_max: 60200, date_min: "2023-09-13", date_max: "2023-09-13", obs_ids: ["d"] }],
});

test("URL builders send the chosen options and nothing else", () => {
  const u = C.combineUrl("0123456789abcdef", { epochs: ["A", "B"], op: "sum", commonScale: true });
  assert.match(u, /^\/api\/combine\/0123456789abcdef\?/);
  const q = new URLSearchParams(u.split("?")[1]);
  assert.equal(q.get("epochs"), "A,B"); assert.equal(q.get("op"), "sum"); assert.equal(q.get("weights"), "auto"); assert.equal(q.get("common_scale"), "true"); assert.equal(q.get("ref"), null);
  assert.match(C.combineImageUrl("x", { epochs: ["A", "B"], op: "difference", ref: "B" }, "valid"), /image\.png\?.*kind=valid/);
  assert.equal(C.motionUrl("x"), "/api/combine/x/motion?");
  assert.equal(new URLSearchParams(C.spectrumUrl("x", { binUm: 0.05, mjdMin: 60000, mjdMax: null, extra: ["y", "z"] }).split("?")[1]).get("extra"), "y,z");
  assert.ok(!C.spectrumUrl("x", { mjdMax: null }).includes("mjd_max"));
});

test("selection rules: two or more, exactly two for difference and significance, at most 12", () => {
  assert.match(C.selectionProblem(1, "sum"), /at least two/);
  assert.equal(C.selectionProblem(2, "sum"), null);
  assert.equal(C.selectionProblem(12, "mean"), null);
  assert.match(C.selectionProblem(13, "mean"), /At most 12/);
  assert.match(C.selectionProblem(3, "difference"), /exactly two/);
  assert.match(C.selectionProblem(3, "significance"), /exactly two/);
  assert.equal(C.selectionProblem(2, "difference"), null);
});

test("the compatibility notice always says exploratory, and visual only when the rule fails", () => {
  assert.match(C.compatNotice(combo()), /Exploratory visualisation, not a measurement/);
  assert.doesNotMatch(C.compatNotice(combo()), /Visual only/);
  assert.match(C.compatNotice(combo({ visual_only: true })), /Visual only/);
});

test("grid to svg puts pixel centres on the half pixel with y flipped", () => {
  assert.deepEqual(C.gridToSvg(0, 0, 21), [0.5, 20.5]);
  assert.deepEqual(C.gridToSvg(10, 20, 21), [10.5, 0.5]);
});

test("dates and MJD agree (MJD 60000 is 2023-02-25)", () => {
  assert.equal(C.dateToMjd("2023-02-25"), 60000);
  assert.equal(C.mjdToDate(60000), "2023-02-25");
  assert.ok(Number.isNaN(C.dateToMjd("25/02/2023")) && Number.isNaN(C.dateToMjd("2023-13-45")));
});

test("ticks and pad", () => {
  assert.deepEqual(C.ticks(0, 10, 5), [0, 2, 4, 6, 8, 10]);
  const [lo, hi] = C.pad(1, 2); assert.ok(lo < 1 && hi > 2);
  const [a, b] = C.pad(5, 5); assert.ok(a < 5 && b > 5);
});

test("CSV export: provenance and caveat header, one row per bin, quoting, blanks for missing values", () => {
  const csv = C.spectrumCsv(spec(), "2026-11-27T00:00:00Z");
  const lines = csv.trimEnd().split("\n");
  const head = lines.filter((l) => l.startsWith("#")).join("\n");
  assert.match(head, /EXPLORATORY, not a calibrated spectrum/);
  assert.match(head, /DIFFERENT TIMES \(2023-02-25 to 2023-09-13; time window: all dates\)/);
  assert.match(head, /analysis 0123456789abcdef; RA 76.956 Dec 30.401; detectors SPHEREx-D1/);
  assert.match(head, /SPHEREx DR1 \(DOI 10\.26131\/IRSA678\); 4 of 5 exposures used/);
  assert.match(head, /Unit: mJy inside the aperture/);
  const rows = lines.filter((l) => !l.startsWith("#"));
  assert.equal(rows.length, 3);
  assert.match(rows[0], /^detector,lambda_um,.*flux_mJy_in_aperture,flux_err_mJy,chi2_red,date_min,date_max,exposures$/);
  assert.equal(rows[1], "SPHEREx-D1,1.1,1.08,1.12,3,10.8,0.9,3.2,2023-02-25,2023-03-01,a b c");
  assert.equal(rows[2].split(",")[7], "");                       // no chi2 for a single exposure
  const nat = C.spectrumCsv(spec(), "t", "native").split("\n").filter((l) => !l.startsWith("#"));
  assert.match(nat[0], /flux_MJy_per_sr_x_pixels/); assert.equal(nat[2].split(",")[5], "");   // the native sum was not combined for that bin
  const win = C.spectrumCsv({ ...spec(), window_requested: [60000, 60004] }, "t");
  assert.match(win, /restricted to MJD 60000 \.\. 60004/);
  const q = C.spectrumCsv({ ...spec(), bins: [{ ...spec().bins[0], detector: 'a,"b"' }] }, "t");
  assert.match(q, /"a,""b"""/);
});

test("observeUrl shows the backend's detail and drops stale answers", async (t) => {
  const pending = [];
  const orig = globalThis.fetch;
  t.after(() => { globalThis.fetch = orig; });
  globalThis.fetch = (_u, { signal }) => new Promise((resolve, reject) => pending.push({ signal, resolve, reject }));
  const values = [], errors = [];
  C.observeUrl("/a", (v) => values.push(v), (e) => errors.push(e))();
  C.observeUrl("/b", (v) => values.push(v), (e) => errors.push(e));
  C.observeUrl("/c", (v) => values.push(v), (e) => errors.push(e));
  assert.equal(pending[0].signal.aborted, true);
  pending[2].resolve(new Response(JSON.stringify({ detail: "Give between 2 and 12 epochs" }), { status: 422, statusText: "Unprocessable" }));
  pending[1].resolve(new Response(JSON.stringify("late")));
  pending[0].resolve(new Response(JSON.stringify("older")));
  await setImmediate(); await setImmediate();
  assert.deepEqual(errors, ["Give between 2 and 12 epochs"]);
  assert.deepEqual(values, ["late"]);          // /b was not aborted here (only /a was cancelled explicitly)
});

test("motion overlay: label, track, arrow, accessible name; nothing without objects; reason shown", () => {
  const svg = renderToStaticMarkup(h(Motion.default, { motion, shape: [21, 21] }));
  assert.match(svg, /prediction from stored proper motion, not a detection/);
  assert.match(svg, /polyline class="track"/); assert.match(svg, /polygon class="arrow"/); assert.match(svg, /role="img"/);
  // RULE CHANGE (owner): the path also carries a start ring and an end dot with a minimum drawn size, and a short label with the predicted shift.
  assert.equal((svg.match(/<circle class="pt"/g) ?? []).length, 2);
  assert.equal((svg.match(/<circle class="start"/g) ?? []).length, 1); assert.equal((svg.match(/<circle class="end"/g) ?? []).length, 1);
  assert.match(svg, /data-testid="motion-shift-label">predicted shift 8\.15″ over 1\.0 yr</);
  assert.equal(renderToStaticMarkup(h(Motion.default, { motion: { ...motion, objects: [] }, shape: [21, 21] })), "");
  const note = renderToStaticMarkup(h(Motion.MotionNotice, { motion }));
  assert.match(note, /Prediction from stored proper motion, not a detection/); assert.match(note, /-8123.7 mas\/yr/); assert.match(note, /8\.15 arcsec over 1\.00 years/);
  const none = renderToStaticMarkup(h(Motion.MotionNotice, { motion: { ...motion, objects: [], reason: "No overlay: nothing stored" } }));
  assert.match(none, /No predicted-motion overlay/); assert.match(none, /nothing stored/);
});

test("combine panel: notice, labelled controls, aria-live status, Show disabled until a valid selection", () => {
  const r = { analysis_id: "0123456789abcdef", epochs: [{ obs_id: "A", date_obs: "2025-01-01T00:00:00", wavelength_um: 1.1, usable: true }, { obs_id: "B", date_obs: "2025-02-01T00:00:00", wavelength_um: 1.1, usable: false }] };
  const html = renderToStaticMarkup(h(Panel.default, { r }));
  assert.match(html, /Exploratory visualisation, not a measurement/);
  assert.match(html, /role="status" aria-live="polite"/); assert.match(html, /Choose epochs, an operation, then press Show/);
  assert.equal((html.match(/type="checkbox"/g) ?? []).length, 3);        // two epochs and the common-scale option
  assert.match(html, /Difference A − B/); assert.match(html, /Significance map/); assert.match(html, /<button type="submit" disabled="">Show<\/button>/);
  assert.match(html, /· rejected/);
});

test("combine result: visual-only labelling, legend, validity map, stats, exclusions, motion label", () => {
  const noop = () => {};
  const ok = renderToStaticMarkup(h(Panel.CombineResult, { data: combo(), request: { epochs: ["A", "B"], op: "sum" }, showMotion: true, onMotion: noop }));
  assert.match(ok, /data-testid="compat-notice"/); assert.match(ok, /passes the compatibility rule/); assert.doesNotMatch(ok, /does not satisfy/);
  assert.match(ok, /data-testid="legend"/); assert.match(ok, /asinh stretch/); assert.match(ok, /Validity map/); assert.match(ok, /image\.png\?[^"]*kind=result/);
  assert.match(ok, /Flagged/); assert.match(ok, /41/); assert.match(ok, /data-testid="motion-overlay"/); assert.match(ok, /Show predicted positions/);
  const bad = renderToStaticMarkup(h(Panel.CombineResult, {
    data: combo({ visual_only: true, warnings: ["This combination mixes detectors (SPHEREx-D1, SPHEREx-D6). Visual only, not a measurement."], compat: { ...combo().compat, mixes_detectors: true, passes_measurement_rule: false }, motion: { ...motion, objects: [], reason: "No overlay: none stored" } }),
    request: { epochs: ["A", "B"], op: "sum" }, showMotion: true, onMotion: noop }));
  assert.match(bad, /does not satisfy the measurement compatibility rule/); assert.match(bad, /different detectors/); assert.match(bad, /mixes detectors/);
  assert.doesNotMatch(bad, /data-testid="motion-overlay"/); assert.match(bad, /No predicted-motion overlay/);
});

test("co-added view: labelled plot, caveat, table of bins, date range", () => {
  const html = renderToStaticMarkup(h(Coadd.CoaddView, { sp: spec(), unit: "mjy" }));
  assert.match(html, /role="img" aria-label="Co-added flux versus wavelength: 2 bins of 4 exposures taken between 2023-02-25 and 2023-09-13/);
  assert.match(html, /Exposures were taken at different times/); assert.match(html, /4 of 5 exposures used/); assert.match(html, /1 empty bins/);
  assert.match(html, /<th>χ²\/ν<\/th>/); assert.match(html, /3\.20/);
  const nat = renderToStaticMarkup(h(Coadd.CoaddView, { sp: spec(), unit: "native" }));
  assert.match(nat, /1 bins|2 bins/); assert.match(nat, /MJy\/sr/);
  const empty = renderToStaticMarkup(h(Coadd.CoaddView, { sp: { ...spec(), bins: [], n_used: 0 }, unit: "mjy" }));
  assert.match(empty, /0 bins/);
  const panel = renderToStaticMarkup(h(Coadd.default, { res: { analysis_id: "0123456789abcdef" } }));
  assert.match(panel, /Co-add of measurements taken at different times/); assert.match(panel, /Download this spectrum \(CSV\)/); assert.match(panel, /aria-live="polite"/);
});

test("a combination that contains an epoch with no wavelength renders (the span and the limit are unknown, not a crash)", () => {
  const data = combo({ compat: { ...combo().compat, wavelength_span_um: null, half_channel_limit_um: null, mixes_wavelengths: true, passes_measurement_rule: false },
    epochs: [{ obs_id: "N", detector: "SPHEREx-D4", mjd: 1, date_obs: "2025-01-01", wavelength_um: null, bandwidth_um: null, usable: false }, combo().epochs[1]] });
  const html = renderToStaticMarkup(h(Panel.CombineResult, { data, request: { epochs: ["N", "B"], op: "sum" }, showMotion: true, onMotion: () => {} }));
  assert.match(html, /span n\/a µm \(half a channel is n\/a µm\)/);
  assert.equal(C.fmtNum(null), "n/a"); assert.equal(C.fmtNum(NaN), "n/a"); assert.equal(C.fmtNum(1.23456, 3), "1.235");
});

test("the explainer of a rejected epoch says what is true: a ring about the predicted position only for stored evidence, 'rejected' when no flag plane is involved", async () => {
  const TE = await load("TargetEvidence.mjs");
  const edge = { obs_id: "e", mjd: 1, usable: false, issues: [{ code: "off_edge", severity: "reject", message: "too close to the edge" }] };
  const flagged = { obs_id: "f", mjd: 1, usable: false, issues: [{ code: "flagged_pixels", severity: "reject", message: "Pixels on the target are flagged: BLOOM (5 px)." }] };
  const a = renderToStaticMarkup(h(TE.FlagExplainer, { e: edge, glossary: {} }));
  assert.match(a, /REJECTED EPOCH/); assert.doesNotMatch(a, /FLAGGED EPOCH/); assert.doesNotMatch(a, /predicted for this exposure/);
  const b = renderToStaticMarkup(h(TE.FlagExplainer, { e: flagged, glossary: { BLOOM: "Part of a bloom." } }));
  assert.match(b, /FLAGGED EPOCH/); assert.match(b, /Part of a bloom/); assert.doesNotMatch(b, /predicted for this exposure/);
  assert.match(renderToStaticMarkup(h(TE.FlagExplainer, { e: flagged, glossary: {}, stored: true })), /position predicted for this exposure/);
});

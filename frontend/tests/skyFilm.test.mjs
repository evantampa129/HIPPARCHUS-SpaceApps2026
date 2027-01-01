// Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
// The sky film's player decisions: frame stepping, shared links, the sentences shown when there is nothing to compare.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const src = await readFile(new URL("../src/skyFilm.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const S = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const f = (lo, hi = lo, first = "2025-05-01", last = first) => ({ wavelength_min_um: lo, wavelength_max_um: hi, first_date: first, last_date: last });

test("the film loops in both directions", () => {
  assert.equal(S.stepIndex(2, 1, 3), 0);
  assert.equal(S.stepIndex(0, -1, 3), 2);
  assert.equal(S.stepIndex(0, 1, 0), 0);
});

test("a shared link round-trips, and a bad one is ignored", () => {
  const q = S.filmQuery(133.795129, -7.245147, "SPHEREx-D6", 12);
  assert.deepEqual(S.parseFilmQuery(q), { ra: 133.795129, dec: -7.245147, detector: "SPHEREx-D6", fov: 12 });
  for (const bad of ["", "?sky=", "?sky=400,0", "?sky=10,91", "?sky=abc,1", "?sky=10"]) assert.equal(S.parseFilmQuery(bad), null, bad);
  assert.deepEqual(S.parseFilmQuery("?sky=10,20,D9,500"), { ra: 10, dec: 20, detector: "SPHEREx-D3", fov: 6 });
});

test("nothing to compare is said in words", () => {
  const film = (n) => ({ visits: Array.from({ length: n }, () => f(1)), days: [] });
  assert.match(S.filmLimit(film(0), "visits"), /no usable picture/);
  assert.match(S.filmLimit(film(1), "visits"), /nothing to compare/);
  assert.equal(S.filmLimit(film(2), "visits"), "");
});

test("a change of wavelength between pictures is flagged", () => {
  assert.equal(S.wavelengthCaution([f(1.8), f(1.81)]), false);
  assert.equal(S.wavelengthCaution([f(1.65), f(2.2)]), true);
  assert.equal(S.wavelengthCaution([f(1.65)]), false);
});

test("dates and wavelengths read as one value or a range", () => {
  assert.equal(S.frameDates(f(1, 1, "2025-05-01", "2025-05-01")), "2025-05-01");
  assert.equal(S.frameDates(f(1, 1, "2025-05-01", "2025-05-06")), "2025-05-01 to 2025-05-06");
  assert.equal(S.frameWavelength(f(4.4, 5)), "4.40–5.00 µm");
});

test("the five challenge targets are offered", () => {
  assert.deepEqual(S.CHALLENGE_TARGETS.map((t) => t.id), ["barnard", "eps_indi_b", "wise0855", "rw_aur", "r_dra"]);
});

test("a position an object has moved away from is recognised", () => {
  const list = [{ id: "wise0855", ra: 133.759985, dec: -7.242397, was_ra: 133.795129, was_dec: -7.245147 }];
  assert.equal(S.movedFrom(list, 133.795129, -7.245147)?.id, "wise0855");
  assert.equal(S.movedFrom(list, 133.759985, -7.242397), undefined);   // 2.1 arcmin from the old position: the new one is not "moved from"
  assert.equal(S.movedFrom(list, 10, 10), undefined);
});

test("more exposures are offered only while asking can add some", () => {
  const f = { n_exposures: 8, n_failed: 0, n_available: 100, limit: 8 };
  assert.equal(S.canAddExposures(f, false), true);
  assert.equal(S.canAddExposures(f, true), false);                                   // asked already: the server's own cap
  assert.equal(S.canAddExposures({ ...f, n_exposures: 5, n_available: 5 }, false), false);
});

test("Gaia stars are drawn north up, east left, and moved to the frame's date", async () => {
  const { placeOnPicture, gaiaOnFrame } = S;
  const film = { ra: 100, dec: 60, size_px: 101, pixel_arcsec: 3, gaia: { status: "ok", sources: [{ id: "a", ra: 100, dec: 60, pmra: 0, pmdec: 6000, g: 10 }] } };
  const north = placeOnPicture(film, 100, 60 + 30 / 3600), east = placeOnPicture(film, 100 + 30 / 3600 / 0.5, 60);
  assert.ok(Math.abs(north.left - 50) < 0.01 && north.top < 50);
  assert.ok(east.left < 50 && Math.abs(east.top - 50) < 0.1);
  assert.equal(placeOnPicture(film, 101, 60), null);
  const [at] = gaiaOnFrame(film, 61041.0);                    // 2026.0: ten years at 6"/yr is 60" north of the catalogue place
  assert.ok(Math.abs(at.top - (50 - (60 / 303) * 100)) < 0.3 && at.fast);
});

test("a missing download is said, and an out-of-date position is named", () => {
  assert.equal(S.filmNotice({ n_failed: 0, archive_status: "live" }), "");
  assert.match(S.filmNotice({ n_failed: 3, archive_status: "live" }), /3 exposures could not be downloaded/);
  assert.match(S.filmNotice({ n_failed: 0, archive_status: "partial" }), /only in part/);
  assert.equal(S.movedWarning([{ code: "MOTION_UNKNOWN", target_id: null }]), null);
  const w = S.movedWarning([{ code: "CATALOGUE_POSITION_STALE", target_id: "barnard" }]);
  assert.equal(w.id, "barnard");
  assert.match(w.text, /old coordinates for Barnard's Star/);
});

test("zoom keeps the frame filled, the scale bar stays true, and a mark can be read as words", () => {
  assert.deepEqual(S.clampPan(1, 30, -30), { x: 0, y: 0 });
  assert.deepEqual(S.clampPan(2, 30, -10), { x: 25, y: -10 });
  const film = { size_px: 120, pixel_arcsec: 3 };                     // 360 arcsec wide
  assert.equal(S.scaleBar(film, 1).label, "1′");
  assert.ok(Math.abs(S.scaleBar(film, 2).percent - (60 / 360) * 200) < 1e-9);
  assert.equal(S.scaleBar(film, 4).label, "15″");
  assert.equal(S.offsetWords(film, { left: 25, top: 60 }), "90″ east, 36″ south");
});

test("a difference export includes both exposure sets and identifies missing provenance", () => {
  const reference = {...f(1.2), obs_ids: ["a"]};
  const frame = {...f(1.4), obs_ids: ["b", "c"]};
  const exposures = [{obs_id: "a"}, {obs_id: "b", prefix_bytes: 5760}, {obs_id: "other"}];
  const film = {visits: [reference, frame], exposures};
  const record = S.frameRecord(film, "visits", frame, true);
  assert.deepEqual(record.exposures, exposures.slice(0, 2));
  assert.deepEqual(record.missing_exposure_records, ["c"]);
  assert.deepEqual(record.reference.obs_ids, ["a"]);
  assert.equal(record.is_measurement, false);
  assert.equal(S.frameRecord(film, "visits", frame, false).reference, null);
});

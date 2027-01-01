// Item 0.5 (final list): the downloads the browser builds (print view, text, CSV, pair table, spectrum CSV) carry no download, run, query, build or save date.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile a source file from src/ and import it.
const load = async (f) => {
  const src = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
  return import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
};
const DATE = /\b20\d\d-\d\d-\d\d\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December) (?:\d{1,2}, )?20\d\d\b/g;
// A date may appear only when the caller put it there as an observation date of a shown epoch.
const OBS = ["2025-09-02", "2026-09-08"];
// Fail when the text holds a date that is not a stated observation date.
const clean = (what, text) => assert.deepEqual([...text.matchAll(DATE)].map((m) => m[0]).filter((d) => !OBS.includes(d)), [], `${what} carries a date`);

test("the print view, the text file and the CSV of a saved result have no save date", async () => {
  const S = await load("saveResult.ts");
  const info = { name: "RW Aurigae", title: "t", answer: "a", kindLabel: "k", dateA: "2025-09-02", dateB: "2026-09-08", numbers: [["Photos", "56 usable of 56"]], source: "SPHEREx", dois: [], link: "https://example.org/?star=rw_aur" };
  for (const [what, text] of [["print view", S.printHtml(info)], ["text file", S.textFile(info)], ["csv", S.csvFile(info)], ["citation", S.cite(info)]]) clean(what, text);
  assert.doesNotMatch(S.textFile(info), /Saved:/);
  assert.doesNotMatch(S.csvFile(info), /"saved"/);
});

test("the pair table CSV has no generation date", async () => {
  const P = await load("pairs.ts");
  const text = P.pairsCsv([], "RW Aurigae", "2099-01-01T00:00:00.000Z");
  clean("pair table", text);
  assert.doesNotMatch(text, /generated/);
});

test("the co-added spectrum CSV has no generation date, and keeps the observation dates it states", async () => {
  const C = await load("combine.ts");
  const sp = { window_requested: [null, null], date_min: "2025-09-02", date_max: "2026-09-08", weights: "w", analysis_ids: ["a"], ra: 1, dec: 2, detectors: ["SPHEREx-D1"], aperture_radius_px: 2, sky_annulus_px: [3, 4],
    releases: ["QR"], dois: [], n_used: 1, n_input: 1, units: { converted: "mJy", native: "MJy/sr" }, bins: [] };
  const text = C.spectrumCsv(sp, "2099-01-01T00:00:00.000Z");
  clean("spectrum csv", text);
  assert.doesNotMatch(text, /Generated/);
  assert.match(text, /2025-09-02 to 2026-09-08/);
});

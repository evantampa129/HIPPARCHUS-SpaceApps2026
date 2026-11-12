import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// The text file builders and the photometry rows, transpiled on the fly (both import-free apart from two small modules).
const tr = async (f, map = {}) => {
  let src = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  for (const [k, v] of Object.entries(map)) src = src.replace(`from "./${k}"`, `from "${v}"`);
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return `data:text/javascript,${encodeURIComponent(outputText)}`;
};
const S = await import(await tr("saveResult.ts"));
const X = await import(await tr("photometryExport.ts", { magnitude: await tr("magnitude.ts"), series: await tr("series.ts") }));
const ob = (release) => ({ provenance: { obs: { release } } });

test("the source line names the release of EACH photo", () => {
  assert.equal(S.photoSource(ob("DR1"), ob("QR3")), "Earlier photo: SPHEREx DR1; later photo: SPHEREx QR3. NASA/IPAC IRSA archive.");
  assert.equal(S.photoSource(ob("DR1"), ob("DR1")), "SPHEREx DR1, NASA/IPAC IRSA archive.");
  assert.equal(S.photoSource(undefined, undefined), "SPHEREx, NASA/IPAC IRSA archive.");
});
test("the text file writes σ, never the word sigma", () => {
  const txt = S.textFile({ name: "X", title: "X", answer: "a", kindLabel: "Not confirmed", numbers: [["Statistical significance", "6.1σ (threshold 5σ)"]], source: S.photoSource(ob("DR1"), ob("QR3")), dois: [], link: "l" });
  assert.ok(!/sigma/i.test(txt) && txt.includes("5σ") && txt.includes("DR1") && txt.includes("QR3"));
});
const ep = (id, usable, issues = []) => ({ obs_id: id, mjd: 60900, date_obs: "2025-09-01T10:00:00.000", wavelength_um: 1, usable, issues, provenance: { obs: { detector: "D1" } } });
const pairs = [{ a: "e1", b: "e2", flux_a: { flux: 1, flux_err: 0.1 }, flux_b: { flux: 2, flux_err: 0.1 }, sr_per_pixel: 1e-11 }];
const inp = (epochs) => ({ name: "S", ra: 1, dec: 2, detector: "D1", methodVersion: "m", citation: null, source: "stored", epochs, pairs });
test("used means in at least one valid pair, and every no has a reason", () => {
  const rows = X.photometryRows(inp([ep("e1", true, [{ code: "outside_band", severity: "warn" }]), ep("e2", true), ep("e3", true), ep("e4", true, [{ code: "outside_band", severity: "warn" }]), ep("e5", false, [{ code: "flagged_pixels", severity: "reject" }])]));
  const by = Object.fromEntries(rows.map((r, i) => [i + 1, r]));
  assert.equal(by[1].used, "yes"); assert.match(by[1].flag, /outside the nominal band.*it still entered a valid pair/);
  assert.equal(by[3].used, "no"); assert.match(by[3].flag, /in no valid pair/);
  assert.equal(by[4].used, "no"); assert.match(by[4].flag, /outside the nominal band.*in no valid pair/);
  assert.equal(by[5].used, "no"); assert.equal(by[5].flag, "flagged pixels on the target");
  for (const r of rows) assert.ok(r.used === "yes" || (r.flag !== "none" && r.flag !== ""));
  assert.match(X.USED_DEFINITION, /at least one valid pair/);
  assert.match(X.photometryVotable(inp([ep("e1", true)]), rows), /used in at least one valid pair/);
  assert.ok(/^[\x20-\x7e]*$/.test(X.photometryCsv(rows).split("\n")[0]));
});

test("the notes that come with the CSV define used and say every no has a reason", () => {
  const t = X.photometryNotes("RW Aurigae");
  assert.match(t, /used in at least one valid pair/);
  assert.match(t, /"no" means it was in no valid pair; the flag column then gives the reason/);
  assert.match(t, /date_utc, mjd, detector/);
});
test("the saved files name the frozen pair check, not an ensemble version", () => {
  assert.match(S.METHOD_LINE, /the frozen pair check/);
  assert.doesNotMatch(S.METHOD_LINE + S.cite({ name: "X", link: "l" }), /v2\.1/);
});

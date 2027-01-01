// Guards the wording of moving-object tracks: bearing words and match versus discovery.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const source = await readFile(new URL("../src/movers.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const V = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
// Build a moving-object track with the given match.
const track = (match) => ({ id: 1, n_detections: 6, n_frames: 6, n_visits: 3, speed_arcsec_per_hour: 20.4, bearing_deg: 270, rms_arcsec: 1, first_date: "a", last_date: "b", frames: {}, match });
test("bearing words", () => { assert.equal(V.bearingWord(270), "west"); assert.equal(V.bearingWord(359), "north"); assert.equal(V.bearingWord(45), "north-east"); });
test("a match is a match, not a discovery", () => {
  const l = V.trackLine(track({ status: "matched", name: "216 Kleopatra", separation_arcsec: 3, note: "" }));
  assert.match(l, /20\.4 arcsec per hour toward the west/); assert.match(l, /216 Kleopatra/); assert.match(l, /not a discovery/);
});
test("no match does not make a track new; unavailable passes the note on", () => {
  assert.match(V.trackLine(track({ status: "no_match", note: "" })), /does not make it new/);
  assert.match(V.trackLine(track({ status: "unavailable", note: "The JPL identification service could not be reached." })), /could not be reached/);
});
test("summary", () => {
  assert.match(V.moversSummary({ status: "ok", label: "l", reason: null, n_frames: 12, tracks: [] }), /not proof/);
  assert.equal(V.moversSummary({ status: "ok", label: "l", reason: null, n_frames: 12, tracks: [track({ status: "no_match", note: "" })] }), "1 moving track found in 12 frames.");
});
test("valid", () => { assert.ok(V.validMovers({ status: "ok", label: "l", tracks: [] })); assert.ok(!V.validMovers({ status: "x", tracks: [] })); });

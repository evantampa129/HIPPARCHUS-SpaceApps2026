// Guards the note that tells which shape each overlay draws for fast movers.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/gaiaFrame.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const G = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
// Build a catalogue frame for the given catalogue.
const frame = (catalogue) => ({ label: "x", catalogue, epoch_year: 2026.05, shape: [20, 20], status: "ok", reason: null,
  sources: [{ id: "1", g: 8, ra: 1, dec: 1, x: 3, y: 4, moves: true }, { id: "2", g: 14, ra: 1, dec: 1, x: 5, y: 6, moves: false }] });
test("round A7 item 14c: each overlay's note says the shape the code draws for its fast movers", () => {
  assert.match(G.gaiaCaption(frame("Gaia DR3 (gaiadr3.gaia_source)")), /1 fast-moving, drawn as squares\)/);
  const w = G.gaiaCaption(frame("CatWISE2020 (catwise_2020)"), "CatWISE2020");
  assert.match(w, /1 fast-moving, drawn as purple diamonds, the same shape as the other CatWISE sources\)/);
  assert.doesNotMatch(w, /squares/);
});

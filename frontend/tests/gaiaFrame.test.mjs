import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/gaiaFrame.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const G = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const ok = { label: "x", catalogue: "Gaia DR3 (gaiadr3.gaia_source)", epoch_year: 2026.05, shape: [20, 20], status: "ok", reason: null,
  sources: [{ id: "1", g: 8, ra: 1, dec: 1, x: 3, y: 4, moves: true }, { id: "2", g: 14, ra: 1, dec: 1, x: 5, y: 6, moves: false }] };

test("the caption names the catalogue, the count, the date and that it is display only", () => {
  assert.match(G.gaiaCaption(ok), /^Gaia DR3 \(gaiadr3\.gaia_source\): 2 sources in this frame, moved to 2026\.05 with their proper motion \(1 fast-moving, drawn as squares\)\. Display only\.$/);
  assert.match(G.gaiaCaption({ ...ok, sources: [ok.sources[1]] }), /1 source in this frame/);
});
test("a failed query is said as unavailable, not as zero sources", () => {
  assert.match(G.gaiaCaption({ ...ok, status: "unavailable", reason: "Gaia DR3 could not be reached: gator: Timeout", sources: [] }), /not shown: Gaia DR3 could not be reached/);
});
test("brighter sources get larger marks within bounds; the path and the validator", () => {
  assert.ok(G.markRadius(7) > G.markRadius(13));
  assert.equal(G.markRadius(null), 0.6);
  assert.ok(G.markRadius(2) <= 1.6 && G.markRadius(20) >= 0.6);
  assert.equal(G.gaiaPath("abc", "E1"), "/explore/pixels/abc/epoch/E1/gaia");
  assert.equal(G.validGaia(ok), true);
  assert.equal(G.validGaia({ sources: [], shape: [1], status: "ok" }), false);
  assert.equal(G.validGaia(null), false);
});

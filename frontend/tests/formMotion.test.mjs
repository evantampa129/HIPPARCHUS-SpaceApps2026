// Guards the proper-motion form helpers: path, query and the stored motion of known stars.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/formMotion.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("the path needs the epoch and both components", () => {
  assert.deepEqual(m.formMotion("2000", "-8123.7", "673.2"), { pmRa: -8123.7, pmDec: 673.2, atYear: 2026 });
  assert.equal(m.formMotion("", "1", "2"), null); assert.equal(m.formMotion("2000", "1", ""), null); assert.equal(m.formMotion("2000", "", "2"), null);
});
test("a value that is not a number, or is absurd, gives no path", () => {
  assert.equal(m.formMotion("2000", "abc", "2"), null); assert.equal(m.formMotion("x", "1", "2"), null); assert.equal(m.formMotion("2000", "1e9", "2"), null);
});
test("the query carries the three numbers", () => {
  assert.equal(m.formMotionQuery({ pmRa: -8123.7, pmDec: 673.2, atYear: 2026 }), "&pm_ra=-8123.7&pm_dec=673.2&at_year=2026");
});

const stars = [
  { id: "barnard", ra: 269.4463, dec: 4.7667, proper_motion: { pm_ra: -801.551, pm_dec: 10362.394, at_year: 2026 } },
  { id: "wise0855", ra: 133.76, dec: -7.2424 },
];
test("a position within 10 arcsec of a stored example is that example; farther is not", () => {
  assert.equal(m.nearStored(stars, 269.4463, 4.7667).id, "barnard");
  assert.equal(m.nearStored(stars, 269.4463, 4.7667 + 9 / 3600).id, "barnard");
  assert.equal(m.nearStored(stars, 269.4463, 4.7667 + 11 / 3600), null);
  assert.equal(m.nearStored(stars, 10, 10), null);
});
test("the proper motion stored in the repository is used for a known star, and nothing is invented for the others", () => {
  assert.deepEqual(m.storedMotion(stars, 269.4463, 4.7667), { pmRa: -801.551, pmDec: 10362.394, atYear: 2026, source: "stored" });
  assert.equal(m.storedMotion(stars, 133.76, -7.2424), null);      // a stored example with no proper motion stored: the honest line stays
  assert.equal(m.storedMotion(stars, 1, 1), null);
  assert.match(m.formMotionQuery(m.storedMotion(stars, 269.4463, 4.7667)), /&pm_source=stored$/);
  assert.doesNotMatch(m.formMotionQuery({ pmRa: 1, pmDec: 2, atYear: 2026 }), /pm_source/);
});

// Guards the outside-check sentence: it states the size of the change and never says confirmed.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/externalCheck.ts", import.meta.url), "utf8");
const m = await import("data:text/javascript;base64," + Buffer.from(ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText).toString("base64"));
const p = { from: "September 2025", to: "March 2026", delta_mag: -0.3182, ground_direction: "brighter", spherex_direction: "brighter", outcome: "consistent" };
const o = { name: "RW Aurigae", label: "EXPERIMENTAL", service: "ASAS-SN Sky Patrol V3", verdict: "consistent", pairs: [p], caveats: ["c"], acknowledgement: "a" };
test("valid only with at least one numeric pair", () => { assert.ok(m.validExternal(o)); assert.ok(!m.validExternal({})); assert.ok(!m.validExternal({ ...o, pairs: [] })); });
test("the sentence gives the size of the change and says the direction agrees, without the word confirmed", () => {
  const s = m.externalPairSentence(p);
  assert.match(s, /September 2025 to March 2026/); assert.match(s, /brighter, by 0\.32 mag/); assert.match(s, /direction agrees with SPHEREx/); assert.doesNotMatch(s, /confirm/i);
});
test("the blend caveat is shown without the word aperture", () => {
  const c = "The aperture (2 px of 8 arcsec) holds both RW Aur A and B and a neighbour; Sky Patrol estimates 57 % of the aperture flux comes from neighbours (blend of the binary).";
  const t = m.plainCaveat(c, 0);
  assert.doesNotMatch(t, /aperture/i);
  assert.equal(t, "The measuring circle (2 pixels of 8 arcsec each) holds both RW Aur A and B and a neighbour; Sky Patrol estimates 57 % of the light in it comes from neighbours (blend of the binary).");
});
test("an outcome that is not consistent is shown as it is", () => { assert.match(m.externalPairSentence({ ...p, outcome: "inconsistent" }), /outcome is "inconsistent"/); });
test("the caveat says in plain words what the internal flag and count mean, and shows no internal names", () => {
  const c = "A star this bright can saturate, so the SATURATED_APERTURE flag is applied in the primary run and the rows that carry it are counted (saturated_rows_after_mjd_60800).";
  const z = m.plainCaveat(c, 0);
  assert.equal(z, "A star this bright can saturate, so rows flagged as saturated are not used in the main run; none of the rows after MJD 60800 carried that flag.");
  assert.match(m.plainCaveat(c, 3), /3 rows after MJD 60800 carried that flag and were left out/);
  for (const t of [z, m.plainCaveat(c, null), m.plainCaveat("x SATURATED_APERTURE y saturated_rows_after_mjd_60800 z", 0)]) { assert.doesNotMatch(t, /SATURATED_APERTURE|saturated_rows_after_mjd_60800/); }
  assert.equal(m.plainCaveat("Another band.", 0), "Another band.");
});

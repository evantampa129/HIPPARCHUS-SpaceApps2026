// Guards which stored results are fetched ahead of time.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/prefetchRules.ts", import.meta.url), "utf8");
const m = await import("data:text/javascript;base64," + Buffer.from(ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText).toString("base64"));
test("nothing is warmed when the visitor saves data or the connection is 2g", () => {
  assert.equal(m.mayPrefetch({ saveData: true }), false);
  assert.equal(m.mayPrefetch({ effectiveType: "2g" }), false);
  assert.equal(m.mayPrefetch({ effectiveType: "slow-2g" }), false);
  assert.equal(m.mayPrefetch({ effectiveType: "4g" }), true);
  assert.equal(m.mayPrefetch(undefined), true);
});
test("only the three stored results the server holds are warmed, never a live or evidence-only preset", () => {
  const t = [{ id: "rw_aur", stored_epochs: 4 }, { id: "barnard", stored_epochs: 58 }, { id: "wise0855", stored_epochs: 0 }, { id: "eps_indi_b", live: true, stored_epochs: 9 }, { id: "r_dra", evidence: {}, stored_epochs: 4 }];
  assert.deepEqual(m.idsToPrefetch(t), ["rw_aur", "barnard"]);
  assert.deepEqual(m.idsToPrefetch([]), []);
});

test("round A4 item 12: only a link to one of the three stored stars, with autorun on and not embedded, asks for its stored result at once", () => {
  assert.equal(m.warmFromLink("barnard", true, false), "barnard");
  assert.equal(m.warmFromLink("rw_aur", true, false), "rw_aur");
  assert.equal(m.warmFromLink("eps_indi_b", true, false), null);
  assert.equal(m.warmFromLink("barnard", false, false), null);
  assert.equal(m.warmFromLink("barnard", true, true), null);
  assert.equal(m.warmFromLink(null, true, false), null);
});

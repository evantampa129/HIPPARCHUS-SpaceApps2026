import assert from "node:assert/strict";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import ts from "typescript";

// targetChecks.ts has no imports, so it is transpiled alone. The picture's rows come from the server; this file only tests how they are read.
const dir = await mkdtemp(join(tmpdir(), "checks-"));
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/targetChecks.ts", import.meta.url), "utf8");
await writeFile(join(dir, "targetChecks.mjs"), ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText);
const C = await import(join(dir, "targetChecks.mjs"));

const row = (state, fraction = null) => ({ id: "x", title: "Quality flags", state, fraction, value: "18 of 56 exposures usable", why: "w", source: "s" });

test("every state has a word and a symbol, so colour is never the only signal", () => {
  for (const s of ["passed", "refused", "caution", "na"]) {
    assert.ok(C.STATE[s].text.length > 2 && C.STATE[s].mark.length === 1, s);
  }
  assert.equal(new Set(Object.values(C.STATE).map((v) => v.mark)).size, 4);
  assert.equal(new Set(Object.values(C.STATE).map((v) => v.text)).size, 4);
});

test("the bar width is a whole percent, clamped, and absent when a share does not apply", () => {
  assert.equal(C.barPercent(0.5), 50);
  assert.equal(C.barPercent(0.0052), 1);
  assert.equal(C.barPercent(1.7), 100);
  assert.equal(C.barPercent(-1), 0);
  assert.equal(C.barPercent(null), null);
  assert.equal(C.barPercent(NaN), null);
});

test("the spoken label gives the state, the check and the evidence value", () => {
  assert.equal(C.rowLabel(row("caution", 0.3)), "PARTLY: Quality flags. 18 of 56 exposures usable");
});

test("the tally counts each state once", () => {
  const t = C.tally([row("passed"), row("passed"), row("refused"), row("na"), row("caution")]);
  assert.deepEqual(t, { passed: 2, refused: 1, caution: 1, na: 1 });
});

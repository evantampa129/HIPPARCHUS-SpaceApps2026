// Guards the cancel note: only a confirmed stop claims the server stopped the run.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/cancelRules.ts", import.meta.url), "utf8");
const m = await import("data:text/javascript;base64," + Buffer.from(ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText).toString("base64"));
test("only a confirmed stop says the server stopped the run; everything else keeps the honest text", () => {
  assert.equal(m.cancelNoteFor("cancelled"), "Cancelled. The server stopped this run.");
  for (const s of ["not_confirmed", "shared", "unknown", "already_finished", null, undefined, ""]) assert.equal(m.cancelNoteFor(s), m.CANCEL_HONEST);
  assert.match(m.CANCEL_HONEST, /server may still finish it in the background/);
});

test("when no live run had started, the note does not claim the server is still finishing one", () => {
  assert.doesNotMatch(m.CANCEL_NO_RUN, /still finish|may still/);
  assert.notEqual(m.CANCEL_NO_RUN, m.CANCEL_HONEST);
});
test("App: no countdown without a live job, and a new result clears the cancel note", () => {
  const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
  assert.match(app, /setCancelNote\(job \? CANCEL_HONEST : CANCEL_NO_RUN\)/);
  assert.match(app, /useEffect\(\(\) => \{ if \(res\) \{ setCancelNote\(null\); setCancelUntil\(null\); \} \}, \[res\]\)/);
  assert.doesNotMatch(app, /\n\s*else setCancelUntil\(Date\.now\(\)/);
});

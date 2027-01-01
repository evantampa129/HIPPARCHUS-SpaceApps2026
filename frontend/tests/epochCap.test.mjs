// Guards the notice shown when an analysis used only some of the available epochs.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/epochCap.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const C = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("a capped analysis says how many of how many epochs it used and points to the published result", () => {
  assert.equal(C.capNotice({ used: 30, available: 56, first_date: "2025-05-01", last_date: "2026-09-12" }),
    "30 of 56 epochs used, spread over 2025-05-01\u20132026-09-12 (the first and the last epoch and an even spread between them); the published result uses all 56: see");
  assert.match(C.capNotice({ used: 30, available: 56 }), /^30 of 56 epochs used \(/, "without dates the span is left out, nothing is invented");
  assert.doesNotMatch(C.capNotice({ used: 30, available: 56 }), /the first 30/, "the old wording said the first epochs were kept");
});

test("no notice when nothing was capped or the cap is absent", () => {
  assert.equal(C.capNotice(undefined), null);
  assert.equal(C.capNotice(null), null);
  assert.equal(C.capNotice({ used: 56, available: 56 }), null);
});

test("the stability table is labelled as the stored result over all epochs", () => {
  assert.equal(C.stabilityLabel(56), "Stored run, all 56 epochs");
  assert.equal(C.stabilityLabel(null), "Stored run, all epochs");
  assert.match(C.stabilityNote(56, null), /stored evidence file/);
  assert.doesNotMatch(C.stabilityNote(56, null), /live analysis used/);
  assert.match(C.stabilityNote(56, { used: 30, available: 56 }), /that live analysis used 30 of 56 epochs/);
  assert.doesNotMatch(C.stabilityNote(56, { used: 56, available: 56 }), /live analysis used/, "a live run on every epoch is the same run");
});

test("the page wires both: the notice from the analysis cap and the label on the stability table", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  // RULE CHANGE: capNotice takes a second argument, so the stored (preset) results skip the Judge Mode sentence.
  assert.match(app, /capNotice\(res\.epoch_cap, /);
  assert.match(app, /data-testid="epoch-cap-notice"/);
  assert.match(app, /stabilityLabel\(d\.run\?\.n_epochs\)/);
  assert.match(app, /stabilityNote\(d\.run\?\.n_epochs, live\)/);
  const api = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
  assert.match(api, /epoch_cap\?: \{ used: number; available: number; first_date\?: string; last_date\?: string \}/);
});

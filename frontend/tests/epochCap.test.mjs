import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/epochCap.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const C = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("a capped analysis says how many of how many epochs it used and points to the published result", () => {
  assert.equal(C.capNotice({ used: 30, available: 56 }),
    "This live analysis used the first 30 of 56 epochs; the published result uses all 56: see");
});

test("no notice when nothing was capped or the cap is absent", () => {
  assert.equal(C.capNotice(undefined), null);
  assert.equal(C.capNotice(null), null);
  assert.equal(C.capNotice({ used: 56, available: 56 }), null);
});

test("the stability table is labelled as the stored result over all epochs", () => {
  assert.equal(C.STABILITY_LABEL, "Stored result, all epochs");
  assert.match(C.STABILITY_NOTE, /stored evidence file/);
});

test("the page wires both: the notice from the analysis cap and the label on the stability table", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  assert.match(app, /capNotice\(res\.epoch_cap\)/);
  assert.match(app, /data-testid="epoch-cap-notice"/);
  assert.match(app, /\{STABILITY_LABEL\}/);
  const api = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
  assert.match(api, /epoch_cap\?: \{ used: number; available: number \}/);
});

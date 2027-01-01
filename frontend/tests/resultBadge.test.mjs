// Guards the result badge: Stored result versus Live quick look and its counts.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile a source file from src/ and import it.
const load = async (f) => {
  const src = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return import(`data:text/javascript,${encodeURIComponent(outputText)}`);
};
const B = await load("resultBadge.ts");
const S = await load("storedMatch.ts");

test("a stored star, the stored asteroid example and a stored evidence run all say Stored result", () => {
  for (const r of [{ stored_result: { id: "rw_aur" }, n_epochs: 56 }, { stored_example: { name: "Kleopatra" }, n_epochs: 7 }, { target_evidence: {}, n_epochs: 10 }])
    assert.deepEqual(B.resultBadge(r), { kind: "stored", text: "Stored result" });
});

test("a live run says Live quick look with the server's own n of N, never a constant", () => {
  assert.equal(B.resultBadge({ n_epochs: 7, epoch_cap: { used: 7, available: 20 } }).text, "Live quick look (7 of 20 images)");
  assert.equal(B.resultBadge({ n_epochs: 30, epoch_cap: { used: 30, available: 101 } }).text, "Live quick look (30 of 101 images)");
  assert.equal(B.resultBadge({ n_epochs: 5 }).text, "Live quick look (5 of 5 images)");
  assert.equal(B.resultBadge({ n_epochs: 5 }).kind, "live");
});

test("the notes under the badge do not repeat its words or its counts", () => {
  const items = [{ name: "WASP-18", chip: "No clear change", valid_pairs: 92, n_epochs: 78 }];
  const t = S.quickLookNote(items[0]);
  assert.doesNotMatch(t, /quick look/i);
  assert.doesNotMatch(t, /\b30\b/);
  assert.match(t, /78 epochs/);
  assert.match(t, /may differ/);
  const u = S.liveTargetNote("Epsilon Indi B", "not measurable", "eps_indi_b");
  assert.doesNotMatch(u, /\d/);
  assert.match(u, /not a confirmation/);
});

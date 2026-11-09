// Guards the run progress sentences and fraction.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/progress.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
// Build a progress object with the given overrides.
const P = (o) => ({ stage: "download", downloaded: 0, checked: 0, n: 0, pairs_done: 0, pairs_total: 0, ...o });

test("the id has 16 hexadecimal digits, the shape the server accepts", () => {
  assert.match(m.newProgressId(), /^[0-9a-f]{16}$/);
  assert.equal(m.newProgressId((a) => a.fill(10)), "0a".repeat(8));
});

test("each stage has a sentence with its own counts", () => {
  assert.match(m.progressText(P({ stage: "archive" })), /^Step 1 of 4: asking the IRSA archive/);
  // RULE CHANGE (owner): only the current step is shown, never "Step 2" and "Step 3" at the same time.
  assert.equal(m.progressText(P({ n: 56, downloaded: 12, checked: 10 })), "Step 2 of 4: downloading cutouts, 12 of 56.");
  assert.equal(m.progressText(P({ n: 56, downloaded: 56, checked: 10 })), "Step 3 of 4: quality checks, 10 of 56.");
  assert.equal(m.progressText(P({ stage: "pairs", pairs_done: 700, pairs_total: 1540 })), "Step 4 of 4: comparing pairs, 700 of 1,540.");
  assert.match(m.progressText(P({ stage: "waiting" })), /already running/);
  assert.match(m.progressText(P({ n: 0 })), /no exposure/);
});

test("nothing is said when there is no data, the analysis is done or the id is unknown", () => {
  for (const x of [null, undefined, P({ stage: "done" }), P({ stage: "unknown" })]) assert.equal(m.progressText(x), null);
});

test("the fraction never goes backwards through the stages, stays within 0..1 and is null when unknown", () => {
  const f = [P({ stage: "archive" }), P({ n: 10 }), P({ n: 10, downloaded: 10, checked: 5 }), P({ n: 10, downloaded: 10, checked: 10 }),
    P({ stage: "pairs", pairs_total: 10 }), P({ stage: "pairs", pairs_done: 5, pairs_total: 10 }), P({ stage: "pairs", pairs_done: 10, pairs_total: 10 }), P({ stage: "done" })].map(m.progressFraction);
  for (let i = 1; i < f.length; i++) assert.ok(f[i] >= f[i - 1], `step ${i}: ${f[i]} < ${f[i - 1]}`);
  assert.ok(f.every((x) => x >= 0 && x <= 1));
  assert.equal(m.progressFraction(P({ stage: "unknown" })), null);
  assert.equal(m.progressFraction(null), null);
  assert.equal(m.progressFraction(P({ n: 4, downloaded: 99, checked: 99 })) <= 0.75, true);
});

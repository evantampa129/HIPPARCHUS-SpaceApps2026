// A live answer that says "We can't tell", or has few usable pairs, states what was checked and what was not, with numbers read from the run.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile a source file from src/ and import it.
const load = async (f) => { const s = await readFile(new URL(`../src/${f}`, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(s, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return import(`data:text/javascript,${encodeURIComponent(outputText)}`); };
const M = await load("liveScope.ts");

const sat = { code: "flagged_pixels", severity: "reject", message: "Pixels on the target are flagged: OVERFLOW, BLOOM." };
// n unusable epochs, each with the given issue.
const bad = (n, issue) => Array.from({ length: n }, () => ({ usable: false, issues: [issue] }));
// n usable epochs.
const good = (n) => Array.from({ length: n }, () => ({ usable: true, issues: [] }));

test("the owner's example: 8 of 101 images on D3, all with saturation, 93 not checked", () => {
  const r = { detector: "SPHEREx-D3", n_epochs: 8, n_usable: 0, epoch_cap: { used: 8, available: 101 }, epochs: bad(8, sat), comparisons: [] };
  assert.equal(M.scopeNote(r, "refused"),
    "We checked 8 of 101 images on detector D3; all 8 had flagged pixels (saturation). The other 93 were not checked in this quick look.");
});

test("every number comes from the run: another run gives other numbers", () => {
  const r = { detector: "SPHEREx-D6", n_epochs: 12, n_usable: 0, epoch_cap: { used: 12, available: 58 }, epochs: bad(12, sat), comparisons: [] };
  const t = M.scopeNote(r, "refused");
  assert.match(t, /^We checked 12 of 58 images on detector D6; all 12 had/);
  assert.match(t, /The other 46 were not checked/);
});

test("an uncapped run says every image was checked, and does not invent unchecked ones", () => {
  const r = { detector: "SPHEREx-D6", n_epochs: 58, n_usable: 0, epochs: bad(58, sat), comparisons: [] };
  const t = M.scopeNote(r, "refused");
  assert.match(t, /^We checked 58 of 58 images on detector D6; all 58 had flagged pixels \(saturation\)\./);
  assert.doesNotMatch(t, /not checked/);
  assert.match(t, /Every image of this detector was checked\./);
});

test("mixed reasons are counted, and a result with few pairs says how many pairs it has", () => {
  const nan = { code: "nan_pixels", severity: "reject", message: "NaN" };
  const r = { detector: "SPHEREx-D1", n_epochs: 8, n_usable: 3, epoch_cap: { used: 8, available: 40 }, epochs: [...good(3), ...bad(4, sat), ...bad(1, nan)], comparisons: [{}, {}] };
  const t = M.scopeNote(r, "notsig");
  assert.match(t, /We checked 8 of 40 images on detector D1; 3 passed the quality checks and 5 did not \(4 had flagged pixels \(saturation\), 1 had missing values on the star\)\./);
  assert.match(t, /They give 2 pairs that can be compared\./);
  assert.match(t, /The other 32 were not checked in this quick look\./);
});

test("nothing is added when the answer rests on enough pairs, for a stored-evidence analysis, or with no kind", () => {
  const many = { detector: "SPHEREx-D1", n_epochs: 8, n_usable: 8, epochs: good(8), comparisons: [{}, {}, {}, {}] };
  assert.equal(M.scopeNote(many, "likely"), null);
  assert.equal(M.scopeNote({ ...many, comparisons: [], target_evidence: {} }, "refused"), null);
  assert.equal(M.scopeNote(many, null), null);
});

test("the display is wired to the result and changes no method, threshold or rule", async () => {
  const rv = await readFile(new URL("../src/ResultView.tsx", import.meta.url), "utf8");
  assert.match(rv, /scopeNote\(r, kind\)/);
  assert.match(rv, /data-testid="scope-note"/);
  const src = await readFile(new URL("../src/liveScope.ts", import.meta.url), "utf8");
  assert.doesNotMatch(src, /DETECTION_SIGMA|MAX_DLAMBDA|threshold\s*=/, "display-only module");
});

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// trustMap.ts has no imports, so it is transpiled and loaded on its own.
const source = await readFile(new URL("../src/trustMap.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const T = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

// Build a usable epoch for the given day and wavelength.
const ep = (d, w) => ({ obs_id: `E${d}`, date_obs: `2025-01-0${d}T00:00:00`, mjd: 60000 + d, wavelength_um: w, usable: true });
const data = (cells, counts, epochs = [ep(1, 0.74), ep(2, 0.86), ep(3, 0.74)]) => ({ analysis_id: "a", n_epochs: epochs.length, counts, epochs, cells });
const cell = (i, j, kind, reasons = [], codes = []) => ({ i, j, kind, reasons, codes });

test("the sentence counts epochs, pairs and each kind that occurs", () => {
  const d = data([cell(0, 1, "refused"), cell(0, 2, "comparison"), cell(1, 2, "refused")], { refused: 2, comparison: 1 });
  assert.equal(T.countsSentence(d), "3 pairs of 3 epochs: 1 comparison, 2 refused.");
  assert.equal(T.countsSentence(data([], {}, [])), "No epochs, so no pairs.");
  assert.equal(T.countsSentence(data([cell(0, 1, "refused")], { refused: 1 }, [ep(1, 1), ep(2, 1)])), "1 pair of 2 epochs: 1 refused.");
});

test("a cell title names both dates and wavelengths, the kind, and the reasons of a refusal", () => {
  const d = data([cell(0, 1, "refused", ["Different wavelength."], ["wavelength_mismatch"])], { refused: 1 });
  assert.equal(T.cellTitle(d, d.cells[0]), "2025-01-01 (0.740 µm) and 2025-01-02 (0.860 µm): Refused. Different wavelength.");
  const ok = data([cell(0, 2, "comparison")], { comparison: 1 });
  assert.equal(T.cellTitle(ok, ok.cells[0]), "2025-01-01 (0.740 µm) and 2025-01-03 (0.740 µm): Comparison");
});

test("every kind has a label and a meaning, and the four kinds are distinct", () => {
  assert.deepEqual(T.KINDS.map((k) => k.kind), ["comparison", "null_test", "refused", "not_measured"]);
  for (const k of T.KINDS) assert.ok(k.label && k.meaning.length > 20);
});

const res = (o = {}) => ({ n_epochs: 5, n_usable: 5, comparisons: [{}], null_tests: [], refused_pairs: {}, ...o });

test("no message when at least one comparison exists", () => {
  assert.equal(T.resultMessage(res()), null);
});

test("no exposures, no usable epoch and every pair refused each get their own plain message", () => {
  const empty = T.resultMessage(res({ n_epochs: 0, n_usable: 0, comparisons: [] }));
  assert.equal(empty.tone, "empty");
  assert.match(empty.body, /no SPHEREx exposure/);
  const none = T.resultMessage(res({ n_usable: 0, comparisons: [] }));
  assert.equal(none.tone, "refused");
  assert.match(none.title, /No usable epoch/);
  const all = T.resultMessage(res({ comparisons: [], refused_pairs: { flagged_pixels: 10, wavelength_mismatch: 1234 } }));
  assert.match(all.title, /Every pair was refused/);
  assert.match(all.body, /wavelength mismatch \(1,234 pairs\)/);
  assert.match(all.body, /a result, not a failure/);
  assert.match(T.resultMessage(res({ comparisons: [], null_tests: [{}], refused_pairs: {} })).body, /null tests exist/);
});

test("the first-run hint has exactly four numbered steps", () => {
  assert.deepEqual(T.FIRST_RUN_STEPS.map((s) => s.n), [1, 2, 3, 4]);
  for (const s of T.FIRST_RUN_STEPS) assert.ok(s.title && s.body);
});

test("the tour moves one step at a time and never leaves the four steps", () => {
  assert.equal(T.tourMove(0, 1), 1);
  assert.equal(T.tourMove(3, 1), 3);
  assert.equal(T.tourMove(0, -1), 0);
  assert.equal(T.tourMove(2, -1), 1);
  assert.equal(T.TOUR_TARGET.length, T.FIRST_RUN_STEPS.length);
  assert.deepEqual(T.TOUR_TARGET, ["presets", "analyze", null, null]);
});

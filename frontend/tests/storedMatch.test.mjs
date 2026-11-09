// Guards matching a typed position to a stored analysis and the quick-look sentences.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/storedMatch.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const M = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const items = [{ id: "wasp18", name: "WASP-18", ra: 24.354568, dec: -45.677734, chip: "No clear change", valid_pairs: 92, n_epochs: 78 },
               { id: "wasp12", name: "WASP-12", ra: 97.63664, dec: 29.672247, chip: "No clear change", valid_pairs: 64, n_epochs: 58 }];

test("a position within the match radius finds the stored analysis; one outside does not", () => {
  assert.equal(M.storedAt(items, 24.354568, -45.677734, 10)?.id, "wasp18");
  assert.equal(M.storedAt(items, 24.3556, -45.6777, 10)?.id, "wasp18", "about 2.6 arcsec away, still the same star");
  assert.equal(M.storedAt(items, 24.37, -45.6777, 10), null, "about 40 arcsec away is another position");
  assert.equal(M.storedAt(items, 97.63664, 29.672247, 10)?.id, "wasp12");
  assert.equal(M.storedAt([], 1, 1, 10), null);
});

test("the distance is the sky distance: RA differences shrink with cos(dec)", () => {
  // 0.002 deg of RA at dec -45.7 is 5.0 arcsec on the sky, not 7.2.
  assert.equal(M.storedAt(items, 24.354568 + 0.002, -45.677734, 6)?.id, "wasp18");
  assert.equal(M.storedAt(items, 24.354568 + 0.002, -45.677734, 4), null);
});

test("the quick-look sentence says what the full stored analysis found and that this verdict may differ; the count of this run is in the badge", () => {
  // RULE CHANGE (owner): the note no longer repeats the words "Quick look" or the number of epochs used; the badge at the top carries them.
  const t = M.quickLookNote(items[0]);
  assert.match(t, /^The full stored analysis of WASP-18 uses all 78 epochs and says: No clear change, 92 valid pairs\. This verdict may differ from it\.$/);
});

test("the epoch count of a quick look is the server's own: epoch_cap.used, else the epochs returned, never a constant", () => {
  assert.equal(M.quickUsed({ epoch_cap: { used: 7, available: 20 }, n_epochs: 7 }), 7);
  assert.equal(M.quickUsed({ epoch_cap: { used: 30, available: 101 }, n_epochs: 30 }), 30);
  assert.equal(M.quickUsed({ n_epochs: 12 }), 12);
  assert.notEqual(M.quickUsed({ epoch_cap: { used: 9, available: 20 }, n_epochs: 9 }), 8);
});

test("a live run of a preset whose stored evidence gives a verdict says what that is and that it is not a confirmation (both live presets); n and N are in the badge", () => {
  // RULE CHANGE (owner): the counts moved to the badge at the top of the result.
  assert.equal(M.liveTargetNote("Epsilon Indi B", "not measurable", "eps_indi_b"),
    "The stored evidence for Epsilon Indi B says its brightness is not measurable. This live result is not a confirmation.");
  assert.equal(M.liveTargetNote("R Draconis", "not measurable", "r_dra"),
    "The stored result for R Draconis says its brightness is not measurable. This live result is not a confirmation.");
});

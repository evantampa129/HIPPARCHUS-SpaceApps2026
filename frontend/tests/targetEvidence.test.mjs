import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// targetEvidence.ts has only type imports, so it is transpiled and loaded on its own.
const source = await readFile(new URL("../src/targetEvidence.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const T = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const ep = (id, mjd, usable, extra = {}) => ({ obs_id: id, mjd, usable, issues: usable ? [] : [{ code: "flagged_pixels", severity: "reject", message: "Pixels on the target are flagged: BLOOM (5 px), OVERFLOW (9 px)." }], ...extra });
const series = [ep("c", 3, false), ep("a", 1, true), ep("b", 2, true), ep("d", 4, false)];

test("the default playback is the usable epochs in time order; the labelled option adds the flagged ones and never relaxes 'usable'", () => {
  assert.deepEqual(T.playbackEpochs(series, false).map((e) => e.obs_id), ["a", "b"]);
  assert.deepEqual(T.playbackEpochs(series, true).map((e) => e.obs_id), ["a", "b", "c", "d"]);
  assert.equal(series.filter((e) => e.usable).length, 2);
  assert.equal(T.SHOW_FLAGGED_LABEL, "Show flagged epochs as images (not measurements)");
  assert.equal(T.PLAY_USABLE_LABEL, "Play usable epochs in time order");
});

test("playback needs two frames: an all-flagged series cannot play until the option is on", () => {
  const dra = [ep("x", 1, false), ep("y", 2, false)];
  assert.equal(T.canPlay(dra, false), false);
  assert.equal(T.canPlay(dra, true), true);
  assert.equal(T.canPlay([ep("a", 1, true), ep("b", 2, false)], false), false);
  assert.equal(T.hasFlagged(dra), true); assert.equal(T.hasFlagged([ep("a", 1, true)]), false);
});

test("a flagged epoch is never described as usable", () => {
  assert.match(T.epochStatusText(ep("x", 1, false)), /not a measurement/);
  assert.equal(T.epochStatusText(ep("x", 1, true)), "usable");
  assert.match(T.FLAGGED_BANNER, /not a measurement/);
});

test("flag lines come from the epoch's flags, or from the names the quality rule wrote, with the glossary's words", () => {
  const g = { BLOOM: "Bloom: charge spilled.", OVERFLOW: "Saturated." };
  assert.deepEqual(T.flagLines(ep("x", 1, false), g).map((f) => [f.name, f.pixels, f.meaning]), [["BLOOM", 5, "Bloom: charge spilled."], ["OVERFLOW", 9, "Saturated."]]);
  const withFlags = ep("y", 1, false, { flags: [{ name: "HALO", pixels_in_aperture: 2, meaning: "own", pipeline_definition: "Pixel part of a transient halo" }] });
  assert.deepEqual(T.flagLines(withFlags, {}).map((f) => [f.name, f.meaning, f.definition]), [["HALO", "own", "Pixel part of a transient halo"]]);
  assert.deepEqual(T.flagLines(ep("z", 1, true), g), []);
});

test("an evidence preset is found only at its exact coordinates with the detector 'all'", () => {
  const ts_ = [{ id: "rw_aur", ra: 76.956, dec: 30.401, detector: "SPHEREx-D1" }, { id: "r_dra", ra: 248.167233, dec: 66.755024, detector: "all", evidence: { kind: "k", n_cutouts: 11, ledger_sha256: null } }];
  assert.equal(T.evidencePresetAt(ts_, "248.167233", "66.755024", "all")?.id, "r_dra");
  assert.equal(T.evidencePresetAt(ts_, "248.167233", "66.755024", "SPHEREx-D1"), undefined);
  assert.equal(T.evidencePresetAt(ts_, "76.956", "30.401", "all"), undefined);
  assert.equal(T.isEvidencePreset(ts_[1]), true); assert.equal(T.isEvidencePreset(ts_[0]), false);
});

test("disabled reasons are read from the analysis policy; an ordinary analysis disables nothing", () => {
  const r = { target_evidence: { display_only: true, policy: { disabled: [{ feature: "photometry", reason: "because" }] } } };
  assert.equal(T.isDisplayOnly(r), true); assert.equal(T.disabledReason(r, "photometry"), "because"); assert.equal(T.disabledReason(r, "other"), null);
  assert.equal(T.isDisplayOnly({}), false); assert.equal(T.isDisplayOnly(null), false); assert.equal(T.disabledReason({}, "photometry"), null);
});

test("only an epoch with a flag plane on the target is called flagged; any other rejection is called rejected", () => {
  const edge = { obs_id: "e", mjd: 1, usable: false, issues: [{ code: "off_edge", severity: "reject", message: "too close to the edge" }] };
  const wl = { obs_id: "w", mjd: 1, usable: false, issues: [{ code: "bad_wavelength", severity: "reject", message: "outside the range" }] };
  assert.equal(T.isFlagged(edge), false); assert.equal(T.isFlagged(wl), false); assert.equal(T.isFlagged(ep("f", 1, false)), true);
  assert.match(T.epochStatusText(edge), /^rejected: image only, not a measurement/); assert.match(T.epochStatusText(ep("f", 1, false)), /^flagged: image only/);
  assert.match(T.REJECTED_BANNER, /REJECTED EPOCH/);
});

test("stepping, looping, date and caption helpers", () => {
  const seq = [ep("a", 1, true), ep("b", 2, false), ep("c", 3, true)];
  assert.equal(T.stepEpoch(seq, "a", 1, false).obs_id, "b");
  assert.equal(T.stepEpoch(seq, "a", -1, false).obs_id, "a", "no loop: stays on the first frame");
  assert.equal(T.stepEpoch(seq, "a", -1, true).obs_id, "c", "loop wraps back");
  assert.equal(T.stepEpoch(seq, "c", 1, true).obs_id, "a");
  assert.equal(T.stepEpoch(seq, "c", 1, false).obs_id, "c");
  assert.equal(T.keepsPlaying(seq, "c", false), false);
  assert.equal(T.keepsPlaying(seq, "c", true), true);
  assert.equal(T.stepEpoch([], "a", 1, true), undefined);
  assert.match(T.frameCaption(seq, seq[1]), /^Frame 2 of 3, .*UTC, flagged: shown as an image, not a measurement\.$/);
  assert.match(T.frameCaption(seq, seq[0]), /^Frame 1 of 3, .*UTC\.$/);
});

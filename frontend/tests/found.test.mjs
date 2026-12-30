// Written by an AI coding assistant (Anthropic Claude).
// The numbers on "What we found" are the numbers in the result files.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const shown = read("../src/found.json");
const root = "../../submission/";

test("published and measured motions are those of proper_motion_parallax.json and the long-baseline study", () => {
  const par = read(root + "evidence/proper_motion_parallax.json").targets;
  const study = read(root + "experiments/barnard_long_baseline/results.json");
  const mine = (t, d) => `${par[t].new_fit_with_parallax.mu_total_arcsec_yr.toFixed(d)} ± ${par[t].new_fit_with_parallax.mu_total_err.toFixed(d)}`;
  assert.deepEqual(shown.stars.map((s) => s.ours), [mine("barnard", 2), `${study.total.motion.toFixed(3)} ± ${study.total.sigma.toFixed(3)}`, mine("eps_ind_b", 2), mine("wise0855", 1)]);
  const published = (t, label) => par[t].comparisons.find((c) => c.catalogue.label.startsWith(label)).new_fit.catalogue_total_arcsec_yr.toFixed(2);
  assert.deepEqual(shown.stars.map((s) => s.published), [published("barnard", "Gaia"), published("barnard", "Gaia"), published("eps_ind_b", "Chen"), published("wise0855", "Kirkpatrick")]);
  assert.equal(shown.study.verdict, study.verdict);
  assert.equal(shown.study.used, study.pictures.length);
  assert.equal(shown.study.left_out, study.left_out.length);
  assert.equal(shown.study.points.length, study.pictures.length);
});

test("the failed asteroid test and the false changes are shown as they came out", () => {
  const marks = read(root + "experiments/mover_v2/known_asteroids/results.json").marks;
  assert.deepEqual(shown.failed.shuffled, [marks.F1.k, marks.F1.n, marks.F1.limit * 100]);
  assert.deepEqual(shown.failed.unmatched, [marks.F3.k, marks.F3.n, marks.F3.limit * 100]);
  const text = readFileSync(new URL(root + "evidence/naive_baseline.json", import.meta.url), "utf8");
  for (const [key, value] of [["clean_pairs", shown.pairs.clean], ["naive_changes", shown.pairs.naive], ["naive_changes_in_refused_pairs", shown.pairs.refused]])
    assert.match(text, new RegExp(`"${key}":\\s*${value}\\b`), key);
});

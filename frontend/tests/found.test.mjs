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
  assert.deepEqual([shown.study.rate, shown.study.total_motion], [Number(study.north.motion.toFixed(3)), Number(study.total.motion.toFixed(3))]);
  assert.equal(shown.study.verdict, study.verdict);
  assert.equal(shown.study.used, study.pictures.length);
  assert.equal(shown.study.left_out, study.left_out.length);
  assert.equal(shown.study.points.length, study.pictures.length);
  assert.equal(shown.study.total, study.pictures.length + study.left_out.length);
  assert.equal(shown.study.saturated, study.left_out.filter((x) => x.picture.startsWith("WISE")).length);
  assert.equal(shown.study.no_spot, study.left_out.filter((x) => x.why.startsWith("no spot")).length);
  const s = read(root + "experiments/barnard_long_baseline/sensitivity.json");
  const one = s.fixed_method.leave_one_out.map((r) => r.total);
  assert.deepEqual(shown.study.one_out, [Math.min(...one).toFixed(3), Math.max(...one).toFixed(3)]);
  assert.deepEqual(shown.study.looser, { used: s.relaxed_method.pictures, value: `${s.relaxed_method.total.toFixed(3)} ± ${s.relaxed_method.sigma.toFixed(3)}` });
});

test("the failed asteroid test and the false changes are shown as they came out", () => {
  const marks = read(root + "experiments/mover_v2/known_asteroids/results.json").marks;
  assert.deepEqual(shown.failed.shuffled, [marks.F1.k, marks.F1.n, marks.F1.limit * 100]);
  assert.deepEqual(shown.failed.unmatched, [marks.F3.k, marks.F3.n, marks.F3.limit * 100]);
  const text = readFileSync(new URL(root + "evidence/naive_baseline.json", import.meta.url), "utf8");
  for (const [key, value] of [["clean_pairs", shown.pairs.clean], ["naive_changes", shown.pairs.naive], ["naive_changes_in_refused_pairs", shown.pairs.refused]])
    assert.match(text, new RegExp(`"${key}":\\s*${value}\\b`), key);
});

import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

// RULE CHANGE (owner): the chip "Likely changed" / "Changed" needs at least one valid pair that passes the 5-sigma rule with the CENTRAL floor (2.3%).
// The pair numbers are real: RW Aur from the stored evidence (floor annotated as the server does) and WASP-18 / WASP-12 from the fainter-star run
// (frontend/tests/fixtures/verdict_pairs.json, written by backend/scripts/make_fainter_stars_evidence.py).
// verdict.ts imports withinAllowance from plain.ts (which has a JSON import), so the test loads that one function from plain.ts and drops the import line.
const plainSrc = await readFile(new URL("../src/plain.ts", import.meta.url), "utf8");
const helper = plainSrc.slice(plainSrc.indexOf("/** True when some pair reaches the rule"), plainSrc.indexOf("/** The one sentence at the top"));
const verdictSrc = (await readFile(new URL("../src/verdict.ts", import.meta.url), "utf8")).replace(/^import \{ withinAllowance \} from "\.\/plain";\nexport \{ withinAllowance \};\n/m, "");
const src = verdictSrc + "\n" + helper.replace("export function withinAllowance", "export function withinAllowance");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const V = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const fx = JSON.parse(await readFile(new URL("./fixtures/verdict_pairs.json", import.meta.url), "utf8"));
// Wrap comparison pairs as one run.
const run = (pairs) => ({ comparisons: pairs });

test("RW Aur stays Likely changed: 7 of its 8 valid pairs pass the central floor", () => {
  assert.equal(fx.rw_aur.length, 8);
  assert.equal(fx.rw_aur.filter((p) => Math.abs(p.significance_with_floor) >= 5).length, 7);
  assert.equal(V.withinAllowance(run(fx.rw_aur)), false);
  assert.equal(V.runVerdict(run(fx.rw_aur)), "likely");
});

test("WASP-18's stored numbers give No clear change: 21 pairs reach 5 sigma on photon noise, none passes the central floor", () => {
  assert.equal(fx.wasp18.length, 92);
  assert.equal(fx.wasp18.filter((p) => p.changed).length, 21);
  assert.equal(fx.wasp18.filter((p) => Math.abs(p.significance_with_floor) >= 5).length, 0);
  assert.equal(V.withinAllowance(run(fx.wasp18)), true);
  assert.equal(V.runVerdict(run(fx.wasp18)), "notsig");
  // its strongest pair still has a control star outside the floor, so under the old rule this run was "likely"
  assert.equal(V.headlinePair(run(fx.wasp18)).control_check, "outside_floor");
});

test("WASP-12 is No clear change and a run with no valid pair is still refused", () => {
  assert.equal(V.runVerdict(run(fx.wasp12)), "notsig");
  assert.equal(V.withinAllowance(run(fx.wasp12)), false);
  assert.equal(V.runVerdict(run([])), "refused");
});

test("one pair that passes the central floor gives Likely changed, the cautious floor too gives Changed, and without floor numbers the old rule applies", () => {
  const strong = { changed: true, significance: 9, significance_with_floor: 6, control_check: "within_floor" };
  const weak = { changed: true, significance: 7, significance_with_floor: 3, control_check: "within_floor" };
  // RULE CHANGE (owner): a pair that passes only the central floor is "likely"; "changed" also needs the cautious floor and a comparison star that agrees.
  assert.equal(V.runVerdict(run([weak, strong])), "likely");
  assert.equal(V.runVerdict(run([weak, { ...strong, significance_with_floor_conservative: 5.5 }])), "changed");
  assert.equal(V.runVerdict(run([weak, weak])), "notsig");
  assert.equal(V.runVerdict(run([{ changed: true, significance: 9, control_check: "within_floor" }])), "changed");
});

test("the sentences for a difference within the allowance say so", async () => {
  const rv = await readFile(new URL("../src/ResultView.tsx", import.meta.url), "utf8");
  const pl = await readFile(new URL("../src/plain.ts", import.meta.url), "utf8");
  assert.match(rv, /within the calibration allowance/);
  assert.match(pl, /the difference is within the calibration allowance, so we see no clear change/);
  assert.match(pl, /RULE CHANGE \(owner\)/);
});

// RULE CHANGE (owner): ONE rule for every target. Changed needs a pair that passes 5 sigma with the conservative floor and whose comparison star agrees; Likely changed needs the central floor only.
// The same cases are read by backend/tests/test_display_verdict.py, so the app and the Python mirror give the same chip for the same numbers.
const rule = JSON.parse(await readFile(new URL("./fixtures/verdict_rule_cases.json", import.meta.url), "utf8"));
for (const c of rule.cases) {
  test(`one display rule: ${c.name}`, () => assert.equal(V.runVerdict(run(c.pairs)), c.chip));
}

test("the comparison-star significance belongs to this result, even outside RW Aur", () => {
  const first = { significance: 7, control_check: "outside_floor", control_star: {significance: 0.6} };
  const second = { significance: -10, control_check: "outside_floor", control_star: {significance: -2.1} };
  assert.equal(V.controlOutsideFloor({comparisons: [first, second]}), second);
  assert.equal(V.controlOutsideFloor({comparisons: []}), undefined);
});

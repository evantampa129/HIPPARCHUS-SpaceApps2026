// Guards the plain-language sentences of the stars and the verdict wording: no technical words, short, easy to read.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const cases = JSON.parse(await readFile(new URL("../src/homeCases.json", import.meta.url), "utf8"));
const plainSrc = await readFile(new URL("../src/plain.ts", import.meta.url), "utf8");
const BANNED = /\b(sigma|PSF|ePSF|epochs?|floor|detectors?|flux|WCS|apertures?)\b|σ/i;
// The words of a text.
const wordsOf = (t) => t.match(/[A-Za-z][A-Za-z'’\-]*/g) ?? [];
// Rough syllable count of a word.
const syl = (w) => Math.max(1, (w.toLowerCase().replace(/e$/, "").match(/[aeiouy]+/g) ?? [""]).length);
// Flesch reading ease of a text.
const flesch = (t) => { const s = Math.max(1, (t.match(/[.!?]+(\s|$)/g) ?? []).length), w = wordsOf(t); return 206.835 - 1.015 * (w.length / s) - 84.6 * (w.reduce((a, x) => a + syl(x), 0) / w.length); };

test("the plain sentences of the stars: no technical word, at most 25 words, reading ease at least 60", () => {
  for (const [id, t] of Object.entries(cases.plain)) {
    assert.equal(t.match(BANNED), null, `${id}: ${t}`);
    assert.ok(wordsOf(t).length <= 25, `${id}: ${wordsOf(t).length} words`);
    // RULE CHANGE (owner): the RW Aur sentence is reworded with the same meaning (2.6 times brighter, not confirmed, the comparison star differs by 14% ± 9%, the readings may have shifted), so every sentence keeps the 60 floor again.
    assert.ok(flesch(t) >= 60, `${id}: reading ease ${flesch(t).toFixed(1)}`);
  }
});

test("the plain answer and error strings in plain.ts use no technical word", () => {
  const strings = [...plainSrc.matchAll(/`([^`]*)`|"([^"\n]{12,})"/g)].map((m) => m[1] ?? m[2]).filter((s) => !/^\//.test(s) && !/\\b|IRSA|\|/.test(s) && !/^(\.\/|\w+:\/\/)/.test(s));
  for (const t of strings) assert.equal(t.match(BANNED), null, t);
});

test("the tour numbers come from the stored evidence through homeCases.json, not from typed text", async () => {
  const tour = await readFile(new URL("../src/JudgeTour.tsx", import.meta.url), "utf8");
  assert.ok(!/\b(9|10|58)\b of\b/.test(tour), "a number is typed into the tour");
  assert.ok(cases.tour.blind.evidence.startsWith("submission/evidence/"));
});

test("item 3: the bars carry the pair's own uncertainty, and a result inside the noise says so", async () => {
  const ts = (await import("typescript")).default;
  const js = ts.transpileModule(plainSrc.replace(/^import .*$/gm, ""), { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
  const m = await import("data:text/javascript;base64," + Buffer.from(js.replace(/import cases[^\n]*\n/, "").replace("cases.plain", "{}").replace(/cases\.tour\.blind/, "{}")).toString("base64"));
  const p = { flux_ratio: 1.5, flux_a: { flux: 10, flux_err: 2 }, flux_b: { flux: 15, flux_err: 3 }, changed: false, significance_with_floor: 1.2 };
  const b = m.brightnessBarsWithError(p);
  assert.ok(Math.abs(b.beforeErr - b.before * 0.2) < 1e-9 && Math.abs(b.afterErr - b.after * 0.2) < 1e-9);
  assert.equal(m.withinNoise(p, "notsig"), true);
  assert.equal(m.withinNoise({ ...p, changed: true, significance_with_floor: 2 }, "changed"), true, "below the rule once the floor is added");
  assert.equal(m.withinNoise({ ...p, changed: true, significance_with_floor: 6.1 }, "changed"), false);
  assert.equal(m.NOISE_LINE, "The difference is within the noise.");
});

test("item 14: the plain card picks the best-covered detector itself", async () => {
  const ts = (await import("typescript")).default;
  const js = ts.transpileModule(plainSrc.replace(/^import .*$/gm, ""), { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
  const m = await import("data:text/javascript;base64," + Buffer.from(js.replace(/import cases[^\n]*\n/, "").replace("cases.plain", "{}").replace(/cases\.tour\.blind/, "{}")).toString("base64"));
  assert.deepEqual(m.bestDetector({ "SPHEREx-D1": 4, "SPHEREx-D2": 11, "SPHEREx-D3": 11 }), { detector: "SPHEREx-D2", n: 11 });
  assert.equal(m.bestDetector({ "SPHEREx-D1": 0 }), null);
});

// The headline, the chip, the plain sentence and "How sure are we" never disagree with the control-star line.
import ts from "typescript";
const plainJs = ts.transpileModule(plainSrc.replace(/import cases from "\.\/homeCases\.json";/, "const cases = { plain: {}, tour: { blind: {} } };"),
  { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const plainM = await import("data:text/javascript;base64," + Buffer.from(plainJs).toString("base64"));
const rv = await readFile(new URL("../src/ResultView.tsx", import.meta.url), "utf8");
const vd = await readFile(new URL("../src/verdict.ts", import.meta.url), "utf8");   // RULE CHANGE (owner): the run verdict moved from ResultView.tsx to verdict.ts

test("C1: a change whose control star moved beyond the floor is 'likely', in the chip, headline, sentence and how-sure line", () => {
  const pair = { flux_ratio: 2.5586, dt_days: 371.2, control_check: "outside_floor", control_star: { ratio: 0.8649, significance: -1.44 }, significance: 175, changed: true };
  const s = plainM.plainAnswer("RW Aurigae", "likely", pair, { comparisons: [pair] });
  // RULE CHANGE (owner): reading ease 60 or more with the same meaning; the comparison star "differs by 14% ± 9%" (its own error), never "also changed"; within the 25-word cap.
  assert.equal(s, "RW Aurigae looks 2.6 times brighter. This is not confirmed. A comparison star differs by 14% ± 9%, so the readings may have shifted.");
  assert.match(vd, /control_check === "outside_floor" \? "likely" : "changed"/);   // RULE CHANGE (owner): same assertion, now on verdict.ts
  assert.match(rv, /likely \$\{down \? "fainter" : "brighter"\} — not confirmed/);
  // RULE CHANGE (owner): the how-sure line no longer says "a comparison star also changed"; it uses the registry wording through likelyLevel().
  assert.match(rv, /runVerdict\(r\) === "likely" \? likelyLevel\(r\)/);
  assert.match(rv, /Not confirmed, \$\{how\}, so a calibration shift cannot be ruled out/);
  assert.doesNotMatch(rv, /comparison star also changed/);   // RULE CHANGE (owner): the old wording must never come back
  assert.match(rv, /kind === "likely"\) return `\$\{k\.stat\} of/);
  assert.equal(cases.cases.find((c) => c.id === "rw_aur").kind, "likely");
  assert.equal(cases.plain.rw_aur, s);
});
test("C1: a changed result whose control star stayed inside the floor keeps the plain 'changed' sentence", () => {
  const pair = { flux_ratio: 1.8, dt_days: 100, control_check: "within_floor", control_star: { ratio: 1.01, significance: 0.3 }, significance: 20, changed: true };
  assert.match(plainM.plainAnswer("Star X", "changed", pair, { comparisons: [pair] }), /^Star X got 1\.80 times brighter in 100 days, at one infrared colour\./);
});

test("M15: the wavelength tolerance shown next to a pair is the backend's rule", async () => {
  const compat = await readFile(new URL("../../backend/hipparchus/compare.py", import.meta.url), "utf8");
  const frac = Number(compat.match(/MAX_DLAMBDA_FRACTION\s*=\s*([0-9.]+)/)[1]);
  assert.match(rv, new RegExp(`MAX_DLAMBDA_FRACTION = ${frac}\\b`));
});

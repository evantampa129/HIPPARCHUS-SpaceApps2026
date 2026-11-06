import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const cases = JSON.parse(await readFile(new URL("../src/homeCases.json", import.meta.url), "utf8"));
const plainSrc = await readFile(new URL("../src/plain.ts", import.meta.url), "utf8");
const BANNED = /\b(sigma|PSF|ePSF|epochs?|floor|detectors?|flux|WCS|apertures?)\b|σ/i;
const wordsOf = (t) => t.match(/[A-Za-z][A-Za-z'’\-]*/g) ?? [];
const syl = (w) => Math.max(1, (w.toLowerCase().replace(/e$/, "").match(/[aeiouy]+/g) ?? [""]).length);
const flesch = (t) => { const s = Math.max(1, (t.match(/[.!?]+(\s|$)/g) ?? []).length), w = wordsOf(t); return 206.835 - 1.015 * (w.length / s) - 84.6 * (w.reduce((a, x) => a + syl(x), 0) / w.length); };

test("the plain sentences of the stars: no technical word, at most 25 words, reading ease at least 60", () => {
  for (const [id, t] of Object.entries(cases.plain)) {
    assert.equal(t.match(BANNED), null, `${id}: ${t}`);
    assert.ok(wordsOf(t).length <= 25, `${id}: ${wordsOf(t).length} words`);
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

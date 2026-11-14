import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// D-UX 4: English is the source; every English sentence the page can show through tr() has a Greek text. Untranslated sentences fail here.
const dir = new URL("../src/", import.meta.url);
const files = (await readdir(dir)).filter((f) => /\.(ts|tsx)$/.test(f) && f !== "i18n.el.ts");
const sources = Object.fromEntries(await Promise.all(files.map(async (f) => [f, await readFile(new URL(f, dir), "utf8")])));
const load = async (f) => {
  const { outputText } = ts.transpileModule(await readFile(new URL(f, dir), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  return import(`data:text/javascript,${encodeURIComponent(outputText)}`);
};
const EL = (await load("i18n.el.ts")).EL;

const literals = [];
for (const [f, s] of Object.entries(sources).filter(([f]) => f !== "i18n.ts")) for (const m of s.matchAll(/\btr\(\s*"((?:[^"\\]|\\.)*)"/g)) literals.push([f, JSON.parse(`"${m[1]}"`)]);

test("every sentence written as tr(\"…\") has a Greek text", () => {
  assert.ok(literals.length > 20);
  const missing = literals.filter(([, en]) => !(en in EL)).map(([f, en]) => `${f}: ${en}`);
  assert.deepEqual(missing, []);
});

test("sentences that reach tr() from data have a Greek text: glossary, tour, story, the What does this mean? lines", async () => {
  const need = [];
  const G = (await load("glossary.ts")).GLOSSARY;
  for (const g of Object.values(G)) need.push(g.term, g.text);
  const T = await load("trustMap.ts");
  for (const s of T.FIRST_RUN_STEPS) need.push(s.title, s.body);
  for (const r of [{ n_epochs: 0, n_usable: 0, comparisons: [], null_tests: [], refused_pairs: {} }, { n_epochs: 3, n_usable: 0, comparisons: [], null_tests: [], refused_pairs: {} }]) { const m = T.resultMessage(r); need.push(m.title, m.body); }
  need.push(T.resultMessage({ n_epochs: 3, n_usable: 2, comparisons: [], null_tests: [], refused_pairs: {} }).title);
  const S = (await load("story.ts")).STORY;
  need.push(S.title, ...S.paragraphs);
  const C = await load("calibration.ts");
  const p = (x) => ({ significance: 2, changed: false, control_star: null, ...x });
  const fl = { significance_with_floor_conservative: 7, calibration_floor_conservative: 0.1 };
  for (const x of [p({}), p({ barely_detected: true }), p({ changed: true }), p({ changed: true, ...fl }), p({ changed: true, significance_with_floor_conservative: 3, calibration_floor_conservative: 0.1 }), p({ changed: true, control_check: "outside_floor" })]) need.push(...C.meaningLines(x));
  assert.ok(need.length >= 25);
  assert.deepEqual(need.filter((en) => !(en in EL)), []);
});

test("no Greek entry is stale: every key still appears in the source", () => {
  const all = Object.values(sources).join("\n");
  const stale = Object.keys(EL).filter((k) => !all.includes(k) && !all.includes(k.replace(/'/g, "\\'")) && !all.includes(k.replace(/"/g, '\\"')));
  assert.deepEqual(stale, []);
});

test("a Greek text is not empty, is not the English sentence, and keeps the same {placeholders}", () => {
  const same = new Set(["English", "Ελληνικά"]);
  for (const [en, el] of Object.entries(EL)) {
    assert.ok(el.trim().length > 0, en);
    if (!same.has(en)) assert.notEqual(el, en);
    assert.deepEqual([...el.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort(), [...en.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort(), en);
  }
});

test("Greek keeps the numbers and symbols the English sentence carries (no result is changed in translation)", () => {
  for (const [en, el] of Object.entries(EL)) {
    for (const tok of en.match(/\d+(?:\.\d+)?|σ/g) ?? []) assert.ok(el.replace(/,/g, ".").includes(tok) || (tok === "σ" && /σ|ς/.test(el)), `${en} -> ${el} lacks ${tok}`);
  }
});

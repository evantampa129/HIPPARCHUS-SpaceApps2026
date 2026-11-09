// Guards the What it means panel for each stored star: sentences cite listed DOIs and carry no numbers.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/whatItMeans.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const { MEANING } = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("each stored star has two or three sentences, and every sourced sentence points at a listed DOI", () => {
  assert.deepEqual(Object.keys(MEANING).sort(), ["barnard", "rw_aur", "wise0855"]);
  for (const m of Object.values(MEANING)) {
    assert.ok(m.lines.length >= 2 && m.lines.length <= 3);
    for (const l of m.lines) {
      assert.ok(l.text.endsWith("."));
      if (l.ref) assert.ok(m.refs.some((r) => r.id === l.ref && /^10\.\d{4,}\//.test(r.doi)));
      else assert.match(l.text, /our reading/, "a sentence without a source must say it is our reading");
    }
    assert.ok(m.lines.some((l) => l.ref), "at least one sentence is backed by a paper");
  }
});

test("no number is stated without a registry value: the panel text has no digits", () => {
  for (const m of Object.values(MEANING)) for (const l of m.lines) assert.doesNotMatch(l.text.replace(/WISE 0855-0714/g, ""), /\d/);
});

test("RW Aur is never called changed without likely or not confirmed", () => {
  for (const l of MEANING.rw_aur.lines) assert.doesNotMatch(l.text, /RW Aur\w* (has )?(changed|brightened)/i);
});

test("the result page shows the panel only for a stored star", async () => {
  const rv = await readFile(new URL("../src/ResultView.tsx", import.meta.url), "utf8");
  assert.match(rv, /starId && MEANING\[starId\] && <WhatItMeans/);
});

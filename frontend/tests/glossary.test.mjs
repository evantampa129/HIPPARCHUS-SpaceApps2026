// Guards the glossary words: each is explained in plain sentences without stating a result.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/glossary.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const G = (await import(`data:text/javascript,${encodeURIComponent(outputText)}`)).GLOSSARY;

test("the five words of the brief are explained, each in one to three plain sentences", () => {
  // RULE CHANGE (owner): the five words of the brief stay; eight more words of Show details are added, one sentence each
  const five = ["epoch", "floor", "refused", "sigma", "wavelength"];
  for (const k of five) assert.ok(k in G, k);
  // RULE CHANGE (owner): the glossary gains the word "magnitude".
  assert.deepEqual(Object.keys(G).sort(), [...five, "bh", "cautious", "central", "flux", "magnitude", "pair", "photon", "ratio", "saturated"].sort());
  for (const g of Object.values(G)) {
    const n = g.text.split(/(?<=\.)\s/).length;
    assert.ok(n >= 1 && n <= 3 && g.text.length < 260, g.term);
  }
});

test("no definition states a result: the only digit is the 5 sigma rule", () => {
  const digits = Object.values(G).flatMap((g) => g.text.match(/\d+(\.\d+)?/g) ?? []);
  assert.deepEqual(digits, ["5"]);
});

test("the sigma and floor words are used in the table, and the refused pair on the trust map", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  const tm = await readFile(new URL("../src/TrustMap.tsx", import.meta.url), "utf8");
  for (const k of ["sigma", "floor", "wavelength", "epoch"]) assert.ok(app.includes(`<Term k="${k}"`), k);
  assert.ok(tm.includes('<Term k="refused"'));
});

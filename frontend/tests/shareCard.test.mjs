// Guards the share card text and its file name.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/shareCard.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const S = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const base = { name: "RW Aurigae", word: "Not confirmed", ratio: 1.25, dmText: "−0.24 mag", badge: "Stored result", link: "https://example.org/?star=rw_aur", showNumber: true };
test("the card carries the verdict word, the number, the badge, the link and the disclaimer", () => {
  const l = S.shareCardLines(base);
  assert.deepEqual([l.title, l.verdict, l.number, l.badge, l.link], ["RW Aurigae", "Not confirmed", "×1.25 brighter", "Stored result", "https://example.org/?star=rw_aur"]);
  assert.match(l.footer, /Not a NASA product/);
});
test("a ratio below one is written as fainter; no ratio, no number", () => {
  assert.equal(S.shareCardLines({ ...base, ratio: 0.8 }).number, "×1.25 fainter");
  for (const r of [null, 0, -1, Number.NaN]) { const l = S.shareCardLines({ ...base, ratio: r }); assert.equal(l.number, null); assert.equal(l.sub, null); }
});
test("the file name has only letters, digits and underscores", () => assert.match(S.shareFileName("ε Indi B (test)"), /^hipparchus_[A-Za-z0-9_]+_card\.png$/));
test("next to No clear change or We can't tell no number is printed", () => {
  const l = S.shareCardLines({ ...base, word: "No clear change", showNumber: false });
  assert.equal(l.number, null); assert.equal(l.sub, null); assert.equal(l.verdict, "No clear change");
});

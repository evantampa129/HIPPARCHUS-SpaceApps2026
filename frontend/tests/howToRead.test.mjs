// Guards the How to read cards: each says what it is and what it does not mean.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/howToRead.ts", import.meta.url), "utf8");
const transpile = (code) => ts.transpileModule(code, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText;
const links = `data:text/javascript,${encodeURIComponent(transpile(await readFile(new URL("../src/repoLinks.ts", import.meta.url), "utf8")))}`;
const outputText = transpile(src).replace('"./repoLinks"', JSON.stringify(links));
const H = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("every card has what it is and what it does not mean", () => {
  assert.ok(H.READ_CARDS.length >= 5);
  for (const c of H.READ_CARDS) { assert.ok(c.title && c.is.length > 20 && c.isNot.length > 10, c.id); }
  assert.equal(new Set(H.READ_CARDS.map((c) => c.id)).size, H.READ_CARDS.length);
});
test("the link goes to docs/LIMITATIONS.md at the last commit that had it", () => assert.match(H.LIMITATIONS_URL, /\/blob\/474e80f8e4d3446a0c249ddbe333582631133cee\/docs\/LIMITATIONS\.md$/));

// Guards the one-word verdict for each of the four kinds.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/verdictWord.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const W = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("each of the four kinds has its one word and a meaning", () => {
  assert.deepEqual(W.VERDICT_WORD, { changed: "Changed", likely: "Not confirmed", notsig: "No clear change", refused: "We can't tell" });
  for (const k of Object.keys(W.VERDICT_WORD)) assert.ok(W.VERDICT_MEANING[k].length > 30, k);
});
test("the word of a likely change never says it changed", () => assert.doesNotMatch(W.VERDICT_WORD.likely, /^Changed$/));

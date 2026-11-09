// Guards the split of a text into its first sentence and the rest that goes into a More fold.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/moreFold.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const { splitFirstSentence } = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("the first sentence and the rest together are the original text", () => {
  const t = "NEOSSat is a small telescope. This lists its looks at this spot. Only the list is fetched.";
  const { first, rest } = splitFirstSentence(t);
  assert.equal(first, "NEOSSat is a small telescope.");
  assert.equal(first + " " + rest, t);
});

test("a single sentence has no rest", () => {
  assert.deepEqual(splitFirstSentence("Only one sentence here."), { first: "Only one sentence here.", rest: "" });
});

test("a number with a decimal point does not end the first sentence", () => {
  const { first } = splitFirstSentence("The ratio is 2.56 times larger. More follows.");
  assert.equal(first, "The ratio is 2.56 times larger.");
});

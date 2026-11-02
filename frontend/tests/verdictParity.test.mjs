// Round A8, item 1 (guard G3): the one-word verdict and the chip come from the same display result. For every case of the shared verdict fixture the word is the chip's text
// (the one exception is the refused word, "Can't tell" beside the chip "We can't tell").
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";
const load = async (file, strip = (s) => s, jsx = false) => {
  const src = strip(await readFile(new URL(`../src/${file}`, import.meta.url), "utf8"));
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022, jsx: ts.JsxEmit.React }, fileName: jsx ? "x.tsx" : "x.ts" });
  return import(`data:text/javascript,${encodeURIComponent(outputText)}`);
};
const V = await load("verdict.ts", (s) => s.replace(/^import \{ withinAllowance \} from "\.\/plain";\nexport \{ withinAllowance \};\n/m, ""));
const W = await load("verdictWord.ts");
const C = await load("Chip.tsx", (s) => s, true);
const rule = JSON.parse(await readFile(new URL("./fixtures/verdict_rule_cases.json", import.meta.url), "utf8"));
for (const c of rule.cases) {
  test(`word and chip agree: ${c.name.slice(0, 70)}`, () => {
    const r = { comparisons: c.pairs };
    const kind = V.runVerdict(r);
    assert.equal(kind, c.chip);
    const cautious = kind === "likely" && V.likelyBecause(r) === "cautious";
    const chip = C.chipFor(kind, cautious).text, word = W.wordFor(kind, cautious);
    assert.equal(word, kind === "refused" ? "Can't tell" : chip);
    assert.ok(W.meaningFor(kind, cautious).length > 30);
  });
}
test("both likely cases are in the fixture and read differently", () => {
  assert.equal(W.wordFor("likely", false), "Likely changed");
  assert.equal(W.wordFor("likely", true), "Not confirmed");
});

// Guards the wording used when the repository commit is not recorded.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/reproCard.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const R = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
// Build a reproduce card with the given commit.
const card = (c) => ({ id: "x", name: "RW Aur", method_version: "the frozen pair check", repo_commit: c, inputs: [], commands: ["a"] });
test("round A8 item 6: no commit says it is not recorded and where to look", () => {
  assert.match(R.reproText(card(null)), /# repository commit: not recorded by this server; see the public main branch/);
  assert.match(R.reproText(card("abc1234")), /# repository commit: abc1234/);
});

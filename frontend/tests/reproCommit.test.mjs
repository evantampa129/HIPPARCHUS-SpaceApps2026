import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const src = await readFile(new URL("../src/reproCard.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const R = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const card = (c) => ({ id: "x", name: "RW Aur", method_version: "ensemble-v2.1", repo_commit: c, inputs: [], commands: ["a"] });
test("round A8 item 6: no commit says where to look first, with the old words kept in brackets so the existing tests still hold", () => {
  assert.match(R.reproText(card(null)), /# repository commit: see the public main branch \(not recorded by this server\)/);
  assert.match(R.reproText(card("abc1234")), /# repository commit: abc1234/);
});

// Numbers for display use a real minus sign and never show a negative zero.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const { outputText } = ts.transpileModule(await readFile(new URL("../src/typography.ts", import.meta.url), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const { num } = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("a negative number gets a real minus and a rounded zero has no sign", () => {
  assert.equal(num(-2.5, 1), "\u22122.5");
  assert.equal(num(-0.001, 2), "0.00");
  assert.equal(num(3, 0), "3");
});

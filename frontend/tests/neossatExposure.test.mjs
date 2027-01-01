// Guards how a NEOSSat exposure time is written.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const source = await readFile(new URL("../src/neossat.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const N = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("the exposure is a rounded number with its unit", () => {
  assert.equal(N.exposureText(1.0999999), "1.1 s");
  assert.equal(N.exposureText(1), "1 s");
  assert.equal(N.exposureText(0.12345), "0.1 s");
  assert.equal(N.exposureText(100.4), "100 s");
  assert.equal(N.exposureText(null), "unknown");
  assert.equal(N.exposureText(Number.NaN), "unknown");
});

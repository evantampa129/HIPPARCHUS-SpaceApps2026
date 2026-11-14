import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
const src = readFileSync(new URL("../src/formMotion.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("the path needs the epoch and both components", () => {
  assert.deepEqual(m.formMotion("2000", "-8123.7", "673.2"), { pmRa: -8123.7, pmDec: 673.2, atYear: 2026 });
  assert.equal(m.formMotion("", "1", "2"), null); assert.equal(m.formMotion("2000", "1", ""), null); assert.equal(m.formMotion("2000", "", "2"), null);
});
test("a value that is not a number, or is absurd, gives no path", () => {
  assert.equal(m.formMotion("2000", "abc", "2"), null); assert.equal(m.formMotion("x", "1", "2"), null); assert.equal(m.formMotion("2000", "1e9", "2"), null);
});
test("the query carries the three numbers", () => {
  assert.equal(m.formMotionQuery({ pmRa: -8123.7, pmDec: 673.2, atYear: 2026 }), "&pm_ra=-8123.7&pm_dec=673.2&at_year=2026");
});

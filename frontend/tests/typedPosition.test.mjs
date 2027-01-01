// Guards reading a typed position as decimals or sexagesimal, and never reading a name as one.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/typedPosition.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const { parseTypedPosition: p } = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("decimal pairs keep the typed text (audit 2026-12-16: 279.23 38.78 went to a name resolver and came back as Vega)", () => {
  assert.deepEqual(p("279.23 38.78"), { ra: "279.23", dec: "38.78" });
  assert.deepEqual(p("279.23, -38.78"), { ra: "279.23", dec: "-38.78" });
  assert.deepEqual(p("  76.956   30.401 "), { ra: "76.956", dec: "30.401" });
});

test("sexagesimal forms of the documented formats are split into RA and Dec", () => {
  assert.deepEqual(p("08h55m10.831s -7d14m42.53s"), { ra: "08h55m10.831s", dec: "-7d14m42.53s" });
  assert.deepEqual(p("18:36:56.3 +38:47:01"), { ra: "18:36:56.3", dec: "+38:47:01" });
  assert.deepEqual(p("18 36 56.3 +38 47 01"), { ra: "18 36 56.3", dec: "+38 47 01" });
  assert.deepEqual(p("18 36 56.3, 38 47 01"), { ra: "18 36 56.3", dec: "38 47 01" });
  assert.deepEqual(p("18h 36m 56.3s +38d 47m 01s"), { ra: "18h 36m 56.3s", dec: "+38d 47m 01s" });
});

test("names are never read as coordinates", () => {
  for (const n of ["Vega", "HD 10069", "HIP 91262", "47 Tuc", "3C 273", "55 Cnc", "Barnard's Star", "WISE 0855-0714", "Gaia DR3 4472832130942575872", "GJ 1061", "2MASS J12345678+1234567", "RW Aur", "M 31", "NGC 224", "61 Cyg"]) {
    assert.equal(p(n), null, n);
  }
});

test("one number or three is not a position", () => {
  assert.equal(p("279.23"), null);
  assert.equal(p("1 2 3"), null);
  assert.equal(p(""), null);
});

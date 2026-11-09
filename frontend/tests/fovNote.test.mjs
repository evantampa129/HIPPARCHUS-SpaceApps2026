// Guards the note under the field-of-view control and the warning for larger fields.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/fovNote.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const F = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("no note at the default field or a smaller one", () => { assert.equal(F.fovResultNote(3, 3, 56, 18), null); assert.equal(F.fovResultNote(undefined, 3, 56, 18), null); });
test("a larger field warns that epochs can drop and recommends the default", () => {
  const t = F.fovResultNote(6, 3, 8, 4);
  assert.match(t, /larger than the default 3/); assert.match(t, /8 listed, 4 usable/); assert.match(t, /recommend the default field of 3 arcmin/);
});
test("the control says the image updates only after a new analysis", () => assert.match(F.FOV_REFRESH_NOTE, /do not change until then/));

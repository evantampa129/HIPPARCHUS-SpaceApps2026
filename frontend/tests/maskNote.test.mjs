// Guards the note about masked or flagged pixels.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

const source = await readFile(new URL("../src/maskNote.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const { maskNote } = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("a saturated core is named and said to be masked", () => {
  const n = maskNote([{ code: "flagged_pixels", message: "Pixels on the target are flagged: SATURATED (12 px)." }]);
  assert.match(n, /^Saturated core masked\./);
  assert.match(n, /dark red/);
  assert.match(n, /SATURATED \(12 px\)/);
});
test("other flags say flagged pixels", () => {
  assert.match(maskNote([{ code: "flagged_pixels", message: "Pixels on the target are flagged: PERSIST (3 px)." }]), /^Flagged pixels masked\./);
});
test("no flagged issue gives no note", () => {
  assert.equal(maskNote([{ code: "calibration_warning", message: "x" }]), null);
  assert.equal(maskNote([]), null);
});

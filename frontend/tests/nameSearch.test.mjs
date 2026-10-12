import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

// plain.ts imports only types and a JSON file; we drop those lines and load the two functions we test.
let src = await readFile(new URL("../src/plain.ts", import.meta.url), "utf8");
const start = src.indexOf("/** What a name search does");
const end = src.indexOf("/** The detector with the most photos");
const bestSrc = src.slice(src.indexOf("export function bestDetector"), src.indexOf("\n}\n", src.indexOf("export function bestDetector")) + 3);
const { outputText } = ts.transpileModule(src.slice(start, end) + "\n" + bestSrc, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const P = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("a name search uses the detector that has photos of the star, not always detector 1", () => {
  assert.deepEqual(P.nameSearchPlan({ "SPHEREx-D1": 0, "SPHEREx-D3": 12, "SPHEREx-D5": 7 }, "T Tau"), { detector: "SPHEREx-D3", n: 12, message: null });
  assert.equal(P.nameSearchPlan({ "SPHEREx-D1": 5, "SPHEREx-D2": 5 }, "X").detector, "SPHEREx-D1");
});

test("no coverage gives a clear message that names the star and says nothing about the star itself", () => {
  const p = P.nameSearchPlan({ "SPHEREx-D1": 0, "SPHEREx-D2": 0 }, "Polaris");
  assert.equal(p.detector, null);
  assert.match(p.message, /no photo of Polaris/);
  assert.match(p.message, /does not say anything about the star/);
  assert.equal(P.nameSearchPlan({}, "Polaris").detector, null);
});

test("the front door name search asks for coverage and keeps the proper motion of the resolved name", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  const body = app.slice(app.indexOf("const findStar"), app.indexOf("const analyzeTarget"));
  assert.match(body, /nameSearchPlan\(listing\.per_detector/);
  assert.match(body, /motionForCentre\(at, at\)/);
  assert.doesNotMatch(body, /analyze\(\{ ra: String\(at\.ra\), dec: String\(at\.dec\), detector \}\)/);
});

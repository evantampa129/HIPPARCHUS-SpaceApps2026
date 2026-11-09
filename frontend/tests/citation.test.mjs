// Guards the citation block built from the data releases and DOIs of the epochs.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/citation.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
// Build an epoch carrying the given release and DOI.
const ep = (release, doi) => ({ provenance: { obs: { release, doi } } });

test("one entry per distinct release and DOI, in order", () => {
  assert.deepEqual(m.dataDois([ep("spherex_dr1", "10.26131/IRSA678"), ep("spherex_dr1", "10.26131/IRSA678"), ep("qr2", "10.26131/IRSA999")]).map((d) => d.doi), ["10.26131/IRSA678", "10.26131/IRSA999"]);
});
test("the citation carries every data DOI as a link and says it is not a NASA product", () => {
  const t = m.citationText([ep("spherex_dr1", "10.26131/IRSA678")], { ra: 76.956, dec: 30.401 });
  assert.match(t, /https:\/\/doi\.org\/10\.26131\/IRSA678/); assert.match(t, /RA 76\.9560°, Dec 30\.4010°/); assert.match(t, /not a NASA product/);
});
test("no DOI, no citation", () => {
  assert.equal(m.citationText([ep("x", "")]), null); assert.equal(m.citationText([]), null);
});

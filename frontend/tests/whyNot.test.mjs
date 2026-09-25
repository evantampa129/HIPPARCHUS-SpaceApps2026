import assert from "node:assert/strict";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import ts from "typescript";

// whyNot.ts imports overlays.ts (types and one function), so both are transpiled side by side.
const dir = await mkdtemp(join(tmpdir(), "whynot-"));
for (const f of ["overlays", "whyNot"]) {
  const src = await readFile(new URL(`../src/${f}.ts`, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
  await writeFile(join(dir, `${f}.mjs`), outputText.replace('"./overlays"', '"./overlays.mjs"'));
}
const W = await import(join(dir, "whyNot.mjs"));

test("the wavelength drawing puts both wavelengths and the allowed window on one axis", () => {
  const d = W.wavelengthDrawing({ wavelength_a: 1.0, wavelength_b: 1.5, limit_um: 0.04 });
  assert.equal(d.within, false);
  assert.ok(Math.abs(d.shift - 0.5) < 1e-9);
  assert.ok(d.xa >= 0 && d.xb <= d.W && d.xa < d.xb);
  assert.ok(d.bandLo < d.xa && d.xa < d.bandHi && d.bandHi < d.xb, "the second wavelength lies outside the allowed window");
});

test("the sentence says how many times over the allowed shift, and says so when it is not the reason", () => {
  const over = W.wavelengthSentence(W.wavelengthDrawing({ wavelength_a: 1.0, wavelength_b: 1.5, limit_um: 0.05 }));
  assert.match(over, /0\.500 µm apart[\s\S]*0\.050 µm allowed \(10\.0 times\)/);
  const inside = W.wavelengthSentence(W.wavelengthDrawing({ wavelength_a: 1.0, wavelength_b: 1.01, limit_um: 0.05 }));
  assert.match(inside, /wavelength is not the reason/);
});

const ov = (planes, ap = [7, 3], star = { x: 8, y: 0 }) => ({
  shape: [4, 4], geometry: { ...star, aperture_radius_px: 1.5, aperture_runs: ap },
  flags: { available: true, planes },
});
const plane = (name, role, runs, n_in_aperture = 0) => ({ name, role, runs, n_in_aperture });

test("only reject planes are drawn, and cells inside the aperture are marked", () => {
  const d = W.flagDrawing(ov([plane("SAT", "reject", [7, 2, 14, 1], 2), plane("WARN", "warning", [0, 1])]));
  assert.equal(d.cells.length, 3);
  assert.equal(d.nInAperture, 2);
  assert.deepEqual(d.planes, ["SAT"]);
  assert.match(W.flagSentence(d, "Earlier exposure"), /2 pixels inside the star's aperture are flagged \(SAT\)/);
});

test("no flags available or none rejected gives an empty drawing and a plain sentence", () => {
  const none = W.flagDrawing(ov([]));
  assert.equal(none.cells.length, 0);
  assert.match(W.flagSentence(none, "Later exposure"), /no rejected pixel falls inside/);
  const off = W.flagDrawing({ ...ov([plane("SAT", "reject", [0, 1])]), flags: { available: false, planes: [] } });
  assert.equal(off.cells.length, 0);
});

test("a malformed run list draws nothing instead of failing", () => {
  const d = W.flagDrawing(ov([plane("SAT", "reject", [3, 99], 0)]));
  assert.equal(d.cells.length, 0);
});

test("the picker lists only refused pairs, with both dates and the reason in words", () => {
  const epochs = [1, 2, 3].map((n) => ({ obs_id: `E${n}`, date_obs: `2025-01-0${n}T00:00:00`, mjd: n, wavelength_um: 1, usable: true }));
  const cells = [
    { i: 0, j: 1, kind: "comparison", codes: [], reasons: [] },
    { i: 0, j: 2, kind: "refused", codes: ["wavelength_mismatch"], reasons: ["x"] },
    { i: 1, j: 2, kind: "refused", codes: ["flagged_pixels", "wavelength_mismatch"], reasons: ["y"] },
  ];
  const p = W.refusedPairs({ analysis_id: "a", n_epochs: 3, counts: {}, epochs, cells });
  assert.deepEqual(p.map((x) => x.key), ["0-2", "1-2"]);
  assert.equal(p[0].label, "2025-01-01 and 2025-01-03: wavelength mismatch");
  assert.match(p[1].label, /flagged pixels, wavelength mismatch$/);
});

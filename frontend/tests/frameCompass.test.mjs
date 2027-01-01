// Guards the scale bar and compass drawn on each frame.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/frameCompass.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
const std = { north: [0, 1], east: [-1, 0], pixel_arcsec: 6.15, shape: [21, 21] };

test("the bar is the longest round length that takes at most a third of the frame", () => {
  assert.equal(m.barArcsec(129.15), 30);       // 3 arcmin frames of the app: 43 arcsec is the limit, 30 fits
  assert.equal(m.barArcsec(10), 2);
  assert.equal(m.barArcsec(0.5), 1);           // never nothing
  assert.equal(m.barArcsec(10000), 300);
});
test("north up and east left: the arrow of north goes up the screen and the one of east to the left", () => {
  const L = m.compassLayout(std);
  assert.ok(L.north[1] < L.centre[1] && Math.abs(L.north[0] - L.centre[0]) < 1e-9);
  assert.ok(L.east[0] < L.centre[0] && Math.abs(L.east[1] - L.centre[1]) < 1e-9);
  assert.match(L.label, /north points up, east left/);
});
test("the bar width follows the frame size, from the pixel scale", () => {
  const L = m.compassLayout(std);          // 21 * 6.15 = 129.15 arcsec, bar 30
  assert.equal(L.bar_arcsec, 30); assert.ok(Math.abs(L.bar_width - (30 / 129.15) * 100) < 1e-9); assert.equal(L.bar_label, "30″");
});
test("a rotated frame turns the compass; a non-square grid is measured on its longer side", () => {
  const L = m.compassLayout({ north: [1, 0], east: [0, 1], pixel_arcsec: 6, shape: [10, 30] });
  assert.ok(L.north[0] > L.centre[0] && L.east[1] < L.centre[1]);
  assert.ok(Math.abs(L.bar_width - (L.bar_arcsec / 180) * 100) < 1e-9);
});

test("the letters of the compass stay inside the frame at every rotation (the E was at 99.3 of 100 on a rotated frame)", () => {
  for (let deg = 0; deg < 360; deg += 5) {
    const a = (deg * Math.PI) / 180;
    for (const sign of [1, -1]) {
      const north = [Math.cos(a), Math.sin(a)], east = [sign * -Math.sin(a), sign * Math.cos(a)];
      const L = m.compassLayout({ north, east, pixel_arcsec: 6.15, shape: [21, 21] });
      const [cx, cy] = L.centre;
      for (const tip of [L.north, L.east]) {
        const lx = tip[0] + (tip[0] - cx) * 0.32, ly = tip[1] + (tip[1] - cy) * 0.32;   // where FrameCompass puts the letter
        assert.ok(lx >= 6.99 && lx <= 93.01 && ly >= 6.99 && ly <= 93.01, `rotation ${deg}: letter at ${lx.toFixed(1)}, ${ly.toFixed(1)}`);
      }
    }
  }
});

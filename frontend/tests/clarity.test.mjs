// Guards home-page clarity: the share card metadata, touch target sizes and the home case wording.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");
const cases = JSON.parse(await readFile(new URL("../src/homeCases.json", import.meta.url), "utf8"));

test("Open Graph card: title, description, direct URL, an image that exists", async () => {
  for (const p of ['og:title', 'og:description', 'og:url', 'og:image', 'twitter:card']) assert.ok(html.includes(p), p);
  assert.ok(html.includes("https://evantampa129-hipparchus.hf.space/og.png"));
  assert.ok((await readFile(new URL("../public/og.png", import.meta.url))).length > 10000);
  assert.ok(!/NASA logo|meatball/i.test(html));
});

test("touch targets of at least 44 px are set for touch screens", () => {
  assert.match(css, /pointer: coarse[\s\S]*min-height: 44px/);
});

test("the home cards lead with the floor-aware answer and use one Barnard wording", () => {
  const by = Object.fromEntries(cases.cases.map((c) => [c.id, c]));
  // RULE CHANGE (owner): RW Aur is "Likely changed, not confirmed" because its own control star differs by 14% ± 9%.
  assert.equal(by.rw_aur.key, "Likely brighter ×2.56 at 0.76 µm, not confirmed: a control star differs by 14% ± 9%");
  assert.match(by.rw_aur.detail, /central floor.*conservative floor.*statistical only/);
  assert.equal(by.barnard.key, "Comparison refused, 0/58 usable");
  assert.match(by.barnard.detail, /Flagged pixels on the star in all 58 epochs \(saturation and related flags\)/);
});

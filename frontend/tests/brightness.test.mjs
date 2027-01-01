// The yearly brightness diagram: one ground-based band, one value a year, SPHEREx dates only marked.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const read = async (f) => readFile(new URL(`../src/${f}`, import.meta.url), "utf8");

test("brightness.json holds yearly values of the two changing stars, in one band, with SPHEREx dates", async () => {
  const data = JSON.parse(await read("brightness.json"));
  assert.deepEqual(Object.keys(data), ["rw_aur", "r_dra"]);
  for (const [id, star] of Object.entries(data)) {
    assert.equal(star.band, "g", id);
    assert.equal(new Set(star.years.map((y) => y.year)).size, star.years.length, id);
    for (const y of star.years) assert.ok(y.brightest <= y.middle && y.middle <= y.faintest && y.nights > 0, `${id} ${y.year}`);
    assert.ok(star.spherex_dates.length > 0 && star.spherex_dates.every((d) => /^20\d\d-\d\d-\d\d$/.test(d)), id);
  }
});

test("the diagram says the values are not compared with SPHEREx and names its source", async () => {
  const src = await read("Brightness.tsx");
  assert.match(src, /not SPHEREx values and are not compared with them/);
  assert.match(src, /Kochanek et al\. 2017; Shappee et al\. 2014/);
});

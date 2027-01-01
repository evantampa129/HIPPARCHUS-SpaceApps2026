// Written by an AI coding assistant (Anthropic Claude).
// The five challenge stars open by name and by coordinates from stored values only.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { build } from "esbuild";

const bundle = await build({ entryPoints: ["src/fiveStars.ts"], bundle: true, format: "esm", write: false });
const S = await import(`data:text/javascript,${encodeURIComponent(bundle.outputFiles[0].text)}`);
const json = (p) => JSON.parse(readFileSync(p, "utf8"));
const films = json("public/sky/index.json");

test("every stored film has a name and its own position", () => {
  for (const p of films) {
    assert.equal(S.starByName(p.name), p.id, p.name);
    assert.deepEqual(S.starByPosition(p.ra, p.dec), { id: p.id, old: false });
  }
});

test("the older positions are the stored catalogue positions", () => {
  const names = json("../backend/hipparchus/name_table.json").entries;
  const catalog = json("../backend/hipparchus/target_catalog.json").targets;
  const all = [...Object.values(names), ...Object.values(catalog)];
  for (const id of ["barnard", "eps_indi_b", "wise0855", "rw_aur", "r_dra"]) {
    assert.ok(S.STAR_POSITIONS[id].slice(1).some(([ra, dec]) => all.some((c) => Math.abs(c.ra_j2000 - ra) < 1e-5 && Math.abs(c.dec_j2000 - dec) < 1e-5)), id);
  }
});

test("the coordinates the challenge prints are WISE 0855's older position", () => {
  const ra = (8 + 55 / 60 + 10.831 / 3600) * 15, dec = -(7 + 14 / 60 + 42.53 / 3600);
  assert.deepEqual(S.starByPosition(ra, dec), { id: "wise0855", old: true });
});

test("a position or a name that is none of the five matches none", () => {
  assert.equal(S.starByPosition(279.23, 38.78), null);
  assert.equal(S.starByPosition(269.4463, 4.7867), null);
  assert.equal(S.starByName("Vega"), null);
});

test("Barnard's Star moves the same way everywhere: north, in the long film and in the study", async () => {
  const { readFileSync } = await import("node:fs");
  const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
  const tops = read("../public/motion/barnard.json").frames.map((f) => f.at.y);          // percent from the top, north up
  assert.ok(tops.every((v, i) => i === 0 || v <= tops[i - 1]) && tops.at(-1) < tops[0] - 50, String(tops));
  const moved = read("../src/found.json").study.points.map((p) => p.moved);
  assert.ok(moved.at(-1) > 700);
});

test("the picture shown while a film loads is that film's own first picture", () => {
  for (const id of ["barnard", "eps_indi_b", "wise0855", "eros"]) {
    const first = json(`public/motion/${id}.json`).frames[0].image.split(",", 2)[1];
    assert.equal(readFileSync(`public/motion/${id}.first.webp`).toString("base64"), first, id);
  }
});

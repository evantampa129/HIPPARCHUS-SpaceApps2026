import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (p) => readFileSync(new URL(p, import.meta.url));
const owner = JSON.parse(read("../src/whyIBuilt.json"));
const count = (t) => t.trim().split(/\s+/).filter(Boolean).length;

test("the owner's two About texts stay within their limits, and a photo has the owner's name as its text", () => {
  assert.ok(count(owner.text) <= 40);
  assert.ok(count(owner.tested) <= 80);
  assert.ok(count(owner.expert) <= 80);
  if (owner.photo) assert.ok(owner.name.trim(), "a photo needs the owner's name as alternative text");
});

test("the first-screen picture is the first picture of the shipped RW Aurigae film, byte for byte", () => {
  const film = JSON.parse(read("../public/sky/rw_aur.json"));
  assert.deepEqual(read("../public/hero/rw_aur.png"), Buffer.from(film.visits[0].png.split(",")[1], "base64"));
});

test("why it matters, who it is for and how it works: at most 90 words", () => {
  const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
  const block = app.slice(app.indexOf('data-testid="why-how"'), app.indexOf("</section>", app.indexOf('data-testid="why-how"')));
  const words = count(block.slice(block.indexOf(">") + 1).replace(/<[^>]*>/g, " "));
  assert.ok(words > 20 && words <= 90, `${words} words`);
});

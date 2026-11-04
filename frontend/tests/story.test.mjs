import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// C2: the story behind the name is short, cited, and the app and the README tell the same story.
const ts = await readFile(new URL("../src/story.ts", import.meta.url), "utf8");
const readme = await readFile(new URL("../../README.md", import.meta.url), "utf8");
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const bib = await readFile(new URL("../../report/story_references.bib", import.meta.url), "utf8");
const paragraphs = [...ts.matchAll(/^    "(.+)",$/gm)].map((m) => m[1]);
const labels = [...ts.matchAll(/label: "([^"]+)"/g)].map((m) => m[1]);
const title = ts.match(/title: "([^"]+)"/)[1];

test("three short paragraphs; the whole card on screen (title, paragraphs, source line) is at most 90 words", () => {
  assert.equal(paragraphs.length, 3);
  const onScreen = [title, ...paragraphs, "Sources: " + labels.join("; ") + "."].join(" ");
  const n = onScreen.split(/\s+/).length;
  assert.ok(n <= 90, `${n} words`);
});

test("the sources are present: MacTutor, Pliny, Schironi, Gysembergh et al., with their links", () => {
  assert.match(ts, /https:\/\/mathshistory\.st-andrews\.ac\.uk\/Biographies\/Hipparchus\//);
  assert.match(ts, /Pliny, Natural History 2\.95/);
  assert.match(ts, /https:\/\/arxiv\.org\/abs\/2410\.19228/);
  assert.match(ts, /https:\/\/doi\.org\/10\.1177\/00218286221128289/);
  for (const k of ["Naturalis Historia", "Rackham", "1938", "Schironi", "2410.19228", "Gysembergh", "Zingg", "53(4), 383–393 (2022)", "10.1177/00218286221128289"]) assert.ok(readme.includes(k), k);
  for (const k of ["Rackham", "2410.19228", "Gysembergh", "383--393", "10.1177/00218286221128289", "mathshistory.st-andrews.ac.uk"]) assert.ok(bib.includes(k), k);
});

test("the new-star story is worded as Pliny's, undated by Pliny, and read with caution", () => {
  const all = paragraphs.join(" ");
  assert.ok(all.includes("Pliny writes that Hipparchus saw a new star (modern historians place it around 134 BCE; whether it was a nova or a comet is uncertain)"));
  assert.ok(all.includes("Historians read the story with caution"));
  assert.match(all, /precession/);
  assert.match(all, /wavelength/);
  assert.ok(!/supernova|first (star )?catalogue|invented/i.test(all + " " + readme.slice(readme.indexOf("## Why the name Hipparchus?"), readme.indexOf("## How HIPPARCHUS answers"))));
});

test("the README tells the same three paragraphs", () => {
  const sec = readme.slice(readme.indexOf("## Why the name Hipparchus?"), readme.indexOf("## How HIPPARCHUS answers"));
  for (const p of paragraphs) assert.ok(sec.includes(p), p);
});

test("the app shows it outside the embed view", () => {
  // RULE CHANGE (owner 2026-12-15, simple and clean UI): the story is OFF the home; it is the full story in Tools (Science) and on the "About the name" page reached from the footer, hidden in embed and on results.
  assert.match(app, /\{!embed && \(science \|\| about\) && <NameStory collapsed=\{false\} \/>\}/);
});

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { NO_DETAILS, readmeAndDetails } from "./publicDocs.mjs";

// C2: the story behind the name is short, cited, and the app and the README tell the same story.
const ts = await readFile(new URL("../src/story.ts", import.meta.url), "utf8");
const readme = await readmeAndDetails();
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const bib = await readFile(new URL("../../report/story_references.bib", import.meta.url), "utf8");
// The paragraphs written in story.ts.
const paragraphs = [...ts.matchAll(/^    "(.+)",$/gm)].map((m) => m[1]);
// The source labels written in story.ts.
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
  // The bibliography list is in docs/details.html; the story text and report bibliography are checked without it.
  if (!NO_DETAILS) for (const k of ["Naturalis Historia", "Rackham", "1938", "Schironi", "2410.19228", "Gysembergh", "Zingg", "53(4), 383–393 (2022)", "10.1177/00218286221128289"]) assert.ok(readme.includes(k), k);
  for (const k of ["Rackham", "2410.19228", "Gysembergh", "383--393", "10.1177/00218286221128289", "mathshistory.st-andrews.ac.uk"]) assert.ok(bib.includes(k), k);
});

test("the new-star story is worded as Pliny's, undated by Pliny, and read with caution", () => {
  // RULE CHANGE (owner): dates use BC throughout (one form), and the precession values are the modern IAU 2006 rate and the rate Ptolemy reports.
  const all = paragraphs.join(" ");
  assert.ok(!/BCE/.test(all + readme), "one era form");
  assert.ok(all.includes("now 50.29″ a year (IAU 2006)") && all.includes("at least 1° a century (about 36″ a year, per Ptolemy)"));
  assert.ok(all.includes("Pliny writes that Hipparchus saw a new star (modern historians place it around 134 BC; whether it was a nova or a comet is uncertain)"));
  assert.ok(all.includes("Historians read the story with caution"));
  assert.match(all, /precession/);
  assert.match(all, /wavelength/);
  assert.ok(!/supernova|first (star )?catalogue|invented/i.test(all + " " + readme.slice(readme.indexOf("## Why the name Hipparchus?"), readme.indexOf("## How HIPPARCHUS answers"))));
});

test("the README tells the same three paragraphs", { skip: NO_DETAILS }, () => {
  const sec = readme.slice(readme.indexOf("## Why the name Hipparchus?"), readme.indexOf("## How HIPPARCHUS answers"));
  for (const p of paragraphs) assert.ok(sec.includes(p), p);
});

test("the app shows it outside the embed view", () => {
  // RULE CHANGE (owner): the story is OFF the home; it is the full story in Tools (Science) and on the "About the name" page reached from the footer, hidden in embed and on results.
  assert.match(app, /\{!embed && \(science \|\| about\) && <NameStory collapsed=\{false\} \/>\}/);
});

test("the RW Aur story has three screens of at most 40 words, easy to read (F2, owner 2026-12-15)", async () => {
  const src = await readFile(new URL("../src/Story.tsx", import.meta.url), "utf8");
  const block = src.slice(src.indexOf("STORY_SCREENS"), src.indexOf("] as const;"));
  const texts = [...block.matchAll(/t: (?:"([^"]+)"|`([^`]+)`)/g)].map((m) => (m[1] ?? m[2]).replace("${PLAIN_SENTENCES.rw_aur}", "A young star got 2.56 times brighter in 371 days, at one infrared colour."));
  assert.equal(texts.length, 3);
  const ease = (t) => { const w = t.match(/[A-Za-z0-9’']+/g); const s = (t.match(/[.!?]/g) ?? []).length || 1; const sy = w.reduce((a, x) => a + Math.max(1, (x.toLowerCase().match(/[aeiouy]+/g) ?? []).length), 0); return 206.835 - 1.015 * w.length / s - 84.6 * sy / w.length; };
  for (const t of texts) { assert.ok(t.split(/\s+/).length <= 40, t); assert.ok(ease(t) >= 60, `${t} (${ease(t).toFixed(0)})`); }
});

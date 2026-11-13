import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// C2: the story behind the name is short, cited, and the app and the README tell the same story.
const ts = await readFile(new URL("../src/story.ts", import.meta.url), "utf8");
const readme = await readFile(new URL("../../README.md", import.meta.url), "utf8");
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const paragraphs = [...ts.matchAll(/^    "(.+)",$/gm)].map((m) => m[1]);

test("three short paragraphs and a MacTutor source", () => {
  assert.equal(paragraphs.length, 3);
  assert.ok(paragraphs.join(" ").split(/\s+/).length < 130);
  assert.match(ts, /https:\/\/mathshistory\.st-andrews\.ac\.uk\/Biographies\/Hipparchus\//);
});

test("the README tells the same story with the same source, and does not claim more than the source", () => {
  const sec = readme.slice(readme.indexOf("## Why the name Hipparchus?"), readme.indexOf("## How HIPPARCHUS answers"));
  for (const p of paragraphs.slice(0, 2)) assert.ok(sec.includes(p), p);
  assert.ok(sec.includes("mathshistory.st-andrews.ac.uk/Biographies/Hipparchus/"));
  assert.ok(!/supernova|first star catalogue|invented/i.test(paragraphs.join(" ")));
});

test("the app shows it outside the embed view", () => {
  assert.match(app, /\{!embed && <NameStory \/>\}/);
});

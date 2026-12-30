import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// The privacy note of the app footer and the two Space READMEs must be the same words, and must describe what guard.py does.
const src = await readFile(new URL("../src/privacy.ts", import.meta.url), "utf8");
const note = [...src.matchAll(/^\s*("(?:[^"\\]|\\.)*"),?\s*$/gm)].map((m) => JSON.parse(m[1])).join(" ");

test("the note is in both Space READMEs word for word", async () => {
  assert.ok(note.length > 300);
  for (const f of ["space_README.txt", "space_README_live.txt"]) {
    const t = (await readFile(new URL(`../../deploy/${f}`, import.meta.url), "utf8")).replace(/\s+/g, " ");
    assert.ok(t.includes(note), `${f} lacks the privacy note`);
  }
});

test("the note states what the limiter stores and that nothing else is stored or shared", () => {
  for (const w of ["salted hash", "in memory only", "at most one hour", "restarts", "your address itself is not stored", "no cookies", "shares nothing", "Hugging Face"]) assert.ok(note.includes(w), w);
});

test("guard.py hashes the address with a random in-memory salt before the limiter sees it", async () => {
  const g = await readFile(new URL("../../backend/hipparchus/guard.py", import.meta.url), "utf8");
  assert.match(g, /self\._salt = os\.urandom\(16\)/);
  assert.match(g, /hmac\.new\(self\._salt/);
  assert.match(g, /client = self\.client_key\(scope\)/);
});

test("the note says NEOSSat previews are loaded by the browser directly from CADC", () => {
  assert.match(note, /NEOSSat previews, when you list them, are loaded by your browser directly from CADC/);
});

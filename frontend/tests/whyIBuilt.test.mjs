import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("'Why I built this' is the owner's text: empty or at most 40 words", () => {
  const { text } = JSON.parse(readFileSync(new URL("../src/whyIBuilt.json", import.meta.url), "utf8"));
  assert.ok(text.trim().split(/\s+/).filter(Boolean).length <= 40);
});

import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";

// The browser tests find structure (tables, the timeline, the comparison view, the stat block, the epoch card, the pixel canvas,
// the advanced fields) by data-testid, so a restyle that renames a CSS class cannot silently break or hollow out a test.
const STRUCTURE_CLASSES = ["cmp-view", "cmp-table", "slide-box", "pv-canvas", "timeline", "stats", "epoch", "adv", "cx-table"];

test("the browser tests do not find structure by CSS class", () => {
  const dir = new URL("../e2e/", import.meta.url);
  const bad = [];
  for (const f of readdirSync(dir).filter((n) => n.endsWith(".e2e.mjs"))) {
    const text = readFileSync(new URL(f, dir), "utf8");
    for (const cls of STRUCTURE_CLASSES) {
      const re = new RegExp(`(locator|querySelector(All)?|waitForSelector|\\$\\$?)\\((["'\`])[^"'\`]*[.](${cls})(?![\\w-])`, "g");
      for (const m of text.matchAll(re)) bad.push(`${f}: .${cls}`);
    }
  }
  assert.deepEqual(bad, []);
});

test("every data-testid the browser tests use for structure exists in the source", () => {
  const src = readdirSync(new URL("../src/", import.meta.url)).filter((n) => /\.tsx?$/.test(n))
    .map((n) => readFileSync(new URL(`../src/${n}`, import.meta.url), "utf8")).join("\n");
  for (const id of ["cmp-view", "cmp-table", "cmp-refusal", "slide-box", "pv-canvas", "timeline", "run-stats", "epoch-section", "advanced", "pairs-table", "candidate-table"]) {
    assert.ok(src.includes(`data-testid="${id}"`), `data-testid="${id}" is not in the source`);
  }
});

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// Audit 2026-12-16: Aladin sets overscroll-behavior: none on its box. With overflow: hidden the box is a scroll container, so the wheel over the map never reached
// the page. The box must not be a scroll container (overflow: clip) and must let the scroll chain on (checked in a real browser by e2e/aladin_wheel.e2e.mjs).
test("the sky map box lets the page scroll under the pointer", async () => {
  const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");
  const rule = css.split("\n").find((l) => l.startsWith(".aladin {")) ?? "";
  assert.match(rule, /overflow:\s*clip/);
  assert.match(rule, /overscroll-behavior:\s*auto\s*!important/);
  assert.doesNotMatch(rule, /overflow:\s*hidden/);
});

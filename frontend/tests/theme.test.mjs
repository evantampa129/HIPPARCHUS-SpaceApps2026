import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const src = await readFile(new URL("../src/theme.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("only the exact stored values light and dark are trusted; the default is dark", () => {
  assert.equal(m.resolveTheme("light"), "light");
  assert.equal(m.resolveTheme("dark"), "dark");
  for (const x of [null, undefined, "", "Light", "auto", "1", "<script>"]) assert.equal(m.resolveTheme(x), "dark");
});

test("the toggle goes to the other theme and its label says what pressing it does", () => {
  assert.equal(m.otherTheme("dark"), "light");
  assert.equal(m.otherTheme("light"), "dark");
  assert.equal(m.toggleLabel("dark"), "Switch to the light theme");
  assert.equal(m.toggleLabel("light"), "Switch to the dark theme");
});

test("loading and applying survive a browser without storage", () => {
  globalThis.window = { localStorage: { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } } };
  globalThis.document = { documentElement: { dataset: {} } };
  assert.equal(m.loadTheme(), "dark");
  m.applyTheme("light");
  assert.equal(document.documentElement.dataset.theme, "light");
  delete globalThis.window; delete globalThis.document;
});

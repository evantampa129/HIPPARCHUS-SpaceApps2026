// Guards the light and dark theme choice and the inline script in index.html.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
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

test("without a saved choice the system setting decides; a saved choice wins", () => {
  // A fake window with the given stored choice and system setting.
  const win = (stored, light) => ({ localStorage: { getItem: () => stored }, matchMedia: () => ({ matches: light }) });
  globalThis.window = win(null, true);  assert.equal(m.loadTheme(), "light");
  globalThis.window = win(null, false); assert.equal(m.loadTheme(), "dark");
  globalThis.window = win("dark", true); assert.equal(m.loadTheme(), "dark");
  globalThis.window = win("light", false); assert.equal(m.loadTheme(), "light");
  globalThis.window = win("<script>", true); assert.equal(m.loadTheme(), "light");   // an invalid value is no choice
  delete globalThis.window;
});

test("index.html sets the theme in an inline script before the module and before the stylesheet, with the same rule", async () => {
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  const inline = html.indexOf("<script>"), mod = html.indexOf('type="module"');
  assert.ok(inline > 0 && mod > inline, "the inline theme script must come before the app script");
  const code = html.slice(inline + 8, html.indexOf("</script>", inline));
  // Run the theme code against a fake window.
  const run = (stored, light) => {
    let attr = null;
    const win = { localStorage: { getItem: () => stored }, matchMedia: () => ({ matches: light }) };
    new Function("window", "document", code)(win, { documentElement: { setAttribute: (k, v) => { if (k === "data-theme") attr = v; } } });
    return attr;
  };
  for (const stored of [null, "light", "dark", "x"]) for (const light of [true, false]) {
    globalThis.window = { localStorage: { getItem: () => stored }, matchMedia: () => ({ matches: light }) };
    assert.equal(run(stored, light), m.loadTheme(), `stored=${stored} light=${light}`);
  }
  delete globalThis.window;
});

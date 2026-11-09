import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// WCAG 2.x contrast of the CSS colour tokens that carry text and focus indication (the palette is the one of Judge Mode: bg, card, line, accent).
const css = (await readFile(new URL("../src/tokens.css", import.meta.url), "utf8")) + "\n" + (await readFile(new URL("../src/styles.css", import.meta.url), "utf8"));
// The text of the CSS block that starts at the given index.
const block = (start) => css.slice(start, css.indexOf("}", start));
// Map of colour token name to hex value inside a CSS block.
const read = (b) => Object.fromEntries([...b.matchAll(/--([a-z-]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1], m[2]]));
const dark = read(block(css.indexOf(":root {")));                                        // the first :root block is the dark theme
const light = { ...dark, ...read(block(css.indexOf(':root[data-theme="light"]'))) };
const tok = dark;
// Relative luminance of a hex colour, as WCAG defines it.
const lum = (hex) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
// WCAG contrast ratio of two hex colours.
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test("the palette tokens are present", () => {
  for (const k of ["bg", "card", "text", "muted", "accent", "ok", "bad", "warn"]) assert.match(tok[k] ?? "", /^#[0-9a-f]{6}$/i, k);
});

test("body and muted text reach AA (4.5:1) on the page and card backgrounds", () => {
  for (const fg of ["text", "muted", "accent", "ok", "bad", "warn"]) {
    for (const bg of ["bg", "card"]) assert.ok(ratio(tok[fg], tok[bg]) >= 4.5, `${fg} on ${bg}: ${ratio(tok[fg], tok[bg]).toFixed(2)}`);
  }
});

test("the focus outline (warn colour) reaches 3:1 against both backgrounds, and a visible focus rule exists", () => {
  for (const bg of ["bg", "card"]) assert.ok(ratio(tok.warn, tok[bg]) >= 3, `focus on ${bg}`);
  assert.match(css, /:focus-visible\s*\{\s*outline:\s*3px solid var\(--warn\)/);
});

test("the input and button backgrounds keep AA contrast with their text colour, in both themes", () => {
  for (const [name, t] of [["dark", dark], ["light", light]]) {
    for (const bg of ["field", "btn"]) assert.ok(ratio(t.text, t[bg]) >= 4.5, `${name}: text on ${bg}: ${ratio(t.text, t[bg]).toFixed(2)}`);
    assert.ok(ratio(t["btn-hi-text"], t["btn-hi"]) >= 4.5, `${name}: text on the highlighted button: ${ratio(t["btn-hi-text"], t["btn-hi"]).toFixed(2)}`);
    assert.ok(ratio(t.muted, t.field) >= 4.5, `${name}: muted on field`);
  }
});

test("the light theme reaches AA for every text token on the page and card backgrounds, and 3:1 for the focus outline", () => {
  for (const fg of ["text", "muted", "accent", "ok", "bad", "warn"]) {
    for (const bg of ["bg", "card"]) assert.ok(ratio(light[fg], light[bg]) >= 4.5, `light: ${fg} on ${bg}: ${ratio(light[fg], light[bg]).toFixed(2)}`);
  }
  for (const bg of ["bg", "card"]) assert.ok(ratio(light.warn, light[bg]) >= 3, `light focus on ${bg}`);
  assert.ok(ratio(light["heat-na-text"], light["heat-na"]) >= 4.5, "light: text on the not-compared cell");
  assert.ok(ratio(dark["heat-na-text"], dark["heat-na"]) >= 4.5, "dark: text on the not-compared cell");
});

test("the light theme is a different palette and sets color-scheme light", () => {
  assert.notEqual(light.bg, dark.bg);
  assert.match(css, /:root\[data-theme="light"\][^}]*color-scheme: light/);
});

test("the core tokens equal the Judge Mode palette (docs/index.html), so both pages look like one product", async () => {
  const judge = await readFile(new URL("../../docs/index.html", import.meta.url), "utf8");
  const dark = judge.slice(judge.indexOf(":root{"), judge.indexOf("}", judge.indexOf(":root{"))); // the first :root block is the dark theme
  const j = Object.fromEntries([...dark.matchAll(/--([a-z]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1], m[2].toLowerCase()]));
  assert.equal(tok.bg.toLowerCase(), j.bg); assert.equal(tok.card.toLowerCase(), j.card);
  assert.equal(tok.line.toLowerCase(), j.line); assert.equal(tok.accent.toLowerCase(), j.acc);
});

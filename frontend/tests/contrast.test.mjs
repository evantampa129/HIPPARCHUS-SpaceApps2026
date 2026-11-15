import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// WCAG 2.x contrast of the CSS colour tokens that carry text and focus indication (the palette is the one of Judge Mode: bg, card, line, accent).
const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");
const tok = Object.fromEntries([...css.slice(0, css.indexOf("}")).matchAll(/--([a-z]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1], m[2]]));
const lum = (hex) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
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

test("the input and button backgrounds keep AA contrast with the text colour", () => {
  for (const bg of ["#0e1426", "#1d2742", "#1f5f8b"]) assert.ok(ratio(tok.text, bg) >= 4.5, `text on ${bg}: ${ratio(tok.text, bg).toFixed(2)}`);
});

test("the core tokens equal the Judge Mode palette (docs/index.html), so both pages look like one product", async () => {
  const judge = await readFile(new URL("../../docs/index.html", import.meta.url), "utf8");
  const dark = judge.slice(judge.indexOf(":root{"), judge.indexOf("}", judge.indexOf(":root{"))); // the first :root block is the dark theme
  const j = Object.fromEntries([...dark.matchAll(/--([a-z]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1], m[2].toLowerCase()]));
  assert.equal(tok.bg.toLowerCase(), j.bg); assert.equal(tok.card.toLowerCase(), j.card);
  assert.equal(tok.line.toLowerCase(), j.line); assert.equal(tok.accent.toLowerCase(), j.acc);
});

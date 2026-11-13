import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import { test } from "node:test";

// U1 (docs/design/BRAND.md): the brand hierarchy, the logos with their AI label, one chip component, tabular figures.
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");

test("the top bar has the mark, the wordmark and a muted 12 px byline that hides under 480 px", () => {
  assert.match(app, /className="topbar"/);
  assert.match(app, /alt="HIPPARCHUS logo mark \(AI-generated\)"/);
  assert.ok(app.includes("by AETHENOVA"));
  assert.match(css, /\.byline \{[^}]*font-size: 12px/);
  assert.match(css, /@media \(max-width: 479px\) \{ \.byline \{ display: none; \} \}/);
});

test("the footer has the AETHENOVA logo, the credit line and four columns; the full text is kept", () => {
  for (const t of ["Built by team AETHENOVA · NASA Space Apps Challenge 2026", "Both logos are AI-generated. Independent project, not endorsed by NASA."]) assert.ok(app.includes(t), t);
  for (const c of ["Data", "Credits", "Privacy", "Not NASA"]) assert.ok(app.includes(`<section aria-label="${c}">`), c);
  assert.ok(app.includes("FULL_CREDITS") && app.includes("About and credits (full text)"));
});

test("every logo is an original-derived file with the AI label strip, and the web copies are WebP", async () => {
  for (const f of ["hipparchus-logo_ai_192.webp", "aethenova-logo_ai_192.webp", "hipparchus-mark_ai_192.webp", "favicon.png"]) await access(new URL(`../src/assets/${f}`, import.meta.url));
  for (const m of app.matchAll(/<img [^>]*>/g)) assert.match(m[0], /alt=/, m[0]);
  assert.ok(!/AITHENOVA/i.test(app + css), "the older spelling is not used in the UI");
});

test("logos blend on dark and sit in a dark tile in the light theme, never inverted", () => {
  assert.match(css, /\.logo \{ mix-blend-mode: screen; \}/);
  assert.match(css, /:root\[data-theme="light"\] \.logo \{[^}]*background: #000/);
  assert.ok(!/filter:\s*invert/.test(css));
});

test("one chip component carries CHANGED, REFUSED and NOT SIGNIFICANT as text, with token colours", () => {
  for (const t of ['text: "CHANGED"', 'text: "REFUSED"', 'text: "NOT SIGNIFICANT"']) assert.ok(app.includes(t), t);
  assert.match(css, /\.chip-changed \{ color: var\(--warn\); \}/);
  assert.match(css, /\.chip-refused \{ color: var\(--bad\); \}/);
});

test("figures use JetBrains Mono with tabular numbers", () => {
  assert.match(css, /font-family: var\(--font-mono\); font-variant-numeric: tabular-nums/);
});

import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import { test } from "node:test";

// U1 (docs/design/BRAND.md): the brand hierarchy, the logos with their AI label, one chip component, tabular figures.
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const chip = await readFile(new URL("../src/Chip.tsx", import.meta.url), "utf8");   // D1: the chip component moved out of App.tsx
const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");

test("the top bar has the mark, the wordmark and a muted 12 px byline that hides under 480 px", () => {
  assert.match(app, /className="topbar"/);
  assert.match(app, /alt="HIPPARCHUS logo mark \(AI-generated\)"/);
  assert.ok(app.includes("by AETHENOVA"));
  assert.match(css, /\.byline \{[^}]*font-size: 12px/);
  assert.match(css, /@media \(max-width: 479px\) \{ \.byline \{ display: none; \} \}/);
});

test("U2: the footer is two lines: disclaimers, and a privacy summary with the full text under it; the full text is kept", async () => {
  const whole = app.slice(app.indexOf('<footer className={embed'), app.indexOf("</footer>"));
  const footer = whole.slice(whole.indexOf("        ) : ("));   // the normal footer; the text-only embed layout keeps its own one-line footer
  for (const t of ["Team AETHENOVA · NASA Space Apps Challenge 2026. Independent student project, not endorsed by NASA.", "Its measurements are experimental: a flag or a significance is not a discovery.", "Simulated values are labelled SIMULATED."]) assert.ok(footer.includes(t), t);
  assert.ok(!/uncalibrated/i.test(footer), "the footer must not say uncalibrated");
  assert.ok(footer.includes("PRIVACY_SUMMARY") && footer.includes("<summary>Privacy</summary>") && footer.includes("{PRIVACY_NOTE}"));
  assert.ok(!footer.includes("How it was built"), "owner 2026-12-08: the footer has no how-it-was-built link");
  assert.ok(!/AI tools helped|dark red/.test(footer), "the AI-tools and flagged-pixel sentences are no longer in the footer");
  const readme = await readFile(new URL("../../README.md", import.meta.url), "utf8");
  const sec = readme.slice(readme.indexOf("## How it was built"), readme.indexOf("## Data, credits and AI use"));
  for (const t of ["AI-generated", "CSS and SVG", "AETHENOVA banner", "video edit, code, method review and writing", "did not validate the science", "dark red", "grey on difference maps"]) assert.ok(sec.includes(t), t);
  assert.ok(!app.includes("#how-it-was-built"));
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
  for (const t of ['text: "CHANGED"', 'text: "REFUSED"', 'text: "NOT SIGNIFICANT"']) assert.ok(chip.includes(t), t);
  assert.match(css, /\.chip-changed \{ color: var\(--warn\); \}/);
  assert.match(css, /\.chip-refused \{ color: var\(--bad\); \}/);
});

test("figures use JetBrains Mono with tabular numbers", () => {
  assert.match(css, /font-family: var\(--font-mono\); font-variant-numeric: tabular-nums/);
});

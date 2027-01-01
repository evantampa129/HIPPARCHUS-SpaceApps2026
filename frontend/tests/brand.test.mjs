import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import { test } from "node:test";
import { NO_DETAILS, readmeAndDetails } from "./publicDocs.mjs";

// U1 (docs/design/BRAND.md): the brand hierarchy, the logos with their AI label, one chip component, tabular figures.
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const chip = await readFile(new URL("../src/Chip.tsx", import.meta.url), "utf8");   // D1: the chip component moved out of App.tsx
const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");

test("the top bar has the mark, the wordmark and a muted byline that stays under 480 px (smaller)", () => {
  assert.match(app, /className="topbar"/);
// The symbol carries a visible AI-generated watermark.
  assert.match(app, /<Logo kind="mark" alt=""/);
  assert.match(app, /<Logo kind="wordmark" alt="HIPPARCHUS" \/>/);
  assert.match(app, /<Logo kind="aethenova" alt="by AETHENOVA" \/>/);
  assert.match(css, /\.logo-aethenova \{ height: 11px; opacity: \.7; \}/);   // smaller and dimmer than HIPPARCHUS
  // RULE CHANGE (owner): the byline no longer hides under 480 px; the whole lockup stays and gets smaller
  assert.doesNotMatch(css, /\.by-wrap \{ display: none; \}/);
  assert.match(css, /@media \(max-width: 479px\) \{ \.brand-home \{ gap: 8px; \}/);
  assert.match(css, /\.brand-home \.logo-aethenova \{ height: 8px; \}/);
});

test("U2: the footer is two lines: disclaimers, and one short privacy line with a link to the full text; the full text is kept", async () => {
  const whole = app.slice(app.indexOf('<footer className={embed'), app.indexOf("</footer>"));
  const footer = whole.slice(whole.indexOf("        ) : ("));   // the normal footer; the text-only embed layout keeps its own one-line footer
  for (const t of ["Team AETHENOVA · NASA Space Apps Challenge 2026. Independent student project, not endorsed by NASA.", "Its measurements are experimental: a flag or a significance is not a discovery.", "Simulated values are labelled SIMULATED."]) assert.ok(footer.includes(t), t);
  assert.ok(!/uncalibrated/i.test(footer), "the footer must not say uncalibrated");
  // RULE CHANGE (owner): the footer keeps one short privacy line and a "Privacy" link; the full text is on its own page (#privacy), not repeated here.
  assert.ok(footer.includes("No cookies, no accounts, no analytics.") && footer.includes('data-testid="foot-privacy-link"') && !footer.includes("{PRIVACY_NOTE}") && !footer.includes("<details"));
  assert.ok(app.includes("{PRIVACY_NOTE}") && app.includes('data-testid="privacy-page"'), "the full privacy text is kept, on the privacy page");
  assert.ok(!footer.includes("How it was built"), "owner 2026-12-08: the footer has no how-it-was-built link");
  assert.ok(!/AI tools helped|dark red/.test(footer), "the AI-tools and flagged-pixel sentences are no longer in the footer");
  // The "How it was built" text is in docs/details.html; it is checked only when that file is there.
  if (!NO_DETAILS) {
    const readme = await readmeAndDetails();
    const sec = readme.slice(readme.indexOf("## How it was built"), readme.indexOf("## Data, credits and AI use", readme.indexOf("## How it was built")));
    for (const t of ["AI-generated", "CSS and SVG", "AETHENOVA banner", "video edit, code, method review and writing", "did not validate the science", "dark red", "grey on difference maps"]) assert.ok(sec.includes(t), t);
  }
  assert.ok(!app.includes("#how-it-was-built"));
});

test("the symbol is a cut-out WebP of the original artwork in a light and a dark variant; the wordmarks are typeset SVG text", async () => {
  // RULE CHANGE (owner): the wordmarks are typeset SVG text (Jost), no longer the AI-generated WebP images; only the symbol is an AI image.
  for (const v of ["light", "dark"]) await access(new URL(`../src/assets/logos/hipparchus_mark_${v}.webp`, import.meta.url));
  const logos = await readFile(new URL("../src/Logos.tsx", import.meta.url), "utf8");
  assert.match(logos, /<text [^>]*fontFamily="Jost/);
  assert.ok(!/wordmark_(light|dark)\.webp|aethenova_name_(light|dark)\.webp/.test(logos), "the wordmarks must not use the AI images");
  await access(new URL("../src/assets/favicon.png", import.meta.url));
  for (const m of app.matchAll(/<img [^>]*>/g)) assert.match(m[0], /alt=/, m[0]);
  assert.ok(!/AITHENOVA/i.test(app + css), "the older spelling is not used in the UI");
});

test("logos sit directly on the page (no tile, no blend), the dark theme shows the light files and the light theme the dark files, never inverted", () => {
  // Cut-out logos and one footer disclosure.
  assert.ok(!/mix-blend-mode/.test(css) && !/\.logo[^{]*\{[^}]*background/.test(css));
  assert.match(css, /\.logo\.on-light \{ display: none; \}/);
  assert.match(css, /:root\[data-theme="light"\] \.logo\.on-light \{ display: block; \}/);
  assert.match(css, /:root\[data-theme="light"\] \.logo\.on-dark \{ display: none; \}/);
  assert.ok(!/filter:\s*invert/.test(css));
});

test("one chip component carries Changed, Likely changed, We can't tell and No clear change as text, with token colours", () => {
  // RULE CHANGE (owner): one verdict label set, shared by the cards, the headings and the badges, each with an icon.
  for (const t of ['text: "Changed"', 'text: "Likely changed"', 'text: "We can\'t tell"', 'text: "No clear change"']) assert.ok(chip.includes(t), t);
  assert.match(css, /\.chip-changed \{ color: var\(--warn\); \}/);
  assert.match(css, /\.chip-refused \{ color: var\(--bad\); \}/);
});

test("figures use JetBrains Mono with tabular numbers", () => {
  assert.match(css, /font-family: var\(--font-mono\); font-variant-numeric: tabular-nums/);
});

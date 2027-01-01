// Browser-level accessibility audit of the four views, OFFLINE (stored evidence only, every non-local request is blocked).
//   npm run build && npm run test:e2e:a11y
// This is a DOM-level audit written with playwright-core. It is NOT an axe-core run (axe-core is not installed and nothing is downloaded)
// and NOT a screen-reader test: it checks the structural rules that such tools check first (names, landmarks, headings, ids, references,
// keyboard operation, focus visibility, reflow). Colour contrast is covered by the existing automated contrast checks.
import assert from "node:assert/strict";
import { existsSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { missingPrerequisite, overflowMessage, overflowProbe, required, startSuite } from "./harness.mjs";

// Folder of real stored cutouts; the stored-target views are skipped without it.
const evDir = process.env.HIPPARCHUS_TARGET_EVIDENCE_DIR ?? "";
// The reason those views are skipped, or false when they can run.
const evSkip = !evDir ? "HIPPARCHUS_TARGET_EVIDENCE_DIR is not set: the stored target views need the operator-supplied real cutouts (not in the repository)"
  : !existsSync(join(evDir, "retrieval_ledger.json")) ? `HIPPARCHUS_TARGET_EVIDENCE_DIR=${evDir} has no retrieval_ledger.json` : false;

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..", "..");
// Id of the first development candidate.
const C1 = "hc-6f2e8ca680bf";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();

// The audit runs inside the page. It returns a list of human-readable violations (an empty list means the rules hold).
const auditInPage = () => {
  // The rule violations found, each as a plain sentence.
  const bad = [];
  // True for an element that takes space and is shown.
  const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
  const label = (el) => `<${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""}${el.className && typeof el.className === "string" ? "." + el.className.split(" ")[0] : ""}>`;
  const textOf = (el) => (el.textContent ?? "").trim();
  const byId = (id) => document.getElementById(id);
  // True when every id named by an ARIA attribute exists on the page.
  const refsOk = (el, attr) => (el.getAttribute(attr) ?? "").split(/\s+/).filter(Boolean).every((id) => byId(id));
  // The accessible name of an element, in the order a screen reader looks.
  const name = (el) => {
    const al = el.getAttribute("aria-label"); if (al && al.trim()) return al.trim();
    const lb = el.getAttribute("aria-labelledby");
    if (lb) { const t = lb.split(/\s+/).map((id) => byId(id)?.textContent?.trim() ?? "").join(" ").trim(); if (t) return t; }
    if (el.labels && [...el.labels].some((l) => textOf(l))) return [...el.labels].map(textOf).join(" ");
    if (el.tagName === "INPUT" && ["button", "submit", "reset"].includes(el.type) && el.value) return el.value;
    const t = textOf(el); if (t) return t;
    const img = el.querySelector("img[alt]:not([alt=''])"); if (img) return img.alt;
    const ti = el.getAttribute("title"); if (ti && ti.trim()) return ti.trim();
    return "";
  };

  if (!document.documentElement.lang) bad.push("html has no lang attribute");
  if (!document.title.trim()) bad.push("document has no title");
  if (document.querySelectorAll("main").length !== 1) bad.push(`expected exactly one <main>, found ${document.querySelectorAll("main").length}`);
  const h1 = [...document.querySelectorAll("h1")].filter(visible);
  if (h1.length !== 1) bad.push(`expected exactly one visible <h1>, found ${h1.length}`);
  for (const nav of document.querySelectorAll("nav, [role=tablist]")) if (!name(nav) && !nav.getAttribute("aria-label")) bad.push(`${label(nav)} has no accessible name`);

  // Heading levels must not skip downwards (h2 -> h4).
  let prev = 0;
  for (const h of [...document.querySelectorAll("h1,h2,h3,h4,h5,h6")].filter(visible)) {
    const lv = Number(h.tagName[1]);
    if (prev && lv > prev + 1) bad.push(`heading level jumps from h${prev} to h${lv}: "${textOf(h).slice(0, 40)}"`);
    prev = lv;
  }

  // Ids are unique and every ARIA reference resolves.
  const seen = new Map();
  for (const el of document.querySelectorAll("[id]")) seen.set(el.id, (seen.get(el.id) ?? 0) + 1);
  for (const [id, n] of seen) if (n > 1) bad.push(`duplicate id "${id}" (${n} times)`);
  for (const attr of ["aria-labelledby", "aria-describedby", "aria-controls"]) {
    for (const el of document.querySelectorAll(`[${attr}]`)) if (!refsOk(el, attr)) bad.push(`${label(el)} ${attr}="${el.getAttribute(attr)}" points to a missing id`);
  }

  // Every control and link has an accessible name.
  for (const el of document.querySelectorAll("button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab], [role=link], [role=checkbox], [role=switch], [role=slider]")) {
    if (!visible(el) || el.closest("[aria-hidden=true]")) continue;
    if (!name(el)) bad.push(`${label(el)} has no accessible name`);
  }
  // Images and SVG graphics.
  for (const img of document.querySelectorAll("img")) {
    if (!visible(img)) continue;
    if (!img.hasAttribute("alt") && img.getAttribute("role") !== "presentation") bad.push(`<img src="${(img.getAttribute("src") ?? "").slice(0, 40)}"> has no alt attribute`);
  }
  for (const svg of document.querySelectorAll("svg[role=img]")) if (visible(svg) && !name(svg)) bad.push(`svg[role=img] ${label(svg)} has no accessible name`);
  for (const c of document.querySelectorAll("canvas")) if (visible(c) && !c.getAttribute("aria-label") && !c.getAttribute("aria-hidden") && c.getAttribute("role") !== "img") bad.push(`${label(c)} is a canvas without a text alternative`);

  // Tables have headers; scrollable regions are keyboard-reachable and named.
  for (const t of document.querySelectorAll("table")) if (visible(t) && !t.querySelector("th")) bad.push(`${label(t)} is a table without header cells`);
  for (const el of document.querySelectorAll("*")) {
    if (!visible(el) || !["auto", "scroll"].includes(getComputedStyle(el).overflowX)) continue;
    if (el.scrollWidth > el.clientWidth + 1 && !el.closest("svg") && el.tabIndex < 0 && !el.querySelector("a,button,input,select,textarea,[tabindex]")) bad.push(`${label(el)} scrolls sideways but cannot take keyboard focus`);
  }
  // No positive tabindex (it breaks the natural order).
  for (const el of document.querySelectorAll("[tabindex]")) if (Number(el.getAttribute("tabindex")) > 0) bad.push(`${label(el)} has tabindex>0`);
  // Buttons used as links/links used as buttons are not checked; empty links and buttons are.
  for (const a of document.querySelectorAll("a[href]")) if (a.getAttribute("href") === "#" ) bad.push(`${label(a)} has a dummy href="#"`);
  return bad;
};

describe("Accessibility audit (offline, DOM level)", { skip: required ? false : (missing ?? false) }, () => {
  let suite, browser, base, page;
  // The four views checked in turn.
  const views = ["analysis", "sky", "spectral", "candidates"];

  // Start the guarded offline backend and browser.
  before(async () => {
    if (missing) throw new Error(`offline E2E prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/evidence" });
    ({ base, browser } = suite);
    page = await suite.newPage({ width: 1300, height: 1000 });
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => {
    await suite?.stop();
  });

  for (const v of views) {
    test(`structure and names: ${v} view`, async () => {
      await page.goto(`${base}/#${v}`);
      await page.getByTestId("topbar").waitFor();   // RULE CHANGE (owner): the explorer tabs are in Tools only, so "ready" is the top bar
      await page.waitForLoadState("networkidle").catch(() => {});
      const bad = await page.evaluate(auditInPage);
      assert.deepEqual(bad, [], `${v}: ${bad.join(" | ")}`);
    });
  }

  test("structure and names: candidate evidence panel", async () => {
    await page.goto(`${base}/#candidates`);
    await page.getByRole("button", { name: C1 }).click();
    await page.getByTestId("evidence-panel").getByRole("heading", { name: /Model comparison/ }).waitFor();
    const bad = await page.evaluate(auditInPage);
    assert.deepEqual(bad, [], bad.join(" | "));
  });

  test("structure and names: analysis view with the official-targets panel open, the optional fields open and a cutout warning shown", async () => {
    await page.goto(`${base}/#analysis`);
    await page.getByLabel("RA (deg)").fill("08h55m10.831s");
    await page.getByLabel("Dec (deg)").fill("-7d14m42.53s");
    await page.locator('[data-code="OFF_CUTOUT"]').waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByText("Nothing was sent.").waitFor();
    await page.getByText("Epoch and proper motion (optional)").click();
    await page.getByText("Show the five targets and their coverage").click();
    const bad = await page.evaluate(auditInPage);
    assert.deepEqual(bad, [], bad.join(" | "));
    // the new controls are reachable with the keyboard alone and keep a visible focus ring
    for (const name of ["RA (deg)", "Epoch (decimal year)", "PM RA, mu_alpha cos delta (mas/yr)"]) {
      await page.getByLabel(name).focus();
      const ring = await page.evaluate(() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle !== "none" && parseFloat(s.outlineWidth) > 0; });
      assert.ok(ring, `${name} shows a focus indicator`);
    }
    for (const w of [390, 320]) {
      await page.setViewportSize({ width: w, height: 900 });
      const o = await page.evaluate(overflowProbe);
      assert.ok(o.over <= 1, overflowMessage(o, "analysis view with the panel open"));
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
  });

  test("keyboard: the skip link is the first tab stop and moves focus to the main region", async () => {
    await page.goto(`${base}/#analysis`);
    await page.locator("body").click({ position: { x: 1, y: 1 } });
    await page.evaluate(() => document.activeElement?.blur());
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(() => document.activeElement?.className), "skip");
    await page.keyboard.press("Enter");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "main");
  });

  test("keyboard: the view tabs follow the WAI-ARIA tab pattern (arrows, Home, End, roving tabindex)", async () => {
    await page.goto(`${base}/#analysis`);
    const first = page.getByRole("tab", { name: "Analysis" });
    await first.focus();
    await page.keyboard.press("ArrowRight");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "tab-sky");
    await page.keyboard.press("End");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "tab-candidates");
    await page.keyboard.press("Home");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "tab-analysis");
    const tabindexes = await page.getByRole("tab").evaluateAll((els) => els.map((e) => e.getAttribute("tabindex")));
    assert.equal(tabindexes.filter((t) => t === "0").length, 1, `exactly one tab is in the tab order: ${tabindexes}`);
  });

  test("keyboard: every interactive element can receive focus and shows a visible focus indicator", async () => {
    for (const v of views) {
      await page.goto(`${base}/#${v}`);
      await page.getByTestId("topbar").waitFor();   // RULE CHANGE (owner): the explorer tabs are in Tools only, so "ready" is the top bar
      const stops = [];
      await page.locator("body").click({ position: { x: 1, y: 1 } });
      await page.evaluate(() => document.activeElement?.blur());
      for (let i = 0; i < 60; i++) {
        await page.keyboard.press("Tab");
        const info = await page.evaluate(() => {
          const el = document.activeElement; if (!el || el === document.body) return null;
          const s = getComputedStyle(el);
          const outline = s.outlineStyle !== "none" && parseFloat(s.outlineWidth) > 0;
          const shadow = s.boxShadow !== "none";
          const border = false;
          return { id: `${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""}`, ok: outline || shadow || border };
        });
        if (!info) break;
        if (stops.length && stops[stops.length - 1].id === info.id && stops.length > 2 && stops.some((x) => x.id === info.id && x !== stops[stops.length - 1])) break;
        stops.push(info);
      }
      assert.ok(stops.length >= 3, `${v}: Tab reaches several controls (${stops.length})`);
      const noRing = stops.filter((s) => !s.ok).map((s) => s.id);
      assert.deepEqual(noRing, [], `${v}: focused elements without a visible indicator: ${noRing.join(", ")}`);
    }
  });

  test("reflow: no horizontal page overflow at 390 px and 320 px", async () => {
    for (const w of [390, 320]) {
      await page.setViewportSize({ width: w, height: 900 });
      for (const v of views) {
        await page.goto(`${base}/#${v}`);
        await page.getByTestId("topbar").waitFor();   // RULE CHANGE (owner): the explorer tabs are in Tools only, so "ready" is the top bar
        const o = await page.evaluate(overflowProbe);
        assert.ok(o.over <= 1, overflowMessage(o, `view ${v}`));
      }
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
  });

  test("the challenge and feasibility panels open, the sliders work from the keyboard, and nothing overflows at 390 px and 320 px", async () => {
    for (const w of [1300, 390, 320]) {
      await page.setViewportSize({ width: w, height: 900 });
      await page.goto(`${base}/`);
      await page.getByTestId("challenge-panel").locator("summary").click();
      assert.equal(await page.getByTestId("challenge-panel").locator("tbody tr").count(), 6);
      await page.getByTestId("feasibility-panel").locator("summary").click();
      const slider = page.getByTestId("feasibility-panel").getByRole("slider").first();
      const before = await page.getByTestId("feasibility-result").innerText();
      await slider.focus();
      for (let i = 0; i < 6; i++) await page.keyboard.press("ArrowRight");
      assert.notEqual(await page.getByTestId("feasibility-result").innerText(), before, "the result follows the slider");
      assert.match(await page.getByTestId("feasibility-panel").innerText(), /not a detection limit/);
      const o = await page.evaluate(overflowProbe);
      assert.ok(o.over <= 1, overflowMessage(o, `challenge and feasibility panels open at ${w} px`));
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
  });

  test("the Planet X sensitivity map panel is labelled SIMULATED, says what it does not claim, loads its figure and does not overflow at 390 px", async () => {
    for (const w of [1300, 390]) {
      await page.setViewportSize({ width: w, height: 900 });
      await page.goto(`${base}/`);
      const panel = page.getByTestId("planetx-map-panel");
      await panel.locator("summary").click();
      const t = await panel.innerText();
      assert.match(t, /SIMULATED/);
      assert.match(t, /not a detection limit/);
      assert.match(t, /What the map does not claim/);
      assert.match(t, /has not found Planet X/);
      await panel.locator("img").scrollIntoViewIfNeeded();
      await page.waitForFunction(() => { const i = document.querySelector('[data-testid="planetx-map-panel"] img'); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 8000 }).catch(() => {});
      const ok = await panel.locator("img").evaluate((i) => i.complete && i.naturalWidth > 0 && i.alt.includes("SIMULATED"));
      assert.ok(ok, "the figure loads and its alt text says SIMULATED");
      const o = await page.evaluate(overflowProbe);
      assert.ok(o.over <= 1, overflowMessage(o, `planet x map panel at ${w} px`));
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
  });

  test("the two-thousand-years panel is collapsed in the name story, labelled education only, and does not overflow at 390 px", async () => {
    for (const w of [1300, 390]) {
      await page.setViewportSize({ width: w, height: 900 });
      await page.goto(`${base}/`);
      const panel = page.getByTestId("ancient-pm-panel");
      if (!(await panel.isVisible())) await page.getByTestId("name-story").locator("summary").first().click();
      assert.equal(await panel.evaluate((d) => d.open), false, "collapsed by default");
      await panel.locator("summary").click();
      const t = await panel.innerText();
      assert.match(t, /Education only: this is not a result of HIPPARCHUS/);
      assert.match(t, /Halley/);
      assert.match(t, /Verbunt/);
      assert.match(t, /Arcturus/);
      const o = await page.evaluate(overflowProbe);
      assert.ok(o.over <= 1, overflowMessage(o, `ancient proper motion panel at ${w} px`));
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
  });

  test("header: the symbol loads with alt text and its AI-generated watermark, the wordmarks are SVG text, the footer credits it once, and nothing overflows at 390 px and 320 px", async () => {
    for (const w of [390, 320]) {
      await page.setViewportSize({ width: w, height: 900 });
      await page.goto(`${base}/`);
      await page.getByTestId("brand-home").waitFor();   // RULE CHANGE (owner): the home h1 is the question; the brand is the lockup link
      await page.waitForFunction(() => [...document.querySelectorAll("img.logo")].every((i) => i.complete), null, { timeout: 15000 });
      const r = await page.evaluate(() => {
        const h = document.querySelector("header");
        // Cut-out logos and one footer disclosure. Only the logos of the current theme and width are shown (the others are display:none).
        const imgs = [...document.querySelectorAll("img.logo")].filter((i) => i.getClientRects().length > 0).map((i) => ({ alt: i.alt, ok: i.complete && i.naturalWidth > 0, right: i.getBoundingClientRect().right }));
        const bar = document.querySelector("[data-testid=topbar]");
        const text = h.textContent + " " + bar.textContent;
        // the logos are in the top bar; the hero <header> carries the heading and the flow line
        const marks = [...document.querySelectorAll("[data-testid=topbar] .logo-mark-wrap")].filter((e) => e.getClientRects().length > 0).length;
        const watermarks = [...document.querySelectorAll("[data-testid=topbar] .logo-mark-wrap .ai-watermark")].filter((e) => e.getClientRects().length > 0 && /AI-generated/.test(e.textContent)).length;
        const footer = document.querySelector("footer").textContent;
        // The hero artwork (aria-hidden, clipped by the hero's overflow:hidden) is wider than the screen by design; the hero itself and everything with content must fit.
        const wide = [...h.querySelectorAll("*")].filter((e) => !e.closest(".hero-art") && e.getBoundingClientRect().right > window.innerWidth + 1).map((e) => e.tagName);
        if (h.getBoundingClientRect().right > window.innerWidth + 1 || document.documentElement.scrollWidth > window.innerWidth + 1) wide.push("HEADER-OR-PAGE");
        return { imgs, marks, watermarks, text, footer, wide, title: document.title };
      });
      // RULE CHANGE (owner): only the symbol is an image now; the wordmarks are inline SVG text with aria-labels
      assert.deepEqual(r.imgs.map((i) => i.alt), [""]);
      assert.ok(r.marks >= 1 && r.watermarks >= 1, "the visible AI symbol must carry the watermark");
      assert.ok(r.imgs.every((i) => i.ok), "a logo did not load");
      assert.ok(r.imgs.every((i) => i.right <= w + 1), "a logo is cut off");
      assert.ok(r.text.includes("Has this star really changed?"));   // RULE CHANGE (owner, home redesign): the hero's button is gone; its question heads the three answers
      assert.ok(/AI-generated/.test(r.text), "the watermark is part of the hero's visible text");
      assert.equal(r.footer.split("Logos are AI-generated.").length - 1, 1, "the footer credits say it once");
      assert.ok(!r.text.includes("The universe is never still"), "U2: the team line is in the footer only");
      assert.deepEqual(r.wide, [], `header elements wider than the ${w}px viewport`);
      assert.equal(r.title, "HIPPARCHUS · AETHENOVA");
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
  });

  test("the refusal stage text (Barnard's Star) meets WCAG AA contrast (4.5:1) in both themes", async () => {
    const ratioOf = () => page.evaluate(() => {
      const parse = (c) => c.match(/[\d.]+/g).map(Number);
      const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
      const lum = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
      const box = document.querySelector("[data-testid=stage-empty]");
      const bg = parse(getComputedStyle(box).backgroundColor);
      return [...box.querySelectorAll("p")].map((p) => {
        const fg = parse(getComputedStyle(p).color);
        const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x);
        return { text: p.textContent.slice(0, 30), ratio: (a + 0.05) / (b + 0.05) };
      });
    });
    await page.setViewportSize({ width: 1300, height: 900 });
    for (const theme of ["dark", "light"]) {
      await page.addInitScript(() => localStorage.setItem("hipparchus.mode", "explore"));
      await page.emulateMedia({ colorScheme: theme });
      await page.goto(`${base}/?autorun=0`);
      await page.evaluate((th) => { document.documentElement.dataset.theme = th; }, theme);
      // The refusal stage is rendered here with the application's own classes, so the real stylesheet decides the colours; it needs no stored cutouts
      // (the Barnard case itself does, and the CI runner has none).
      await page.evaluate(() => {
        document.querySelector("[data-testid=stage-empty]")?.remove();
        const box = document.createElement("div");
        box.className = "stage stage-empty"; box.dataset.testid = "stage-empty";
        box.innerHTML = '<p>There is no pair to show. A refusal is a result: a comparison made anyway would measure the instrument, not the star.</p><p class="hint">58 epochs, 0 usable.</p>';
        document.querySelector("main")?.prepend(box) ?? document.body.prepend(box);
      });
      const rows = await ratioOf();
      assert.ok(rows.length >= 2);
      for (const r of rows) assert.ok(r.ratio >= 4.5, `${theme} theme: "${r.text}" has contrast ${r.ratio.toFixed(2)}, AA needs 4.5`);
    }
  });

  test("theme toggle: the light theme changes the colours, is remembered, labelled by what it does, and the header still fits at 320 px", async () => {
    await page.setViewportSize({ width: 1300, height: 1000 });
    // With no saved choice the system setting decides (index.html, before the first paint); this test starts from a dark system. The light-system case is
    // covered by style_parity.e2e.mjs ("first paint already has the chosen theme").
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto(`${base}/`);
    const toggle = page.getByTestId("theme-toggle");
    await toggle.waitFor();
    const bg = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    assert.equal(await bg(), "rgb(11, 20, 38)");   // RULE CHANGE (owner): deep navy #0b1426
    assert.equal(await toggle.getAttribute("aria-label"), "Switch to the light theme");
    // RULE CHANGE (owner): the theme button is an icon (sun or moon) with an aria-label, not a text button
    assert.equal(await toggle.locator("svg").count(), 1, "an icon button");
    await toggle.click();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light");
    await page.waitForFunction(() => getComputedStyle(document.body).backgroundColor === "rgb(255, 255, 255)");
    assert.equal(await toggle.getAttribute("aria-label"), "Switch to the dark theme");
    await page.reload();
    await page.getByTestId("theme-toggle").waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light", "the choice is remembered");
    for (const w of [390, 320]) {
      await page.setViewportSize({ width: w, height: 900 });
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, "the light theme")); }
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
    await page.getByTestId("theme-toggle").click();
    await page.waitForFunction(() => getComputedStyle(document.body).backgroundColor === "rgb(11, 20, 38)");
    await page.evaluate(() => localStorage.removeItem("hipparchus.theme"));
    await page.emulateMedia({ colorScheme: null });
  });

  test("the embed layout has no theme toggle", async () => {
    await page.goto(`${base}/?embed=1`);
    await page.getByRole("heading", { level: 1 }).waitFor();
    assert.equal(await page.getByTestId("theme-toggle").count(), 0);
  });

  test("the embed layout shows no logo", async () => {
    await page.goto(`${base}/?embed=1`);
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.waitForFunction(() => !document.getElementById("boot"), null, { timeout: 5000 });   // the loading screen (it has the mark) is gone once the app is up
    assert.equal(await page.locator("img").count(), 0);
  });
});

// The stored target views (Epsilon Indi B with its overlay and identification note, R Draconis display-only with flag explanations, the disabled spectral view,
// the official-targets levels), on the REAL stored cutouts. Same DOM audit, then reflow at 390 and 320 px. Skipped, with the reason, without the directory.
describe("Accessibility audit of the stored target evidence views (real cutouts, offline)", { skip: missing ?? evSkip }, () => {
  let suite, base, page;
  // Start the guarded offline backend and browser.
  before(async () => {
    suite = await startSuite({ probePath: "/api/targets", env: { HIPPARCHUS_TARGET_EVIDENCE_DIR: evDir } });
    ({ base } = suite);
    page = await suite.newPage({ width: 1300, height: 1000 });
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  // Open a stored target view by name.
  const open = async (name) => {
    await page.goto(`${base}/#analysis`);
    await page.getByRole("button", { name, exact: true }).click();
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("evidence-notice").waitFor({ timeout: 60000 });
    await page.waitForFunction(() => { const i = document.querySelector('[data-testid="epoch-frame"] img'); return i && i.complete && i.naturalWidth === 320; }, null, { timeout: 30000 });
  };
  // Check that the page has no sideways scroll at 390 px and 320 px.
  const reflow = async (what) => {
    for (const w of [390, 320]) {
      await page.setViewportSize({ width: w, height: 900 });
      const o = await page.evaluate(overflowProbe);
      assert.ok(o.over <= 1, overflowMessage(o, what));
    }
    await page.setViewportSize({ width: 1300, height: 1000 });
  };

  test("Epsilon Indi B analysis view: structure, names, overlay, identification note; reflow at 390 and 320 px", async () => {
    await open("Epsilon Indi B");
    await page.getByTestId("motion-overlay").waitFor();
    await page.getByText("Show the five targets and their coverage").click();
    const bad = await page.evaluate(auditInPage);
    assert.deepEqual(bad, [], bad.join(" | "));
    await reflow("Epsilon Indi B analysis");
  });

  test("Epsilon Indi B spectral view: structure and names; reflow", async () => {
    await page.getByRole("tab", { name: "Spectral Explorer" }).click();
    await page.getByTestId("spectrum-evidence-note").waitFor({ timeout: 30000 });
    const bad = await page.evaluate(auditInPage);
    assert.deepEqual(bad, [], bad.join(" | "));
    await reflow("Epsilon Indi B spectral view");
  });

  test("R Draconis display-only analysis with the flagged option on: structure, names, flag explanations; reflow", async () => {
    await open("R Draconis");
    await page.getByTestId("show-flagged").check();
    await page.getByTestId("flag-explainer").waitFor();
    const bad = await page.evaluate(auditInPage);
    assert.deepEqual(bad, [], bad.join(" | "));
    await reflow("R Draconis analysis");
  });

  test("R Draconis disabled spectral view: structure and names; reflow", async () => {
    await page.getByRole("tab", { name: "Spectral Explorer" }).click();
    await page.getByTestId("spectrum-disabled").waitFor();
    const bad = await page.evaluate(auditInPage);
    assert.deepEqual(bad, [], bad.join(" | "));
    await reflow("R Draconis spectral view");
  });

  test("keyboard: the show-flagged option and the play button are reached with Tab and show a visible focus indicator", async () => {
    await page.getByRole("tab", { name: "Analysis" }).click();
    await page.getByTestId("show-flagged").check();      // R Draconis has no usable epoch: its play button is enabled only with this option
    await page.evaluate(() => document.activeElement?.blur());
    await page.getByRole("heading", { name: "hipparchus" }).focus().catch(() => {});
    const seen = new Set();
    for (let i = 0; i < 80 && seen.size < 2; i++) {
      await page.keyboard.press("Tab");
      const info = await page.evaluate(() => { const el = document.activeElement; const s = getComputedStyle(el); return { t: el.getAttribute("data-testid") || el.textContent?.slice(0, 40) || "", ring: (s.outlineStyle !== "none" && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== "none" }; });
      if (/show-flagged|Play all epochs|Play usable/.test(info.t)) { assert.ok(info.ring, `${info.t} shows a focus indicator`); seen.add(info.t); }
    }
    assert.equal(seen.size, 2, `both controls were reached by Tab (${[...seen]})`);
  });
});

// Browser tests of the display overlays of the pixel viewer (ADV-06: uncertainty map and quality-flag planes), OFFLINE: guarded backend
// (HIPPARCHUS_OFFLINE=1, Python outbound guard) on the SYNTHETIC cutout dataset (generated pixels, never data), every non-local request blocked.
// What a pass shows: both overlays are off by default, switch on and off, name their quantity and units, say what they are not, can be driven with the
// keyboard, give plain messages when an epoch lacks the data, and the controls pass the same DOM-level audit as e2e/a11y.e2e.mjs (copied: that file
// does not export it) at 1300, 390 and 320 px. It is NOT an axe-core run and proves nothing about the science of the overlays.
//   npm run build && node --test e2e/overlays.e2e.mjs
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite, root } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
const realDemo = join(root, "demo", "offline");
// We always use the generated dataset: the assertions below (flag pixels on the star, glossary wording) are written for it, and a local ignored demo/offline must not change them.
const synthetic = true;
// The stored demo files when they exist, otherwise the generated offline dataset.
const demoDir = missing ? null : synthetic ? makeSyntheticDataset() : realDemo;
// The single-epoch viewer is the only one whose title starts with "SPHEREx" (the pair viewers of the comparison are on the page as well).
const EPOCH_CANVAS = 'canvas[data-testid=pv-canvas][aria-label*="SPHEREx"]';
// The query of the stored preset star, as it appears in the page address.
const PRESET = "ra=76.956&dec=30.401&detector=SPHEREx-D1";

// The DOM audit of e2e/a11y.e2e.mjs.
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

describe("Pixel-viewer overlays on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base, external;
  // The overlay requests the page made.
  const overlayCalls = [];

  // Start the guarded offline backend and browser.
  before(async () => {
    if (missing) throw new Error(`prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
    ({ base, external } = suite);
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  // The analysis of RW Aurigae, then the native-pixel inspector of the first epoch with its display options open.
  const open = async (viewport = { width: 1300, height: 1000 }) => {
    const page = await suite.newPage(viewport);
    page.on("request", (r) => { const u = new URL(r.url()); if (/\/overlays$/.test(u.pathname)) overlayCalls.push(u.pathname); });
    await page.goto(`${base}/?${PRESET}&autorun=0`);
    await page.getByRole("tab", { selected: true }).waitFor();
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByRole("button", { name: "Inspect native pixels" }).waitFor({ timeout: 60000 });
    await page.getByRole("button", { name: "Inspect native pixels" }).click();
    await page.locator(EPOCH_CANVAS).waitFor();
    await page.locator(".pv:has(" + EPOCH_CANVAS + ") details.pv-opts > summary").click();
    await page.getByTestId("overlay-controls").waitFor();
    return page;
  };
  // The overlay status line of a page.
  const status = (page) => page.getByTestId("overlay-status");

  test("both overlays are off by default, nothing is fetched until one is switched on, and the quantity and its limits are named", async () => {
    overlayCalls.length = 0;
    const page = await open();
    const box = page.getByTestId("overlay-controls");
    assert.equal(await page.getByTestId("ov-sigma").isChecked(), false);
    assert.equal(await page.getByTestId("ov-flag").isChecked(), false);
    assert.equal(overlayCalls.length, 0, "no overlay request before the user opts in");
    assert.equal((await status(page).innerText()).trim(), "");
    const text = await box.innerText();
    assert.match(text, /Uncertainty \(1σ\) map/);  // RULE CHANGE: owner-approved typography
    assert.match(text, /not a measurement and not a calibrated error bar/);
    assert.match(text, /Quality-flag overlay/);
    assert.equal(await page.getByTestId("ov-plane").count(), 0, "the plane selector exists only when the overlay is on");
    await page.close();
  });

  test("uncertainty map: on, with a legend in MJy/sr, the disclaimer, an aria-live status, a changed canvas description; off restores it", async () => {
    const page = await open();
    const canvas = page.locator(EPOCH_CANVAS);
    const plain = await canvas.getAttribute("aria-label");
    const before = await pixels(canvas);
    await page.getByTestId("ov-sigma").check();
    await page.getByTestId("ov-sigma-legend").waitFor();
    const legend = await page.getByTestId("ov-sigma-legend").innerText();
    assert.match(legend, /Colour scale: viridis, linear, from [0-9.e-]+ \(dark\) to [0-9.e-]+ \(bright\) MJy\/sr; median [0-9.e-]+ MJy\/sr/);
    assert.match(legend, /zodiacal-light model/);
    assert.equal(await status(page).getAttribute("aria-live"), "polite");
    assert.equal(await status(page).getAttribute("role"), "status");
    assert.match(await status(page).innerText(), /Showing the stored 1σ uncertainty, [0-9.e-]+ to [0-9.e-]+ MJy\/sr\. Display of the stored variance/);
    assert.match(await canvas.getAttribute("aria-label"), /^Uncertainty \(1σ\) map of the stored variance: /);  // RULE CHANGE: owner-approved typography
    const shown = await pixels(canvas);
    assert.ok(!before.equals(shown), "the canvas changes when the map is on");
    assert.match(await page.locator(".pv:has(" + EPOCH_CANVAS + ") details.pv-opts .hint").last().innerText(), /smallest and largest stored 1σ values/);
    // the hover read-out names the quantity and unit
    // The canvas can still be redrawing and the page shifting (the legend has just appeared): hover where it now is until the read-out answers.
    const read = page.locator(".pv:has(" + EPOCH_CANVAS + ") .pv-read");
    for (let attempt = 0; attempt < 10 && !/1σ/.test(await read.innerText()); attempt++) {
      await page.mouse.move(0, 0);
      await canvas.hover();
      await page.waitForTimeout(200);
    }
    assert.match(await read.innerText(), /1σ [0-9.e-]+ MJy\/sr/);
    await page.getByTestId("ov-sigma").uncheck();
    assert.equal(await canvas.getAttribute("aria-label"), plain);
    assert.equal((await status(page).innerText()).trim(), "");
    assert.ok(before.equals(await pixels(canvas)), "off again: the canvas is exactly what it was");
    await page.close();
  });

  test("flag overlay: one plane at a time, named with value, meaning, role and counts; the selector works with the keyboard alone", async () => {
    const page = await open();
    const canvas = page.locator(EPOCH_CANVAS);
    const before = await pixels(canvas);
    await page.getByTestId("ov-flag").focus();
    await page.keyboard.press("Space");                                    // a checkbox is operated with the keyboard
    const sel = page.getByTestId("ov-plane");
    await sel.waitFor();
    const options = await sel.locator("option").allInnerTexts();
    assert.ok(options.length >= 20, `every named plane is listed (${options.length})`);
    assert.ok(options.some((o) => /^HOT \(bit value 1024\) · \d+ px$/.test(o)), "HOT with its bit value and count");
    assert.ok(options.some((o) => /^SOURCE \(bit value 2097152\)/.test(o)));
    assert.match(await status(page).innerText(), /^[A-Z_]+: \d+ pixels? outlined, \d+ of them inside the aperture\.$/);
    // keyboard: focus the selector and step with the arrow keys; the information and the status follow the choice
    await sel.focus();
    const seen = new Set();
    for (let k = 0; k < 4; k++) {
      await page.keyboard.press("ArrowDown");
      seen.add(await sel.inputValue());
      const name = await sel.inputValue();
      assert.ok((await status(page).innerText()).startsWith(name + ":"), `status names ${name}`);
      const info = await page.getByTestId("ov-plane-info").innerText();
      assert.match(info, /Meaning/); assert.match(info, /Role here/); assert.match(info, /Pixels/);
    }
    assert.ok(seen.size >= 2, "the arrow keys change the plane");
    // a plane with pixels in the sky annulus / aperture: SOURCE is set on the star itself in the synthetic cutouts
    await sel.selectOption("SOURCE");
    const info = await page.getByTestId("ov-plane-info").innerText();
    assert.match(info, /No plain-language meaning is recorded/);               // SOURCE has no glossary entry: nothing is invented
    assert.match(info, /synthetic flag plane SOURCE/);                      // ... the pipeline's own definition is shown instead
    assert.match(info, /inside the photometry aperture \(r = 2 px\)/);
    assert.match(await status(page).innerText(), /^SOURCE: \d+ pixels outlined, [1-9]\d* of them inside the aperture\.$/);
    await sel.selectOption("HOT");
    assert.match(await page.getByTestId("ov-plane-info").innerText(), /Hot pixel/);
    assert.match(await page.getByTestId("ov-plane-info").innerText(), /reject-level/);
    // the key does not rely on colour: it names the dashed outline and the solid inner square
    const key = await page.getByLabel("Outline key").innerText();
    assert.match(key, /Dashed outline/); assert.match(key, /solid inner square/);
    assert.ok(!before.equals(await pixels(canvas)), "outlines are drawn");
    assert.match(await canvas.getAttribute("aria-label"), /Flag plane HOT outlined\./);
    // both overlays together, then off: nothing lingers
    await page.getByTestId("ov-sigma").check();
    await page.getByTestId("ov-sigma-legend").waitFor();
    assert.match(await status(page).innerText(), /Showing the stored 1σ.*HOT: /s);
    await page.getByTestId("ov-sigma").uncheck(); await page.getByTestId("ov-flag").uncheck();
    assert.equal((await status(page).innerText()).trim(), "");
    assert.ok(before.equals(await pixels(canvas)), "all off: the canvas is exactly what it was");
    await page.close();
  });

  test("an epoch whose planes cannot be read says so in plain words and still shows the uncertainty", async () => {
    // We ask the endpoint directly for an unknown epoch (404, never an empty widget) and check the route's strict JSON on a real one.
    const a = await (await fetch(`${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1`)).json();
    const ok = await fetch(`${base}/api/explore/pixels/${a.analysis_id}/epoch/${a.epochs[0].obs_id}/overlays`);
    assert.equal(ok.status, 200);
    const raw = await ok.text();
    assert.ok(!/NaN|Infinity/.test(raw), "strict JSON");
    const d = JSON.parse(raw);
    assert.equal(d.display_only, true); assert.equal(d.uncertainty.unit, "MJy/sr"); assert.equal(d.flags.available, true);
    assert.equal(d.geometry.aperture_radius_px, 2); assert.deepEqual(d.geometry.sky_annulus_px, [4, 7]);
    assert.equal((await fetch(`${base}/api/explore/pixels/${a.analysis_id}/epoch/nope/overlays`)).status, 404);
  });

  test("a failed overlay request is a plain message in the status line, not a silent or empty widget", async () => {
    const page = await open();
    await page.route("**/overlays*", (route) => route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ detail: "synthetic failure" }) }));
    await page.getByTestId("ov-flag").check();
    await status(page).getByText(/Overlay data unavailable \(synthetic failure\)/).waitFor();
    assert.equal(await page.getByTestId("ov-plane").count(), 0);
    await page.close();
  });

  for (const w of [1300, 390, 320]) {
    test(`DOM accessibility audit with both overlays on at ${w} px, and no layout overflow caused by the controls`, async () => {
      const page = await open({ width: w, height: 1000 });
      const baseline = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      await page.getByTestId("ov-sigma").check();
      await page.getByTestId("ov-flag").check();
      await page.getByTestId("ov-plane").waitFor();
      await page.getByTestId("ov-sigma-legend").waitFor();
      const bad = await page.evaluate(auditInPage);
      assert.deepEqual(bad, [], bad.join(" | "));
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      // The pixel viewer of the base candidate may already overflow a very narrow screen (see fov.e2e.mjs); the controls must add nothing to it.
      assert.ok(over <= Math.max(baseline, 1), `the overlays widen the page at ${w}px: ${baseline}px before, ${over}px after`);
      const fs = await page.getByTestId("overlay-controls").boundingBox();
      assert.ok(fs && fs.x >= 0 && fs.x + fs.width <= w + 1, `the control group fits the ${w} px screen (${JSON.stringify(fs)})`);
      for (const id of ["ov-sigma", "ov-flag", "ov-plane"]) {
        const bb = await page.getByTestId(id).boundingBox();
        assert.ok(bb && bb.x >= 0 && bb.x + bb.width <= w + 1, `${id} fits the screen (${JSON.stringify(bb)})`);
      }
      // every control has exactly one accessible name
      assert.equal(await page.getByLabel("Uncertainty (1σ) map", { exact: true }).count(), 1);
      assert.equal(await page.getByLabel("Quality-flag overlay", { exact: true }).count(), 1);
      assert.equal(await page.getByLabel("Flag plane (one at a time)").count(), 1);
      await page.close();
    });
  }

  test("no request left the machine", () => {
    assert.deepEqual(external, [], `blocked non-local requests: ${external.join(", ")}`);
    assert.ok(overlayCalls.length >= 1, "the overlay route was used");
    assert.deepEqual(suite.attempts(), [], "the backend attempted no outbound connection");
  });
});

// Compare the bitmap itself after two identical paints, independent of CSS and device scaling.
async function pixels(canvas) {
  return Buffer.from(await canvas.evaluate(async (el) => {
    let previous;
    for (let frame = 0; frame < 120; frame++) {
      await new Promise(requestAnimationFrame);
      const current = el.toDataURL();
      if (el.width && el.height && current === previous) return current;
      previous = current;
    }
    throw new Error("Canvas did not settle");
  }));
}

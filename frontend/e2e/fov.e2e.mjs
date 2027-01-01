// Browser tests of the field of view (P4) and of the shareable address (P6), OFFLINE: guarded backend (HIPPARCHUS_OFFLINE=1, Python outbound guard) on the
// SYNTHETIC cutout dataset, every non-local request blocked, nothing downloaded. A pass proves what the page does with these links and controls; it proves
// nothing about a live field of view (no test of this repository makes a live archive request).
//   npm run build && npm run test:e2e:fov
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, overflowMessage, overflowProbe, required, startSuite, root } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
const realDemo = join(root, "demo", "offline");
const synthetic = !existsSync(join(realDemo, "DEMO_MANIFEST.json"));
// The stored demo files when they exist, otherwise the generated offline dataset.
const demoDir = missing ? null : synthetic ? makeSyntheticDataset() : realDemo;
const OFFICIAL = "ra=08h55m10.831s&dec=-7d14m42.53s&detector=SPHEREx-D6";    // verbatim from the official challenge page
// The query of the stored preset star, as it appears in the page address.
const PRESET = "ra=76.956&dec=30.401&detector=SPHEREx-D1";

// The DOM audit of e2e/a11y.e2e.mjs (copied: that file does not export it and is not edited here).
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

// The analysis requests the page sent, so tests can check what was asked.
const api = [];
// The running suite and its address, shared by the tests below.
let suite, base;
// Open a page address and record the analysis requests it sends.
const open = async (path, viewport = { width: 1300, height: 1000 }) => {
  const page = await suite.newPage(viewport);
  page.on("request", (r) => { const u = new URL(r.url()); if (/^\/api\/(analyze|observations)$/.test(u.pathname)) { u.searchParams.delete("progress_id"); api.push(u.pathname + (u.searchParams.size ? "?" + u.searchParams : "")); } });
  await page.goto(`${base}${path}`);
  await page.getByRole("tab", { selected: true }).waitFor();
  return page;
};
// The position and field-of-view inputs of the form.
const form = (page) => ({
  ra: page.getByLabel("RA (deg)"), dec: page.getByLabel("Dec (deg)"), detector: page.getByLabel("Detector"),
  epoch: page.getByLabel("Epoch (decimal year)"), pmRa: page.getByLabel("PM RA, mu_alpha cos delta (mas/yr)"), pmDec: page.getByLabel("PM Dec (mas/yr)"),
  fov: page.getByTestId("fov-input"),
});
// The current text of every form field.
const values = async (page) => { const f = form(page); return { ra: await f.ra.inputValue(), dec: await f.dec.inputValue(), detector: await f.detector.inputValue(), epoch: await f.epoch.inputValue(), pmRa: await f.pmRa.inputValue(), pmDec: await f.pmDec.inputValue(), fov: await f.fov.inputValue() }; };

describe("Field of view and shareable addresses (offline)", { skip: required ? false : (missing ?? false) }, () => {
  // Start the guarded offline backend and browser.
  before(async () => {
    if (missing) throw new Error(`offline E2E prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
    ({ base } = suite);
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  test("the official WISE 0855 coordinates in the address fill the form as typed and start nothing on a stored-only server", async () => {
    api.length = 0;
    const page = await open(`/?${OFFICIAL}`);
    const f = form(page);
    assert.deepEqual([await f.ra.inputValue(), await f.dec.inputValue(), await f.detector.inputValue()], ["08h55m10.831s", "-7d14m42.53s", "SPHEREx-D6"]);
    await page.locator('[data-code="OFF_CUTOUT"]').waitFor({ timeout: 10000 });
    assert.match(await page.getByTestId("position-status").innerText(), /RA 133\.7951292° \(hours\)/);
    // RULE CHANGE (owner): a stored preset in the address opens its stored result directly (any server), and the note says so.
    assert.match(await page.getByTestId("autorun-note").innerText(), /stored-only and the position is not a stored preset, so nothing was started/);
    await page.waitForTimeout(600);
    assert.deepEqual(api, [], "no archive request without a click");
    // a wider field puts the target inside the cutout: the warning is computed for the chosen field
    await f.fov.fill("6");
    await page.getByTestId("position-parsed").waitFor({ timeout: 10000 });     // the answer for the new field (the old one is dropped while it is asked)
    assert.match(await page.getByTestId("position-status").innerText(), /Read as RA 133\.7951292° \(hours\)/);
    assert.equal(await page.locator('[data-code="OFF_CUTOUT"]').count(), 0);
    await page.close();
  });

  test("a stored preset in the address starts its analysis (stored-only server); the request is the one it always was and the header names the default field", async () => {
    api.length = 0;
    const page = await open(`/?${PRESET}`);
    await page.getByTestId("result-fov").waitFor({ timeout: 30000 });
    assert.match(await page.getByTestId("result-fov").innerText(), /Field of view 3 arcmin \(default\)/);
    assert.match(await page.getByTestId("epoch-fov").innerText(), /Field of view 3 arcmin/);
    assert.match(await page.getByTestId("timeline-fov").innerText(), /3 arcmin wide/);
    assert.deepEqual(api, ["/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1"], "no fov parameter for the default field");
    assert.match(await page.getByTestId("autorun-note").innerText(), /stored result was opened/);
    // the address was kept in step with the form, without a new history entry
    // RULE CHANGE (owner): a stored star is written as ?star=<id>, which reopens the same stored result.
    assert.match(page.url(), /\?(ra=76\.956&dec=30\.401&detector=SPHEREx-D1|star=rw_aur)$/);
    await page.close();
  });

  test("autorun=0 turns the start off; a bare page starts nothing and keeps its plain address", async () => {
    api.length = 0;
    const off = await open(`/?${PRESET}&autorun=0`);
    await off.getByTestId("autorun-note").waitFor();
    assert.match(await off.getByTestId("autorun-note").innerText(), /autorun=0/);
    await off.waitForTimeout(500);
    assert.deepEqual(api, []);
    await off.close();
    const bare = await open("/");
    await bare.waitForTimeout(800);
    assert.equal(await bare.getByTestId("autorun-note").count(), 0);
    assert.equal(new URL(bare.url()).search, "", "a plain page keeps a plain address until the form changes");
    assert.deepEqual(api, []);
    await bare.close();
  });

  test("changing the field of view: the stored-only message, the unavailable answer, nothing downloaded; back to the default works again", async () => {
    api.length = 0;
    const page = await open(`/?${PRESET}`);
    await page.getByTestId("result-fov").waitFor({ timeout: 30000 });
    api.length = 0;
    await form(page).fov.fill("6");
    const status = page.getByTestId("fov-status");
    await status.getByText(/needs a live archive request/).waitFor();
    const text = await status.innerText();
    assert.match(text, /4 times the pixels of the default/);
    assert.match(text, /stored-only/);
    assert.match(text, /unavailable/);
    assert.equal(await page.getByTestId("result-fov").count(), 0, "the 3 arcmin analysis is not left on screen under a 6 arcmin form");
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    const alert = page.getByRole("alert").filter({ hasText: "needs a live archive request" });
    await alert.waitFor({ timeout: 30000 });
    const msg = await alert.innerText();
    assert.match(msg, /6 arcmin/);
    assert.match(msg, /nothing was downloaded/);
    assert.doesNotMatch(msg, /network outage/, "a choice of the server is not presented as an outage");
    assert.deepEqual(api, ["/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1&fov_arcmin=6"]);
    // the listing does not depend on the field: the search still works and says what it cannot serve
    await page.getByRole("button", { name: "1. Search archive" }).click();
    await page.getByTestId("obs-fov").waitFor({ timeout: 30000 });
    assert.match(await page.getByTestId("obs-fov").innerText(), /Field of view 6 arcmin.*needs a live archive request.*same for every field of view/s);
    // the address carries the field
    await page.waitForFunction(() => location.search.includes("fov=6"));
    await page.getByRole("button", { name: "Use the default (3 arcmin)" }).click();
    assert.equal(await form(page).fov.inputValue(), "3");
    await page.waitForFunction(() => !location.search.includes("fov="));
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("result-fov").waitFor({ timeout: 30000 });
    assert.match(await page.getByTestId("result-fov").innerText(), /3 arcmin \(default\)/);
    await page.close();
  });

  test("bad values in the control are refused in the server's words, and nothing is sent", async () => {
    api.length = 0;
    const page = await open(`/?${PRESET}&autorun=0`);
    const f = form(page);
    for (const [typed, re] of [["1", /outside the accepted range 2 to 12/], ["13", /outside the accepted range 2 to 12/], ["abc", /not a number of arcminutes/], ["6.05", /multiple of 0\.1/]]) {
      await f.fov.fill(typed);
      await page.getByTestId("fov-status").getByText(re).waitFor();
      assert.equal(await f.fov.getAttribute("aria-invalid"), "true");
      await page.getByRole("button", { name: "2. Analyze epochs" }).click();
      await page.getByRole("alert").getByText(re).waitFor();
    }
    assert.deepEqual(api, []);
    await page.close();
  });

  test("Copy link: the link reproduces the form in a fresh page (position as typed, epoch, proper motion, detector, field, view)", async () => {
    const page = await open("/");
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"], { origin: base }).catch(() => {});
    const f = form(page);
    await f.ra.fill("08h55m10.831s"); await f.dec.fill("-7d14m42.53s"); await f.detector.selectOption("SPHEREx-D6");
    await page.getByText("Epoch and proper motion (optional)").click();
    await f.epoch.fill("2010.5"); await f.pmRa.fill("-8123.7"); await f.pmDec.fill("673.2");
    await f.fov.fill("6.5");
    await page.getByRole("tab", { name: "Spectral Explorer" }).click();
    await page.getByRole("tab", { name: "Analysis" }).click();
    const expected = await values(page);
    await page.getByTestId("copy-link").click();
    await page.getByTestId("share-note").getByText(/Link copied|copy it yourself/).waitFor();
    const link = await page.getByTestId("share-url").inputValue();
    assert.match(link, /^http:\/\/127\.0\.0\.1:\d+\/\?/);
    const u = new URL(link);
    assert.deepEqual([...u.searchParams.keys()].sort(), ["dec", "detector", "epoch", "fov", "pm_dec", "pm_ra", "ra"]);
    const clip = await page.evaluate(() => navigator.clipboard.readText()).catch(() => null);
    if (clip !== null) assert.equal(clip, link, "the clipboard holds the link that is shown");
    // the address bar itself was kept in step (no history entry added)
    await page.waitForFunction((s) => location.search === s, u.search);
    const fresh = await open(`${u.pathname}${u.search}`);
    assert.deepEqual(await values(fresh), expected);
    assert.equal(await fresh.locator("[data-testid=advanced]").evaluate((d) => d.open), true, "the optional fields open when the link carries them");
    await fresh.getByTestId("position-propagation").filter({ hasText: "Moved from epoch 2010.5" }).waitFor({ timeout: 10000 });
    await page.close(); await fresh.close();
  });

  test("the address follows the form with replaceState: no history entry, the #hash view and the query both survive a reload", async () => {
    const page = await open("/");
    const before = await page.evaluate(() => history.length);
    await form(page).ra.fill("10.5");
    await page.waitForFunction(() => location.search.includes("ra=10.5"));
    assert.equal(await page.evaluate(() => history.length), before, "typing pushed nothing: the form only replaces the address");
    await page.getByRole("tab", { name: "Spectral Explorer" }).click();
    await page.waitForFunction(() => location.hash === "#spectral");
    assert.match(page.url(), /ra=10\.5/);
    // RULE CHANGE: a tab change is one history step, so that Back returns to the previous tab (recovery.e2e, "Back restores the previous tools tab")
    assert.equal(await page.evaluate(() => history.length), before + 1, "the tab change added exactly one entry");
    await page.reload();
    await page.getByRole("tab", { selected: true, name: "Spectral Explorer" }).waitFor();
    await page.getByRole("tab", { name: "Analysis" }).click();
    assert.equal(await form(page).ra.inputValue(), "10.5");
    assert.doesNotMatch(page.url(), /#/);
    await page.goBack();
    await page.getByRole("tab", { selected: true, name: "Spectral Explorer" }).waitFor();
    await page.close();
  });

  test("view in the address opens that view; the old #hash views keep working and win", async () => {
    const a = await open("/?view=sky");
    assert.equal(await a.getByRole("tab", { selected: true }).innerText(), "All-Sky Explorer");
    await a.getByRole("tab", { name: "Analysis" }).click();
    assert.doesNotMatch(a.url(), /view=/, "after a tab change the hash is the view and the stale parameter is gone");
    await a.close();
    for (const [hash, name] of [["#sky", "All-Sky Explorer"], ["#spectral", "Spectral Explorer"], ["#candidates", "Candidates"], ["#analysis", "Analysis"]]) {
      const p = await open(`/${hash}`);
      assert.equal(await p.getByRole("tab", { selected: true }).innerText(), name);
      await p.close();
    }
    const both = await open("/?view=sky#spectral");
    assert.equal(await both.getByRole("tab", { selected: true }).innerText(), "Spectral Explorer");
    await both.close();
  });

  test("invalid values in the address give the form's own precise errors, a list of what was not used, and never break the page", async () => {
    api.length = 0;
    const page = await open("/?ra=abc&dec=2&fov=99&detector=D9&view=zzz&embed=maybe&unknown=1");
    const issues = await page.getByTestId("url-issues").innerText();
    assert.match(issues, /fov_arcmin 99 is outside the accepted range 2 to 12 arcmin\. The default 3 arcmin was kept\./);
    assert.match(issues, /detector “D9” is not one of SPHEREx-D1 \.\.\. SPHEREx-D6/);
    assert.match(issues, /view “zzz”/);
    assert.match(issues, /embed “maybe” is not 1/);
    assert.equal(await form(page).fov.inputValue(), "3");
    assert.equal(await form(page).detector.inputValue(), "SPHEREx-D1");
    // the position text is the form's: its error is the one typing the same text gives
    const fromLink = await page.getByTestId("position-error").innerText();
    const typed = await open("/?autorun=0");
    await form(typed).ra.fill("abc");
    await typed.getByTestId("position-error").waitFor({ timeout: 10000 });
    assert.equal(await typed.getByTestId("position-error").innerText(), fromLink);
    assert.match(fromLink, /abc/);
    assert.deepEqual(api, []);
    // a huge value is rejected, the rest of the link still works
    const big = await open(`/?ra=${"1".repeat(200)}&dec=30.401&autorun=0`);
    assert.match(await big.getByTestId("url-issues").innerText(), /ra is longer than 64 characters/);
    assert.equal(await form(big).dec.inputValue(), "30.401");
    for (const p of [page, typed, big]) await p.close();
  });

  test("embed mode: no header, no judge links, same functionality (search, analysis, series, field of view, copy link)", async () => {
    api.length = 0;
    const page = await open(`/?${PRESET}&embed=1`);
    await page.getByTestId("result-fov").waitFor({ timeout: 30000 });
    assert.equal(await page.locator("header").count(), 0);
    assert.equal(await page.locator('a[href*="HIPPARCHUS-SpaceApps2026"]').count(), 0);
    assert.equal(await page.getByText("Team AETHENOVA").count(), 0);
    assert.equal(await page.locator("h1:visible").count(), 1);
    assert.equal(await page.locator('[data-embed="1"]').count(), 1);
    for (const t of ["Analysis", "All-Sky Explorer", "Spectral Explorer", "Candidates"]) assert.equal(await page.getByRole("tab", { name: t }).count(), 1);
    assert.equal(await page.getByTestId("fov-control").count(), 1);
    // RULE CHANGE (owner): the player plays every epoch with an image by default, so its button is "Play all epochs ...".
    assert.equal(await page.getByRole("button", { name: /^Play (usable|all) epochs in time order/ }).count(), 1);
    assert.match(await page.locator("footer").innerText(), /Data: NASA SPHEREx via NASA\/IPAC/, "the data credit stays");
    // the embed flag survives into the address and into a copied link
    assert.match(page.url(), /embed=1/);
    await page.getByTestId("copy-link").click();
    assert.match(await page.getByTestId("share-url").inputValue(), /embed=1/);
    // the sky explorer carries no judge link in its messages either
    await page.getByRole("tab", { name: "All-Sky Explorer" }).click();
    await page.getByRole("heading", { name: "All-Sky Explorer" }).waitFor();
    await page.waitForTimeout(500);
    assert.equal(await page.locator('a[href*="HIPPARCHUS-SpaceApps2026"]').count(), 0);
    // a link without embed has the header and the same controls
    const normal = await open(`/?${PRESET}&autorun=0`);
    assert.equal(await normal.locator("header").count(), 1);
    await page.close(); await normal.close();
  });

  test("keyboard: the slider moves in 0.1 steps with the arrow keys, Home and End reach the limits, the default button and Copy link work from the keyboard", async () => {
    const page = await open(`/?${PRESET}&autorun=0`);
    const slider = page.getByTestId("fov-range");
    await slider.focus();
    await page.keyboard.press("ArrowRight");
    assert.equal(await form(page).fov.inputValue(), "3.1");
    await page.keyboard.press("ArrowRight");
    assert.equal(await form(page).fov.inputValue(), "3.2");
    await page.keyboard.press("ArrowLeft");
    assert.equal(await form(page).fov.inputValue(), "3.1");
    await page.keyboard.press("End");
    assert.equal(await form(page).fov.inputValue(), "12");
    await page.keyboard.press("Home");
    assert.equal(await form(page).fov.inputValue(), "2");
    assert.equal(await slider.getAttribute("aria-valuetext"), "2 arcmin");
    // Tab order inside the control: slider -> number -> default button
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(() => document.activeElement?.dataset.testid), "fov-input");
    await page.keyboard.type("0");                                         // 2 -> "20": outside the range, said at once
    await page.getByTestId("fov-status").getByText(/outside the accepted range/).waitFor();
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(() => document.activeElement?.textContent), "Use the default (3 arcmin)");
    await page.keyboard.press("Enter");
    assert.equal(await form(page).fov.inputValue(), "3");
    assert.equal(await slider.getAttribute("aria-valuetext"), "3 arcmin (default)");
    // the default is marked on the slider and in the words
    assert.equal(await page.locator('datalist#fov-ticks option[value="3"]').count(), 1);
    assert.equal((await page.getByTestId("fov-status").innerText()).trim(), "", "U2: no separate default line");
    // RULE CHANGE (owner): the helper line also says that a larger field is a bigger transfer.
    // RULE CHANGE (owner): it also says that a larger field can reduce the epochs used and so change the answer, and which default we recommend.
    assert.equal((await page.locator("#fov-help").innerText()).trim(), "2–12 arcmin. Larger fields follow faster sources but need a live archive request. A larger field means a bigger transfer from IRSA, so the run takes longer. A larger field can also reduce the epochs that can be used, and so change the answer: the default (3 arcmin) is the one we recommend.");
    // Copy link by keyboard
    await page.getByTestId("copy-link").focus();
    await page.keyboard.press("Enter");
    await page.getByTestId("share-note").getByText(/Link copied|copy it yourself/).waitFor();
    // every control of the row has a visible focus indicator
    for (const sel of ['[data-testid="fov-range"]', '[data-testid="fov-input"]', '[data-testid="copy-link"]', '[data-testid="share-url"]']) {
      await page.locator(sel).focus();
      const ring = await page.evaluate(() => { const s = getComputedStyle(document.activeElement); return (s.outlineStyle !== "none" && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== "none"; });
      assert.ok(ring, `${sel} shows a focus indicator`);
    }
    await page.close();
  });

  for (const w of [390, 320]) {
    test(`accessibility audit with the new controls at ${w} px (structure, names, references, reflow, targets)`, async () => {
      const page = await open(`/?${PRESET}&autorun=0`, { width: w, height: 900 });
      await page.getByTestId("fov-input").fill("6");
      await page.getByTestId("fov-status").getByText(/needs a live archive request/).waitFor();
      await page.getByTestId("copy-link").click();
      let bad = await page.evaluate(auditInPage);
      assert.deepEqual(bad, [], bad.join(" | "));
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, "the page")); }
      for (const id of ["fov-range", "fov-input", "copy-link", "share-url"]) {
        const box = await page.getByTestId(id).boundingBox();
        assert.ok(box && box.width >= 24 && box.height >= 24 && box.x >= 0 && box.x + box.width <= w + 1, `${id} fits the ${w} px screen and is at least 24 px (${JSON.stringify(box)})`);
      }
      // the control has exactly one accessible name per field and every ARIA reference resolves (the audit checks the references; here the names)
      assert.equal(await page.getByLabel("Field of view, slider (arcmin)").count(), 1);
      assert.equal(await page.getByLabel("Field of view (arcmin)", { exact: true }).count(), 1);
      assert.equal(await page.getByLabel("Link to this view").count(), 1);
      // with an analysis on screen as well (default field) and in embed mode
      await page.getByRole("button", { name: "Use the default (3 arcmin)" }).click();
      await page.getByRole("button", { name: "2. Analyze epochs" }).click();
      await page.getByTestId("result-fov").waitFor({ timeout: 30000 });
      bad = await page.evaluate(auditInPage);
      assert.deepEqual(bad, [], `with results: ${bad.join(" | ")}`);
      // With the pair comparison on screen the three pixel viewers (PixelViewer.tsx) must shrink to the column: no horizontal page scroll at 390 or 320 px.
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, "the page with a result")); }
      // We select the first valid pair so that the pixel viewers of the comparison are rendered.
      await page.locator("[data-testid=pairs-table] tbody tr").first().click();
      await page.locator("[data-testid=pv-canvas]").first().waitFor({ timeout: 30000 });
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, "the page with a selected pair")); }
      const canvases = await page.locator("[data-testid=pv-canvas]").evaluateAll((els) => els.map((c) => { const r = c.getBoundingClientRect(); return { l: r.left, r: r.right }; }));
      assert.ok(canvases.length > 0, "the pixel viewers are on screen");
      assert.ok(canvases.every((c) => c.l >= 0 && c.r <= w + 1), `every pixel viewer fits the ${w} px screen (${JSON.stringify(canvases)})`);
      const emb = await open(`/?${PRESET}&embed=1`, { width: w, height: 900 });
      await emb.getByTestId("result-fov").waitFor({ timeout: 30000 });
      bad = await emb.evaluate(auditInPage);
      assert.deepEqual(bad, [], `embed: ${bad.join(" | ")}`);
      await page.close(); await emb.close();
      const embForm = await open(`/?${PRESET}&embed=1&autorun=0`, { width: w, height: 900 });
      assert.ok((await embForm.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)) <= 1, `embed form overflows at ${w}px`);
      await embForm.close();
    });
  }

  test("no request left the machine and the backend made no outbound attempt", () => {
    // The sky tab asks for Aladin Lite on a CDN by design; the browser of the suite aborts it (nothing is sent). Nothing else may be external.
    assert.deepEqual(suite.external.filter((u) => !u.startsWith("https://cdn.jsdelivr.net/npm/aladin-lite@")), []);
    assert.deepEqual(suite.attempts(), []);
  });
});

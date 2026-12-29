// "Easy for everyone" (owner), OFFLINE on the SYNTHETIC dataset. Plain words, reading ease, card length, clicks to an answer and to the evidence, and no sideways scroll
// at 320, 390 and 1300 px in both themes.
//   npm run build && node --test e2e/easy.e2e.mjs
// RULE CHANGE (owner, home redesign): a case card opens its answer through a link (it was a button); the second search box ("Find star") was removed; the film's one box does its work through "Find our answer". What each test asserts is unchanged.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, overflowMessage, overflowProbe, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();
// Technical words that must not appear in plain-language text.
const BANNED = /\b(sigma|σ|PSF|ePSF|epochs?|floor|detectors?|flux|WCS|apertures?)\b|σ/i;
// The words of a text.
const wordsOf = (t) => t.match(/[\p{L}\p{N}][\p{L}\p{N}'’\-]*/gu) ?? [];
// Rough syllable count of a word.
const syllables = (w) => { const x = w.toLowerCase().replace(/[^a-z]/g, ""); if (!x) return 1; const m = x.replace(/e$/, "").match(/[aeiouy]+/g); return Math.max(1, m ? m.length : 1); };
/** Flesch reading ease: 206.835 - 1.015 * words/sentences - 84.6 * syllables/words. */
// Flesch reading ease of a text.
export function flesch(text) {
  const sentences = Math.max(1, (text.match(/[.!?]+(\s|$)/g) ?? []).length);
  const ws = wordsOf(text).filter((w) => /[A-Za-z]/.test(w));
  if (ws.length === 0) return 100;
  return 206.835 - 1.015 * (ws.length / sentences) - 84.6 * (ws.reduce((a, w) => a + syllables(w), 0) / ws.length);
}

describe("Explore is plain, short and quick (SYNTHETIC offline dataset)", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base;
  // Start the guarded offline backend and browser.
  before(async () => {
    if (missing) throw new Error(`prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic: true,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
    ({ base } = suite);
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  // Open the home page at the given size and theme.
  const home = async (viewport, theme = "dark") => {
    const page = await suite.newPage(viewport, { mode: "explore", folds: "open" });
    await page.context().addInitScript((t) => { try { localStorage.setItem("hipparchus.theme", t); } catch { /* none */ } }, theme);
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("topbar").waitFor();
    return page;
  };
  // Visible text of the main area (the footer and the skip link are left out). Closed <details> and tooltips are not part of innerText.
  const mainText = (page) => page.evaluate(() => document.querySelector("main")?.innerText ?? document.body.innerText);
  // Open the RW Aur result from the home page.
  const openRw = async (page) => {
    await page.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    await page.getByTestId("plain-answer").waitFor({ timeout: 60000 });
  };

  test("home: one sentence, two buttons, three steps; no technical word; reading ease at least 60; cards of at most 25 words", async () => {
    const page = await home({ width: 1300, height: 1000 });
    // RULE CHANGE (owner, home redesign): "Pick a star" only scrolled to the cards, which now follow the introduction; it is gone.
    assert.equal(await page.getByTestId("pick-star").count(), 0);
    assert.equal(await page.getByTestId("judge-tour-open").count(), 1);
    // RULE CHANGE (owner, one first screen): the one primary button is now "Can you spot the false discovery?"; before, it was the film's "Show pictures".
    assert.equal(await page.locator("button.primary, a.primary").count(), 1, "one primary button on the front door");
    assert.equal(await page.locator("a.primary[data-testid=fooled-open]").count(), 1, "the primary button is the false discovery");
    assert.equal(await page.getByTestId("how-it-works-steps").locator("li").count(), 3);
    const text = await page.evaluate(() => [document.querySelector(".hero")?.innerText ?? "", document.querySelector("main")?.innerText ?? ""].join("\n"));
    const hit = text.match(BANNED);
    assert.equal(hit, null, `technical word on the home page: ${hit?.[0]}`);
    const ease = flesch(text);
    console.log(`home reading ease ${ease.toFixed(1)}, ${wordsOf(text).length} words`);
    assert.ok(ease >= 60, `reading ease ${ease.toFixed(1)} is below 60`);
    for (const li of await page.getByTestId("how-it-works-steps").locator("li").all()) assert.ok(wordsOf(await li.innerText()).length <= 25);
    for (const c of await page.getByTestId("home-cases").locator("article.case").all()) {
      const t = await c.evaluate((n) => { const k = n.cloneNode(true); k.querySelectorAll("details").forEach((d) => d.remove()); k.querySelectorAll("button, a[aria-label]").forEach((b) => b.remove()); return k.innerText; });
      // RULE CHANGE (owner, home redesign): the card's open action is a link now; it is left out of the count as the button before it was.
      // RULE CHANGE (owner): the RW Aur sentence is the owner's exact 23-word sentence, so the whole card (date, chip, name, sentence) cannot stay at 25 words. The sentence itself stays at 25 or fewer and the whole card at 40 or fewer.
      assert.ok(wordsOf(await c.locator(".case-key").innerText()).length <= 25, "the card sentence is longer than 25 words");
      assert.ok(wordsOf(t).length <= 40, `card has ${wordsOf(t).length} words before More: ${t}`);
    }
    await page.close();
  });

  test("a result: home to the answer in one click, plain words, before/after bars; the number reaches its evidence in two clicks", async () => {
    const page = await home({ width: 1300, height: 1000 });
    let clicks = 0;
    await page.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click(); clicks++;
    await page.getByTestId("plain-answer").waitFor({ timeout: 60000 });
    assert.ok(clicks <= 3);
    await page.getByTestId("before-after").waitFor();
    // RULE CHANGE (owner): the flux unit has ONE name everywhere, "MJy/sr summed over aperture pixels", so that exact name is allowed on the light-curve axis; "aperture" stays banned in every other sentence.
    // The axis label may wrap over lines now now, so white space is compared as one space.
    // RULE CHANGE (owner): the co-added image button has ONE name in both views, "Co-added image per detector", so that exact name is allowed in Explore.
    const text = (await mainText(page)).replace(/MJy\/sr\s+summed\s+over\s+aperture\s+pixels/g, "MJy/sr").replace(/Co-added image per detector/g, "Co-added image");
    const hit = text.match(BANNED);
    assert.equal(hit, null, `technical word in the Explore result: ${hit?.[0]}`);
    assert.match(await page.getByTestId("plain-answer").innerText(), /\d\.\d\d times (brighter|fainter)|no clear change|cannot compare/);
    console.log(`result reading ease ${flesch(text).toFixed(1)}; answer: ${await page.getByTestId("plain-answer").innerText()}`);
    assert.ok(flesch(await page.getByTestId("plain-answer").innerText()) >= 60);
    assert.ok(flesch(text) >= 60, `result page reading ease ${flesch(text).toFixed(1)}`);
    // the number to its evidence: open "How do we know?" (1), follow the evidence link (2)
    await page.getByTestId("how-do-we-know").locator("summary").click();
    const href = await page.getByTestId("how-evidence").getAttribute("href");
    assert.match(href, /evidence\.json$/);
    await page.close();
  });

  test("a name that cannot be found says what happened and what to do next", async () => {
    const page = await home({ width: 390, height: 844 });
    await page.route("**/explore/resolve*", (r) => r.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "not found" }) }));
    await page.getByTestId("sky-input").fill("Nosuchstar 99");
    await page.getByTestId("sky-answer").click();
    const err = page.getByTestId("plain-error");
    await err.waitFor();
    assert.match(await err.innerText(), /could not find a star with that name/i);
    assert.match(await page.getByTestId("error-next").innerText(), /spelling|pick a star/i);
    await page.close();
  });

  test("the 60-second tour shows 1/5 to 5/5, can be left at any step, and every step has a link", async () => {
    const page = await home({ width: 1300, height: 1000 });
    await page.getByTestId("judge-tour-open").click();
    const prog = page.getByTestId("tour-progress");
    for (let i = 1; i <= 5; i++) {
      assert.equal((await prog.innerText()).trim(), `${i}/5`);
      assert.ok(await page.getByTestId("judge-tour").locator("a[href]").count() >= 1, `step ${i} has a link`);
      if (i < 5) await page.getByTestId("tour-next").click();
    }
    await page.getByTestId("tour-exit").click();
    assert.equal(await page.getByTestId("judge-tour").count(), 0);
    await page.close();
  });

  for (const theme of ["dark", "light"]) for (const width of [320, 390, 1300]) {
    test(`no sideways scroll on the home page and a result at ${width} px, ${theme} theme`, async () => {
      const page = await home({ width, height: 900 }, theme);
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, `home ${width} ${theme}`)); }
      await openRw(page);
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, `result ${width} ${theme}`)); }
      await page.close();
    });
  }
  for (const width of [390, 1300]) {
    test(`Judge Mode shows the film player and three buttons near the top at ${width} px`, async () => {
      const docs = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "docs");
      const ctx = await suite.browser.newContext({ viewport: { width, height: 900 } });
      const page = await ctx.newPage();
      await page.goto(pathToFileURL(join(docs, "index.html")).href);
      const v = page.locator("#film video");
      await v.waitFor();
      const box = await v.boundingBox();
      assert.ok(box && box.width > 200 && box.x >= 0 && box.x + box.width <= width + 1, `film player outside the screen: ${JSON.stringify(box)}`);
      assert.ok(box.y < 1200, "the film is not near the top");
      assert.equal(await page.locator("#film .bigbtn").count(), 3);
      assert.ok(existsSync(join(docs, await v.locator("source").getAttribute("src"))), "the film file is missing");
      assert.ok(existsSync(join(docs, (await v.getAttribute("poster")))), "the poster is missing");
      const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, `judge ${width}`));
      await ctx.close();
    });
  }

  for (const width of [390, 1300]) {
    test(`the app footer links the report, the slides and the video at ${width} px`, async () => {
      const page = await home({ width, height: 900 });
      for (const id of ["foot-video", "foot-report", "foot-slides"]) {   // RULE CHANGE (owner): the footer section "For judges & experts" has three links: the report PDF, the slides PDF and the video (which opens the in-app player)
        const a = page.getByTestId(id);
        await a.scrollIntoViewIfNeeded();
        const b = await a.boundingBox();
        assert.ok(b && b.x >= 0 && b.x + b.width <= width + 1 && b.height > 8, `${id} not usable: ${JSON.stringify(b)}`);
        assert.match(await a.getAttribute("href"), id === "foot-report" ? /\/report\.pdf$/ : id === "foot-slides" ? /\/slides\.pdf$/ : /\/media\/hipparchus_demo_30s\.mp4$/);
      }
      await page.close();
    });
  }

  test("while a live download runs, the waiting card says so, shows a bar and a working 'ready example' link", async () => {
    const p2 = await home({ width: 390, height: 844 });
    await p2.route("**/explore/resolve*", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ query: "x", oname: "x", otype: null, resolver: "test", ra: 10.5, dec: -20.5, ra_j2000: 10.5, dec_j2000: -20.5, epoch: 2000, pm_ra_masyr: null, pm_dec_masyr: null, note: "", cached: false }) }));
    // RULE CHANGE (owner): a name search first asks which SPHEREx photos cover the star and uses that detector, so this test gives the search a listing.
    await p2.route("**/observations*", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ archive_status: "live", errors: [], sources: [], per_detector: { "SPHEREx-D1": 4, "SPHEREx-D3": 9 }, observations: [] }) }));
    let first = true;
    await p2.route("**/api/analyze*", (r) => { if (first) { first = false; return; /* never answered: a live download in progress */ } return r.continue(); });
    await p2.getByTestId("sky-input").fill("some unstored star");
    await p2.getByTestId("sky-answer").click();
    await p2.getByTestId("busy").waitFor();
    // RULE CHANGE: owner-approved — wait for the text instead of reading it once (timing race)
    await p2.getByTestId("busy").filter({ hasText: /Downloading photos from NASA, about 5 minutes/ }).waitFor({ timeout: 15000 });
    assert.match(await p2.getByTestId("busy").innerText(), /Downloading photos from NASA, about 5 minutes/);
    assert.equal(await p2.getByTestId("busy-example").count(), 1);
    await p2.getByTestId("busy-example").click();
    await p2.getByTestId("plain-answer").waitFor({ timeout: 60000 });
    await p2.close();
  });

  test("a candidate photo the server does not store says so in plain words (no raw error, no broken image)", async () => {
    const page = await home({ width: 390, height: 844 });
    await page.route("**/candidates/*/cutouts/*", (r) => r.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "no such cutout" }) }));
    await page.getByTestId("mode-science").click();   // RULE CHANGE (owner): the tabs live behind Tools
    await page.getByRole("tab", { name: "Candidates" }).click();
    const first = page.locator("main").getByRole("button", { name: /^hc-/ }).first();
    await first.waitFor({ timeout: 30000 });
    await first.click();
    const m = page.getByTestId("cutout-missing");
    await m.waitFor({ timeout: 30000 });
    assert.match(await m.innerText(), /This photo is not stored on this server/);
    assert.equal(await page.getByText(/Could not load the cutout/).count(), 0);
    await page.close();
  });

  test("while an analysis is running the star buttons are off, so a second click cannot silently restart it", async () => {
    const page = await home({ width: 390, height: 844 });
    await page.route("**/api/analyze*", () => { /* held: a download in progress */ });
    await page.route("**/target-evidence/**", () => { /* held: a stored read in progress */ });
    await page.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    await page.getByTestId("busy").waitFor();
    for (const id of ["rw_aur", "barnard", "wise0855"]) assert.equal(await page.getByTestId(`case-${id}`).getByRole("link", { name: /Open/ }).isDisabled(), true, id);
    await page.close();
  });

});

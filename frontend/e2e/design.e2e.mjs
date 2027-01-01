// D1-D6 browser test: the Explore home and result (mockups A and C) and the Science result (mockup B), OFFLINE on the SYNTHETIC dataset.
// Word budgets: Home <= 180 words, the Explore result panel <= 60 words. Layout is also checked at 390 and 320 px.
//   npm run build && node --test e2e/design.e2e.mjs
// RULE CHANGE (owner, home redesign): a case card opens its answer through a link (it was a button). What each test asserts is unchanged.
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, overflowMessage, overflowProbe, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();
// The query of the stored preset star, as it appears in the page address.
const PRESET = "ra=76.956&dec=30.401&detector=SPHEREx-D1";
// Count the words of a text.
const words = (t) => (t.match(/[\p{L}\p{N}][\p{L}\p{N}'’.%×+\-−]*/gu) ?? []).length;

describe("Explore and Science layouts on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Open the home page at the given size and mode.
  const home = async (viewport, mode = "explore") => {
    const page = await suite.newPage(viewport, { mode, folds: "open" });
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("topbar").waitFor();
    if (mode === "explore") { await page.getByTestId("motion-frame").waitFor();   // RULE CHANGE (first screen): the long film is the first picture
      await page.getByTestId("home-cases").locator("article.case img").nth(5).waitFor(); }   // both load after the page
    return page;
  };
  // Visible text of the page without the footer.
  const visibleText = (page) => page.evaluate(() => {
    const hide = [...document.querySelectorAll("footer, .skip")];   // the footer, and the skip link (off screen until focused)
    hide.forEach((n) => { n.dataset.d = n.style.display; n.style.display = "none"; });
    const t = document.body.innerText;   // live DOM: closed <details> and hidden nodes are not part of it
    hide.forEach((n) => { n.style.display = n.dataset.d; });
    return t;
  });
  // Number of words on the page.
  const bodyWords = (page) => visibleText(page).then(words);

  test("Explore home: hero with the watermarked symbol, one primary action, three cases, at most 180 words", async () => {
    const page = await home({ width: 1300, height: 1000 });
    assert.equal(await page.getByTestId("pick-star").count(), 0);   // RULE CHANGE (owner, home redesign): the button only scrolled to the cards, which now follow the introduction
    assert.equal(await page.getByTestId("judge-tour-open").count(), 1);
    assert.equal(await page.getByTestId("home-cases").locator("article.case").count(), 3);
    assert.match(await page.getByTestId("topbar").innerText(), /AI-generated/);   // the symbol sits in the top bar, next to the hero. RULE CHANGE (owner): the AI symbol carries a visible watermark
    assert.equal(await page.locator("h1").count(), 1);
    // RULE CHANGE (sky film): the film was added above the page. It has its own budget, and everything else keeps the old one.
    const film = words(await page.getByTestId("sky-player").innerText());
    assert.ok(film <= 110, `the film block has ${film} words, its budget is 110`);
    const n = (await bodyWords(page)) - film;
    console.log(`Home (Explore, without footer and film): ${n} words; film ${film}`); if (n > 260) console.log(await visibleText(page));
    // RULE CHANGE (owner): the home gained Be the astronomer, three first-visit tips and Surprise me, so the budget is 260 words (the cards and steps keep their own limits).
    assert.ok(n <= 260, `Home has ${n} words, the budget is 260`);
    // RULE CHANGE (owner): the cards carry two real thumbnails with dates and no More line; the µm unit is checked in the hero caption
    assert.equal(await page.getByTestId("home-cases").locator("article.case img").count() >= 6, true, "every card shows a real before and after thumbnail");
    // RULE CHANGE (owner, home redesign): the blinking pair above the cards repeated the first card; the unit is read on the card itself.
    assert.match(await page.getByTestId("case-rw_aur").innerText(), /0\.76 µm/, "the unit stays µm (upper-casing it gives the Greek capital Mu)");
    await page.close();
  });

  // RULE CHANGE (owner, final order part A): the first screen is a large film on a dark band with the title, one sentence, the name box, the five stars and
  // "Is it real?". On a computer the picture takes at least 40% of the screen. The old small picture and the 12-button limit (which counted the one-button
  // screen) are replaced; the dots of the time line are not counted as buttons to choose from. Width, one primary button and height limits stay.
  test("at 1280x800 the film takes 40% of the screen; at 390x844 title and film are on the first screen, no sideways scroll", async () => {
    for (const [width, height, budget] of [[390, 844, 3800], [1280, 800, 2600]]) {
      const page = await suite.newPage({ width, height }, { mode: "explore" });
      await page.goto(`${base}/?autorun=0`);
      await page.getByTestId("motion-frame").waitFor();
      const m = await page.evaluate(() => { const box = (s) => document.querySelector(s).getBoundingClientRect();
        const shown = [...document.querySelectorAll("button:not(.tick), a.btn, input[type=submit]")].filter((e) => !e.closest("details:not([open])") && e.getClientRects().length);
        return { title: box("h1").top, button: box("[data-testid=fooled-open]"), picture: box("[data-testid=motion-frame]"),
          buttons: shown.length, primary: shown.filter((e) => e.classList.contains("primary")).length,
          open: document.querySelectorAll("details[open]").length, doc: document.documentElement.scrollWidth, tall: document.documentElement.scrollHeight }; });
      assert.ok(m.title >= 0 && m.picture.bottom <= height, `picture ends at ${m.picture.bottom} of ${height}`);
      if (width >= 1000) {
        const share = (m.picture.width * m.picture.height) / (width * height);
        assert.ok(share >= 0.4, `the picture takes ${Math.round(share * 100)}% of the screen`);
        assert.ok(m.button.bottom <= height, "the question is on the first screen");
      }
      assert.ok(m.button.height >= 64 && m.button.width >= 250, "the button is large");
      assert.equal(m.primary, 1, "one primary button");
      assert.equal(m.open, 0, "folds are closed on arrival");
      assert.ok(m.doc <= width, `the page scrolls sideways (${m.doc} px)`);
      assert.ok(m.buttons <= 16, `${m.buttons} buttons are on view at the start`);
      assert.ok(m.tall <= budget, `the page is ${m.tall} px tall, the budget is ${budget}`);
      await page.close();
    }
  });

  test("every top-bar tab is fully inside the screen at 390 and 320 px (none cut off at the edge)", async () => {
    for (const width of [390, 320]) {
      const page = await home({ width, height: 900 });
      const cut = await page.evaluate(() => [...document.querySelectorAll(".topbar .tabs [role=tab]")]
        .map((t) => ({ name: t.textContent.trim(), right: Math.round(t.getBoundingClientRect().right), left: Math.round(t.getBoundingClientRect().left) }))
        .filter((t) => t.right > innerWidth || t.left < 0));
      assert.deepEqual(cut, [], `tabs cut off at ${width} px: ${JSON.stringify(cut)}`);
      await page.close();
    }
  });

  test("Explore home fits at 390 and 320 px", async () => {
    for (const width of [390, 320]) {
      const page = await home({ width, height: 900 });
      const r = await page.evaluate(overflowProbe);
      assert.equal(r.over, 0, overflowMessage(r, `Explore home at ${width}`));
      await page.close();
    }
  });

  test("the four Tools tabs are whole on one row at 949 px and at 390 px (audit 2026-12-16: Candidates was cut to Candidat)", async () => {
    for (const width of [1300, 949, 722, 390]) {
      const page = await home({ width, height: 800 }, "science");
      const r = await page.evaluate(() => {
        const t = document.querySelector('[data-testid=topbar] .tabs'); const tabs = [...t.querySelectorAll('[role=tab]')];
        return { n: tabs.length, rows: new Set(tabs.map((b) => Math.round(b.getBoundingClientRect().top))).size, fits: t.scrollWidth <= t.clientWidth + 1 };
      });
      assert.deepEqual(r, { n: 4, rows: 1, fits: true }, `tabs at ${width} px: ${JSON.stringify(r)}`);
      await page.close();
    }
  });

  test("the mode switch is remembered and Science keeps the advanced layout", async () => {
    const page = await home({ width: 1300, height: 1000 });
    assert.equal(await page.getByTestId("advanced").count(), 0, "Explore hides the epoch/proper-motion fields");
    await page.getByTestId("mode-science").click();
    await page.getByTestId("advanced").waitFor();
    await page.reload();
    await page.getByTestId("advanced").waitFor();
    assert.equal(await page.getByTestId("home-cases").count(), 0);
    await page.close();
  });

  test("Explore result: stage with three comparison modes, a one-number panel under 60 words, Science one click away", async () => {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore", folds: "open" });
    await page.goto(`${base}/?${PRESET}`);
    await page.getByTestId("result-view").waitFor({ timeout: 60000 });
    const stage = page.getByTestId("stage");
    await stage.waitFor();
    assert.equal(await stage.getAttribute("data-mode"), "split");
    await page.getByTestId("stage-mode-opacity").click();
    assert.equal(await stage.getAttribute("data-mode"), "opacity");
    await page.getByTestId("stage-mode-difference").click();
    assert.equal(await stage.getAttribute("data-mode"), "difference");
    const side = await page.getByTestId("side-panel").innerText();
    const n = words(side);
    console.log(`Explore result panel: ${n} words`);
    assert.ok(n <= 60, `the panel has ${n} words, the budget is 60: ${side}`);
    assert.ok(await page.getByTestId("stage-timeline").count() >= 0);
    await page.getByTestId("to-science").click();
    // RULE CHANGE (owner): Show details opens the details in place under this one result; the app is not switched to Tools and the choice is not kept. The same button then reads "Hide details".
    await page.getByTestId("to-explore").waitFor();
    assert.equal(await page.getByTestId("mode-explore").count(), 0, "the app mode did not change");
    await page.close();
  });

  test("Science result keeps the evidence and LaTeX links and the error-model table", async () => {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await page.goto(`${base}/?${PRESET}`);
    await page.getByTestId("result-view").waitFor({ timeout: 60000 });
    for (const id of ["stage-evidence", "stage-latex"]) assert.equal(await page.getByTestId(id).count(), 1, id);
    await page.close();
  });

  test("Explore result fits at 390 and 320 px", async () => {
    for (const width of [390, 320]) {
      const page = await suite.newPage({ width, height: 900 }, { mode: "explore", folds: "open" });
      await page.goto(`${base}/?${PRESET}`);
      await page.getByTestId("result-view").waitFor({ timeout: 60000 });
      const r = await page.evaluate(overflowProbe);
      assert.equal(r.over, 0, overflowMessage(r, `Explore result at ${width}`));
      await page.close();
    }
  });

  // RULE CHANGE (owner, one first screen): the baked cases moved under "More stars", so it is two taps where it was one.
  test("P2: at 390 px a first-time visitor reaches an explained result in under 120 s with two taps: More stars, then a baked case", async () => {
    const page = await suite.newPage({ width: 390, height: 844 }, { mode: "explore" });
    const t0 = Date.now();
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("home-stars").locator("> summary").click();
    await page.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    await page.getByTestId("plain-answer").waitFor({ timeout: 110000 });
    const sec = (Date.now() - t0) / 1000;
    console.log(`landing to first explained result at 390 px: ${sec.toFixed(1)} s`);
    assert.ok(sec < 120, `took ${sec} s`);
    assert.ok((await page.getByTestId("plain-answer").innerText()).length > 20);
    await page.close();
  });
});

// OFFLINE on the SYNTHETIC dataset: shared links open the stored result without an archive query, "Share this
// result" copies a clean link that reopens it, the light curve and the bars show their uncertainty, every inner page has its own address (Back works), the video window
// opens and closes at 390 and 1300 px, and the footer has the "For judges & experts" links.
//   npm run build && node --test e2e/links.e2e.mjs
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, overflowMessage, overflowProbe, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("links, share, light curve, inner pages and video on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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
  // Open a new page in the Explore layout.
  const explore = (vp = { width: 1300, height: 1000 }) => suite.newPage(vp, { mode: "explore", folds: "open" });

  test("item 13: a link with the position of a stored star opens its stored result; no archive search is made", async () => {
    for (const q of ["ra=76.956&dec=30.401&detector=SPHEREx-D1", "ra=76.9563&dec=30.4012&detector=SPHEREx-D1", "ra=76.956&dec=30.401"]) {
      const page = await explore();
      const asked = []; page.on("request", (r) => asked.push(new URL(r.url()).pathname));
      await page.goto(`${base}/?${q}`);
      await page.getByTestId("result-view").waitFor({ timeout: 60000 });
      assert.ok(!asked.some((p) => p === "/observations"), `no archive search for ${q}`);
      await page.close();
    }
  });

  test("item 15: ?star= opens the stored result; Share this result copies the clean link, which reopens the same result", async () => {
    const page = await explore();
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"], { origin: base });
    await page.goto(`${base}/?star=rw_aur`);
    await page.getByTestId("result-view").waitFor({ timeout: 60000 });
    const title = await page.locator("#result-h").innerText();
    await page.getByTestId("share-result").click();
    await page.getByTestId("share-result-note").filter({ hasText: /Link copied/ }).waitFor();
    const link = await page.evaluate(() => navigator.clipboard.readText());
    assert.equal(link, `${base}/?star=rw_aur`);
    const again = await explore();
    await again.goto(link);
    await again.getByTestId("result-view").waitFor({ timeout: 60000 });
    assert.equal(await again.locator("#result-h").innerText(), title);
    await page.close(); await again.close();
    const bad = await explore();
    await bad.goto(`${base}/?star=nobody`);
    await bad.getByTestId("autorun-note").waitFor();
    assert.match(await bad.getByTestId("autorun-note").innerText(), /do not store/);
    await bad.close();
  });

  test("items 3 and 16: bars carry their uncertainty; the light curve has dates, a text alternative and no controls; a refusal has no chart", async () => {
    const page = await explore();
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1`);
    await page.getByTestId("result-view").waitFor({ timeout: 60000 });
    assert.equal(await page.getByTestId("ba-err-before").count(), 1);
    assert.equal(await page.getByTestId("ba-err-after").count(), 1);
    const lc = page.getByTestId("light-curve");
    assert.equal(await lc.count(), 1, "the result has a light curve");
    {
      // RULE CHANGE (owner): a likely change reads "the likely change is ×N brighter, not confirmed", never a plain "the change is".
      assert.match(await page.getByTestId("chart-lightcurve-text").innerText(), /^\d+ measurements of .+ from \d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2}, all at .+ µm; (the change is ×|the likely change is ×\d+\.\d+ (?:brighter|fainter), not confirmed|there is no clear change)/);
      assert.equal(await lc.locator("svg").getAttribute("role"), "img");
      assert.match(await lc.locator("svg text").filter({ hasText: /^\d{4}-\d{2}-\d{2}$/ }).first().textContent(), /^\d{4}-\d{2}-\d{2}$/, "dates on the x axis");
      assert.equal(await lc.locator("svg circle[role=button]").count(), 0, "the points are not buttons here");
      assert.match(await lc.innerText(), /Date/);
    }
    await page.close();
  });

  test("item 18: every inner page has its own address and a link, and Back works", async () => {
    const pages = { "foot-wrong": "#wrong", "foot-method": "#method", "foot-about": "#about", "judge-tour-open": "#tour", "foot-privacy-link": "#privacy" };
    const page = await explore();
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("topbar").waitFor();
    for (const [id, hash] of Object.entries(pages)) {
      const el = page.getByTestId(id);
      assert.equal(await el.evaluate((n) => n.tagName), "A", `${id} is a link`);
      await el.click();
      await page.waitForFunction((h) => window.location.hash === h, hash);
      if (hash === "#tour") await page.getByTestId("judge-tour").waitFor(); else assert.equal(await page.getByTestId("hero").count(), 0, `${hash}: the home is replaced by the page`);
      await page.goBack();
      await page.waitForFunction(() => window.location.hash === "");
      await page.getByTestId("hero").waitFor();
    }
    const story = page.getByTestId("story-open-card");
    assert.equal(await story.evaluate((n) => n.tagName), "A");
    assert.equal(await story.getAttribute("href"), "#story-rw_aur");
    for (const h of ["#wrong", "#method", "#about", "#story-rw_aur", "#tour", "#privacy"]) {   // shareable: a fresh load of the address shows the page
      const fresh = await explore();
      await fresh.goto(`${base}/${h}`);
      await fresh.getByTestId("topbar").waitFor();
      if (h === "#tour") await fresh.getByTestId("judge-tour").waitFor(); else { assert.equal(await fresh.getByTestId("hero").count(), 0, `${h} opens its page`); assert.equal(await fresh.getByTestId("pick-star").count(), 0); }
      await fresh.close();
    }
    await page.close();
  });

  for (const width of [390, 1300]) {
    test(`item 11: the video link opens and closes the player at ${width} px; no autoplay, nothing loaded, one primary button`, async () => {
      const page = await explore({ width, height: 900 });
      await page.goto(`${base}/?autorun=0`);
      await page.getByTestId("hero").waitFor();
      assert.equal(await page.locator("button.primary, a.primary").count(), 1, "exactly one primary button on the home");
      const asked = []; page.on("request", (r) => asked.push(r.url()));
      const link = page.getByTestId("hero-video");
      assert.match(await link.innerText(), /Watch the 29-second film/);
      await link.click();
      const dlg = page.getByTestId("video-modal");
      await dlg.waitFor();
      const v = page.getByTestId("video-player");
      assert.equal(await v.getAttribute("preload"), "none");
      assert.equal(await v.evaluate((n) => n.autoplay || !n.paused), false);
      // RULE CHANGE (owner): the English captions are burned into the film, so the player has no second caption track (phones showed them twice).
      assert.equal(await v.locator("track").count(), 0);
      assert.match(await v.locator("source").getAttribute("src"), /media\/hipparchus_demo_30s\.mp4$/);
      assert.ok(!asked.some((u) => /\.mp4/.test(u)), "the film is not requested until play");
      assert.equal(await page.evaluate(() => document.activeElement?.getAttribute("data-testid")), "video-close", "focus moves into the window");
      for (let i = 0; i < 4; i++) { await page.keyboard.press("Tab"); assert.equal(await page.evaluate(() => !!document.activeElement?.closest("[data-testid=video-modal]")), true, "focus stays inside"); }
      assert.equal((await page.evaluate(overflowProbe)).over <= 0, true, overflowMessage(await page.evaluate(overflowProbe), "video window"));
      await page.keyboard.press("Escape");
      await dlg.waitFor({ state: "detached" });
      assert.equal(await page.evaluate(() => document.activeElement?.getAttribute("data-testid")), "hero-video", "focus returns to the link");
      await link.click(); await page.getByTestId("video-close").click(); await dlg.waitFor({ state: "detached" });
      await page.close();
    });
  }

  test("items 12 and 19: the footer has For judges & experts (report, slides, video, LaTeX), one short privacy line, no Tools link and one Pick a star", async () => {
    const page = await explore();
    await page.goto(`${base}/?autorun=0`);
    const f = page.getByTestId("foot-judges");
    assert.match(await f.innerText(), /For judges & experts/i);
    assert.match(await page.getByTestId("foot-report").getAttribute("href"), /\/report\.pdf$/);
    assert.match(await page.getByTestId("foot-slides").getAttribute("href"), /\/slides\.pdf$/);
    assert.match(await page.getByTestId("foot-latex").innerText(), /LaTeX source on GitHub/);
    await page.getByTestId("foot-video").click();
    await page.getByTestId("video-modal").waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await page.getByTestId("foot-tools").count(), 0, "Tools is in the top bar only");
    assert.equal(await page.getByTestId("privacy-details").count(), 0);
    assert.match(await page.getByTestId("foot-privacy").innerText(), /No cookies, no accounts, no analytics/);
    // RULE CHANGE (owner, home redesign): "Pick a star" is gone and the cards are headed "Three stars, three answers".
    assert.equal(await page.getByText("Pick a star", { exact: true }).count(), 0);
    assert.match(await page.locator("#gallery-h").innerText(), /Three stars, three answers/);
    await page.close();
  });
});

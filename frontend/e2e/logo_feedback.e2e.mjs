// The logo is a link home from every view (owner, 2026-12-14), and the feedback links appear only when the form address is set. OFFLINE, SYNTHETIC dataset.
//   npm run build && node --test e2e/logo_feedback.e2e.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, overflowMessage, overflowProbe, required, startSuite } from "./harness.mjs";

const missing = missingPrerequisite();
const demoDir = missing ? null : makeSyntheticDataset();
const CONFIG = JSON.parse(readFileSync(fileURLToPath(new URL("../src/feedbackConfig.json", import.meta.url)), "utf8"));
const ON = /^https:\/\//.test(CONFIG.FEEDBACK_FORM_URL.trim());

describe("logo home link and feedback links (SYNTHETIC offline dataset)", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base;
  before(async () => {
    if (missing) throw new Error(`prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic: true,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
    ({ base } = suite);
  });
  after(async () => { await suite?.stop(); });

  const home = async (viewport, mode = "explore") => {
    const page = await suite.newPage(viewport, { mode });
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("topbar").waitFor();
    return page;
  };
  const openRw = async (page) => {
    await page.getByTestId("case-rw_aur").getByRole("button", { name: /Open/ }).click();
    await page.getByTestId("plain-answer").waitFor({ timeout: 60000 });
  };
  const isFrontDoor = async (page) => {
    await page.getByTestId("pick-star").waitFor({ timeout: 10000 });
    assert.equal(await page.getByTestId("plain-answer").count(), 0, "no result is left on the front door");
    assert.equal(await page.getByTestId("mode-explore").count(), 0, "the front door is the simple one (RULE CHANGE 2026-12-15: no switch, the Simple view button exists only in Tools)");
    assert.equal(new URL(page.url()).hash, "", "no tab in the address");
  };

  for (const [w, h] of [[390, 844], [1300, 900]]) {
    // RULE CHANGE (owner 2026-12-15, audit L10): the accessible name starts with the visible text (WCAG 2.5.3), so it is now 'AI-generated HIPPARCHUS by AETHENOVA, home'.
    test(`the logo is a keyboard-reachable link named 'AI-generated HIPPARCHUS by AETHENOVA, home' at ${w} px`, async () => {
      const page = await home({ width: w, height: h });
      const a = page.getByTestId("brand-home");
      assert.equal(await a.getAttribute("aria-label"), "AI-generated HIPPARCHUS by AETHENOVA, home");
      assert.equal(await a.evaluate((n) => n.tagName), "A");
      assert.ok(await a.getAttribute("href"), "a real href, so it also works in a new tab");
      await page.keyboard.press("Tab");           // skip link
      await page.keyboard.press("Tab");           // the logo is the next stop
      assert.equal(await page.evaluate(() => document.activeElement?.getAttribute("data-testid")), "brand-home");
      assert.equal(await page.getByRole("link", { name: "AI-generated HIPPARCHUS by AETHENOVA, home" }).count(), 1);
      await page.close();
    });

    test(`each of the three parts of the lockup (symbol, HIPPARCHUS, by AETHENOVA) is inside the one home link and returns to the front door at ${w} px`, async () => {   // owner 2026-12-15 (A3b)
      const page = await home({ width: w, height: h });
      await page.evaluate(() => { window.__noReload = "same page"; });
      for (const part of [".logo-mark-wrap", ".wordmark-wrap", ".by-wrap"]) {
        assert.equal(await page.locator(`[data-testid=brand-home] ${part}`).count(), 1, `${part} is inside the link`);
        await openRw(page);
        await page.locator(`[data-testid=brand-home] ${part}`).click();
        await isFrontDoor(page);
        assert.equal(await page.evaluate(() => window.__noReload), "same page", `${part}: the page reloaded`);
      }
      await page.close();
    });

    test(`the logo returns to the front door from a result, Science, another tab and the judge tour, without reloading, at ${w} px`, async () => {
      const page = await home({ width: w, height: h });
      await page.evaluate(() => { window.__noReload = "same page"; });
      const back = async (why) => {
        await page.getByTestId("brand-home").click();
        await isFrontDoor(page);
        assert.equal(await page.evaluate(() => window.__noReload), "same page", `the page reloaded (${why})`);
        const o = await page.evaluate(overflowProbe);
        assert.ok(o.over <= 1, overflowMessage(o, `front door after the logo click (${why})`));
      };
      // 1. a result
      await openRw(page);
      await back("result");
      // 2. Science view and its result
      await page.getByTestId("mode-science").click();
      await page.getByTestId("brand-home").click();
      await isFrontDoor(page);
      await page.getByTestId("mode-science").click();   // RULE CHANGE (2026-12-15): the tabs live behind Tools
      // 3. another tab
      await page.getByRole("tab", { name: "Candidates" }).click();
      assert.equal(new URL(page.url()).hash, "#candidates");
      await back("candidates tab");
      // 4. the judge tour
      await page.getByTestId("judge-tour-open").click();
      await page.getByTestId("judge-tour").waitFor();
      await page.getByTestId("brand-home").click();
      await isFrontDoor(page);
      assert.equal(await page.getByTestId("judge-tour").count(), 0, "the tour is closed");
      assert.equal(await page.evaluate(() => window.__noReload), "same page");
      await page.close();
    });
  }

  test("feedback: hidden everywhere while the form address is empty; with an address the links carry the star and the answer", async () => {
    const page = await home({ width: 390, height: 844 });
    const all = () => page.locator('[data-testid="foot-feedback"], [data-testid="tour-feedback"], [data-testid="result-feedback"], [data-testid="feedback-yes"], [data-testid="feedback-no"]');
    const anyFormLink = () => page.locator('a[href*="forms"], a:has-text("Give feedback")');
    if (!ON) {
      assert.equal(await anyFormLink().count(), 0, "home/footer: no feedback link while the address is empty");
      await page.getByTestId("judge-tour-open").click();
      for (let i = 0; i < 4; i++) await page.getByTestId("tour-next").click();
      assert.equal(await all().count(), 0, "tour end: nothing");
      assert.equal(await anyFormLink().count(), 0);
      await page.getByTestId("tour-exit").click();
      await openRw(page);
      assert.equal(await all().count(), 0, "result: nothing, and no dead 'Was this answer clear?' text");
      assert.doesNotMatch(await page.evaluate(() => document.body.innerText), /Was this answer clear|Give feedback|Opens a Google Form/);
    } else {
      const foot = page.getByTestId("foot-feedback");
      assert.equal(await foot.count(), 1);
      assert.match(await foot.innerText(), /Give feedback \(2 min\)/);
      assert.equal(await foot.getAttribute("target"), "_blank");
      assert.match(await foot.getAttribute("rel"), /noopener/);
      await page.getByTestId("judge-tour-open").click();
      for (let i = 0; i < 4; i++) await page.getByTestId("tour-next").click();
      assert.equal(await page.getByTestId("tour-feedback").count(), 1);
      await page.getByTestId("tour-exit").click();
      await openRw(page);
      const answer = (await page.getByTestId("plain-answer").innerText()).trim();
      assert.match(await page.getByTestId("result-feedback").innerText(), /Was this answer clear\? Yes \/ No[\s\S]*Opens a Google Form\. Optional; no data is stored by this app\./);
      for (const [id, clear] of [["feedback-yes", "Yes"], ["feedback-no", "No"]]) {
        const href = await page.getByTestId(id).getAttribute("href");
        const q = new URL(href).searchParams;
        if (CONFIG.entry_star) assert.match(q.get(`entry.${CONFIG.entry_star.replace(/^entry\./, "")}`), /RW Aur/);
        if (CONFIG.entry_answer) { const a = q.get(`entry.${CONFIG.entry_answer.replace(/^entry\./, "")}`); assert.ok(a.length <= 300); assert.equal(a, answer.length <= 300 ? answer : a); }
        if (CONFIG.entry_clear) assert.equal(q.get(`entry.${CONFIG.entry_clear.replace(/^entry\./, "")}`), clear);
        assert.equal(await page.getByTestId(id).getAttribute("target"), "_blank");
      }
    }
    await page.close();
  });
});

// "Save this result" is one click away at 390 and 1300 px, opens a one-page print view (A4) with the plain verdict, the two photos,
// the key numbers, the source, the method line and the disclaimer, and the other formats are offered under "More formats". OFFLINE on the SYNTHETIC dataset.
//   npm run build && node --test e2e/save.e2e.mjs
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("Save this result on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Run the same checks at phone and desktop width.
  for (const width of [390, 1300]) {
    test(`the print view opens in one click at ${width} px and fits one A4 page`, async () => {
      const page = await suite.newPage({ width, height: 900 }, { mode: "explore", folds: "open" });
      await page.context().addInitScript(() => { window.print = () => { window.__printed = (window.__printed || 0) + 1; }; });   // a headless browser cannot show the print dialog; count the call instead
      await page.goto(`${base}/?star=rw_aur`);
      await page.getByTestId("result-view").waitFor({ timeout: 60000 });
      const btn = page.getByTestId("save-result");
      await btn.scrollIntoViewIfNeeded();
      const b = await btn.boundingBox();
      assert.ok(b && b.x >= 0 && b.x + b.width <= width + 1, `save button not usable: ${JSON.stringify(b)}`);
      const heading = (await page.locator("#result-h").innerText()).trim();
      const [pop] = await Promise.all([page.context().waitForEvent("page"), btn.click()]);
      await pop.waitForLoadState("load");
      await pop.waitForTimeout(800);
      const text = await pop.evaluate(() => document.body.innerText);
      assert.ok(text.includes(heading), `the print view carries the result heading: ${heading}`);
      assert.match(text, /Method: the frozen pair check\./);
      assert.match(text, /Not NASA/);
      assert.match(text, /How to cite/);
      assert.equal(await pop.locator(".ph img").count(), 2, "two photos");
      assert.ok((await pop.evaluate(() => window.__printed)) >= 1, "the print view asks the browser to print by itself");
      const pdf = await pop.pdf({ format: "A4", printBackground: true });
      const pages = (pdf.toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
      assert.equal(pages, 1, `the print view is ${pages} pages`);
      await pop.close(); await page.close();
    });
  }

  test("More formats offers text, table, LaTeX and the evidence file; the text file has the verdict", async () => {
    const page = await suite.newPage({ width: 390, height: 900 }, { mode: "explore", folds: "open" });
    await page.goto(`${base}/?star=rw_aur`);
    await page.getByTestId("result-view").waitFor({ timeout: 60000 });
    await page.getByTestId("more-formats").locator("summary").click();
    for (const id of ["save-txt", "save-csv", "save-tex", "save-json"]) assert.equal(await page.getByTestId(id).count(), 1, id);
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId("save-txt").click()]);
    const path = await dl.path();
    const body = (await import("node:fs")).readFileSync(path, "utf8");
    assert.match(body, /Method: the frozen pair check\./);
    assert.match(body, /Not NASA/);
    await page.close();
  });

  // "Be the astronomer" reaches the answer in two taps, can be skipped for good, and the footer has "For teachers".
  test("Be the astronomer: guess then answer in two taps; Skip hides it and the choice is remembered; footer links the classroom PDF", async () => {
    const page = await suite.newPage({ width: 390, height: 900 }, { mode: "explore", folds: "open" });
    await page.goto(`${base}/`);
    // RULE CHANGE (owner, home redesign): the game is inside a closed box, opened here before each look.
    const open = () => page.getByTestId("play-guess").locator("> summary").click();
    const box = page.getByTestId("astronomer");
    await open();
    await box.waitFor();
    await page.getByTestId("astro-guess").first().click();
    assert.match(await page.getByTestId("astro-answer").innerText(), /\S/);
    await page.reload();
    await open();
    await page.getByTestId("astro-skip").waitFor();
    await page.getByTestId("astro-skip").click();
    await page.reload();
    await page.getByTestId("home-cases").waitFor();
    await open();
    await page.getByTestId("surprise-me").waitFor();
    assert.equal(await page.getByTestId("astronomer").count(), 0, "skipped for good");
    const a = page.getByTestId("foot-classroom");
    assert.match(await a.getAttribute("href"), /classroom\.pdf$/);
    await page.close();
  });

  // RULE CHANGE (sky film; the video-first phone layout was approved by the owner): the film is now first on the home page, so at 390x844 the first gallery card cannot also start above the fold.
  // The rule "something to look at is above the fold" is kept, for the film's picture.
  // RULE CHANGE (owner, one first screen): the picture above the fold is now the first screen's SPHEREx picture; the film follows it.
  // RULE CHANGE (owner, final order parts A and C): the first screen is the film itself; on arrival it is Barnard's Star from 1950, so the picture is a real
  // survey picture, not always a SPHEREx one.
  test("M16: at 390 x 844 a real sky picture starts above the fold", async () => {
    const page = await suite.newPage({ width: 390, height: 844 }, { mode: "explore", folds: "open" });
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("motion-frame").waitFor();
    const top = await page.getByTestId("motion-frame").evaluate((n) => n.getBoundingClientRect().top);
    assert.ok(top < 600, `the picture starts at ${Math.round(top)} px, too low on the first screen`);
    assert.equal(await page.getByTestId("home-cases").locator("article.case").count() > 0, true, "the gallery is still on the page");
    await page.close();
  });
});

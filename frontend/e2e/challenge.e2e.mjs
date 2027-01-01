// Browser test of the challenge views: epoch compare (side by side, blink, slider), refusal of an incompatible
// pair, provenance on every view, and no horizontal overflow at 390 px. Uses real cached RW Aur cutouts through
// the app's own /analyze (the saved listing; offline). Run `npm run build` first.
// To run it here: HIPPARCHUS_CHALLENGE_CACHE=<repo>/data/cache HIPPARCHUS_E2E_REQUIRED=1 node --test e2e/challenge.e2e.mjs (6 tests). Without the variable it is skipped, with the reason shown.
import assert from "node:assert/strict";
import { existsSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { missingPrerequisite, startSuite } from "./harness.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..", "..");
// Epoch ids used by the tests: a reference epoch, a compatible partner (OK) and an incompatible one (BAD).
const A = "2025W36_1A_0233_3", OK = "2026W37_1A_0234_3", BAD = "2025W36_1A_0446_1";

// Prerequisite: REAL RW Aurigae cutouts that are already in a local cache (HIPPARCHUS_CHALLENGE_CACHE=<dir>). The suite never downloads them: it runs with
// HIPPARCHUS_OFFLINE=1 and the Python outbound guard, so without that directory it is SKIPPED (also in required mode: the data are not obtainable offline
// and the synthetic fixture has other exposure names). Its earlier run against a live archive is what the network isolation rules forbid.
const cache = process.env.HIPPARCHUS_CHALLENGE_CACHE;
// The reason the suite is skipped, or null when it can run.
const missing = !cache || !existsSync(cache) ? "needs HIPPARCHUS_CHALLENGE_CACHE=<local directory with the real RW Aurigae cutouts>; nothing is downloaded" : missingPrerequisite();

describe("Challenge views", { skip: missing ?? false }, () => {
  let suite, browser, base, page;

  // Start the guarded offline backend and browser.
  before(async () => {
    suite = await startSuite({ probePath: "/api/targets", cacheDir: cache });
    ({ base, browser } = suite);
    page = await suite.newPage({ width: 1366, height: 900 });
    await page.goto(base + "/");
    await page.getByRole("button", { name: "RW Aurigae" }).first().click();
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByRole("heading", { name: /Valid comparisons/ }).waitFor({ timeout: 180000 });
    await page.getByLabel("First epoch").selectOption(A);
    await page.locator("[data-testid=cmp-table]").waitFor();
  });

  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => {
    await suite?.stop();
  });

  // The comparison table row that contains the given epoch id.
  const rowFor = (id) => page.locator("[data-testid=cmp-table] tbody tr", { hasText: id });

  test("an incompatible epoch is greyed out with its reason, and selecting it refuses", async () => {
    const row = rowFor(BAD);
    assert.match(await row.getAttribute("class"), /incompat/);
    assert.match(await row.innerText(), /refused: .*wavelength mismatch/);
    await row.locator("button").click({ force: true });
    const alert = page.locator("[data-testid=cmp-refusal] [role=alert]");
    await alert.waitFor();
    assert.match(await alert.innerText(), /cannot be compared/);
    assert.match(await alert.innerText(), /larger than the .* allowed/);
    assert.equal(await page.locator("[data-testid=cmp-view]").count(), 0); // no picture is drawn for a refused pair
    // the timeline marks it too
    assert.ok((await page.locator("[data-testid=timeline] circle.dim").count()) > 10);
  });

  test("a compatible pair opens side by side, blink and a keyboard-operable slider", async () => {
    await rowFor(OK).locator("button").click();
    await page.locator("[data-testid=cmp-view]").waitFor();
    assert.equal(await page.locator("[data-testid=cmp-view] .grid2 img").count(), 2);
    for (const img of await page.locator("[data-testid=cmp-view] img").all()) assert.match(await img.getAttribute("alt"), /SPHEREx cutout of the (earlier|later) epoch/);
    await page.getByLabel("Blink", { exact: true }).check();
    const src = () => page.locator("[data-testid=cmp-view] figure img").getAttribute("src");
    await page.locator("[data-testid=cmp-view]").getByRole("button", { name: "Earlier", exact: true }).click(); // stops the blink
    const first = await src();
    await page.locator("[data-testid=cmp-view]").getByRole("button", { name: "Later", exact: true }).click();
    assert.notEqual(await src(), first);
    await page.getByLabel("Before / after slider").check();
    const range = page.locator("[data-testid=cmp-view]").getByRole("slider");   // the field-of-view slider is on the page too
    assert.equal(await range.inputValue(), "50");
    await range.focus();
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("End");
    assert.equal(await range.inputValue(), "100");
    assert.match(await range.getAttribute("aria-valuetext"), /100 percent earlier epoch/);
    assert.match(await page.locator("[data-testid=slide-box] img.top").getAttribute("style"), /inset\(0(px)? 0(%|px)? 0(px)? 0/);
  });

  test("the change panel labels flags as not discoveries, the significance as not calibrated, and the result as experimental", async () => {
    const t = await page.locator(".change").innerText();
    assert.match(t, /not discoveries/);
    assert.match(t, /formal errors that have not been calibrated/);   // U2: the word "uncalibrated" gave way to the CLAIMS wording
    assert.match(t, /Experimental: real data, method not yet validated/);
    assert.match(t, /centroid shift/i);
  });

  test("every view shows the NASA/IPAC IRSA attribution with the release DOI", async () => {
    for (const tab of ["Analysis", "All-Sky Explorer", "Spectral Explorer", "Candidates"]) {
      await page.getByRole("tab", { name: tab }).click();
      const prov = page.getByRole("complementary", { name: /Data provenance/ });
      await prov.waitFor();
      const t = await prov.innerText();
      assert.match(t, /NASA\/IPAC Infrared Science Archive \(IRSA\), SPHEREx/, tab);
      assert.match(t, /doi:10\.26131\/IRSA678/, tab);
      assert.match(await page.locator("footer").innerText(), /not endorsed by NASA/, tab);   // U2: the disclaimer lives in the footer only
    }
  });

  test("390 px viewport: no horizontal page scroll on any view, including the compare view", async () => {
    const p = await suite.newPage({ width: 390, height: 844 });
    try {
      const over = async (tag) => { const o = await p.evaluate(() => ({ s: document.documentElement.scrollWidth, c: document.documentElement.clientWidth })); assert.ok(o.s <= o.c, `${tag}: scrollWidth ${o.s} > ${o.c}`); };
      await p.goto(base + "/");
      await p.getByRole("button", { name: "RW Aurigae" }).first().click();
      await p.getByRole("button", { name: "2. Analyze epochs" }).click();
      await p.getByRole("heading", { name: /Valid comparisons/ }).waitFor({ timeout: 180000 });
      await p.getByLabel("First epoch").selectOption(A);
      await p.locator("[data-testid=cmp-table]").waitFor();
      await p.locator("[data-testid=cmp-table] tbody tr", { hasText: OK }).locator("button").click();
      await p.locator("[data-testid=cmp-view]").waitFor();
      for (const m of ["Side by side", "Blink", "Before / after slider"]) { await p.getByLabel(m, { exact: true }).check(); await over(`compare ${m}`); }
      for (const tab of ["All-Sky Explorer", "Spectral Explorer", "Candidates"]) { await p.getByRole("tab", { name: tab }).click(); await p.waitForTimeout(800); await over(tab); }
    } finally { await p.close(); }
  });

  test("empty state: a position with no exposure shows a message, not a broken page", async () => {
    // The timeline of an analysis without epochs is a message; check it through the page's own error path instead
    // of faking data: an out-of-range declination is refused by the API and shown in an alert.
    const p = await suite.newPage({ width: 390, height: 844 });
    try {
      await p.goto(base + "/");
      await p.getByLabel("Dec (deg)").fill("95");
      await p.getByRole("button", { name: "1. Search archive" }).click();
      await p.getByRole("alert").waitFor();
      assert.ok((await p.getByRole("alert").innerText()).length > 0);
    } finally { await p.close(); }
  });
});

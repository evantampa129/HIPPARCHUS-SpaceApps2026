// Browser-level test of the Candidates tab. It starts its own backend (hipparchus.serve:app, which serves
// the built page from frontend/dist) on a free port, so run `npm run build` first.
//   npm run test:e2e
// A Chromium/Chrome is looked for in HIPPARCHUS_CHROME, the system, and the Playwright cache. If none is
// found the tests are SKIPPED with that reason (nothing is downloaded). Real failures are never skipped.
import assert from "node:assert/strict";
import { existsSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..", "..");
// Ids of the two development candidates.
const C1 = "hc-6f2e8ca680bf", C2 = "hc-8df9b490a668"; // the two development candidates

// The cutouts of the stamp inspector live in an unavailable cache, so this suite serves a SYNTHETIC dataset instead (generated deterministically by
// backend/scripts/synthetic_cutouts.py, labelled SYNTHETIC in every response, served only with HIPPARCHUS_OFFLINE=1). It never runs against real data.
const missing = missingPrerequisite();
// Start the guarded backend on a freshly generated synthetic dataset.
const startSynthetic = () => { const dir = makeSyntheticDataset(); return startSuite({ probePath: "/api/candidates", cacheDir: join(dir, "cache"), synthetic: true, env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(dir, "manifests") } }); };

describe("Candidates tab", { skip: required ? false : (missing ?? false) }, () => {
  let suite, browser, base, page;

  before(async () => {
    suite = await startSynthetic();
    ({ base, browser } = suite);
    page = await suite.newPage({ width: 1300, height: 1000 });
  });

  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => {
    await suite?.stop();
  });

  // The candidate ids shown in the table, in row order.
  const rowIds = () => page.locator("[data-testid=candidate-table] tbody tr td:first-child button").evaluateAll((els) => els.map((e) => e.textContent));

  test("list shows both candidates with status text and the notice", async () => {
    await page.goto(`${base}/#candidates`);
    await page.getByRole("heading", { name: "Candidate Explorer" }).waitFor();
    await page.getByRole("button", { name: C1 }).waitFor();
    assert.deepEqual((await rowIds()).sort(), [C1, C2].sort());
    const badges = await page.locator("[data-testid=candidate-table] tbody tr").evaluateAll((rs) => rs.map((r) => r.children[1].textContent));
    assert.equal(badges.length, 2);
    for (const b of badges) assert.match(b, /INCONCLUSIVE/); // text, not colour only
    assert.match(await page.locator("body").innerText(), /Candidates, not discoveries/);
    assert.doesNotMatch(await page.locator("body").innerText(), /\bdiscovery confirmed\b/i);
  });

  test("filtering by id text and by minimum measurements, and the link keeps the view", async () => {
    await page.getByLabel("Search candidate id").fill("8df9");
    assert.deepEqual(await rowIds(), [C2]);
    assert.match(await page.getByTestId("count").innerText(), /1 of 2/);
    assert.match(page.url(), /cq=8df9/);
    assert.match(page.url(), /#candidates$/);
    await page.getByLabel("Search candidate id").fill("");
    await page.getByLabel("Minimum number of measurements").fill("10");
    assert.deepEqual(await rowIds(), [C2]); // 84 measurements against 4
    await page.getByLabel("Minimum number of measurements").fill("999");
    await page.getByText("No candidate matches these filters.").waitFor();
    // reload on the same URL: the filter is restored
    await page.reload();
    await page.getByText("No candidate matches these filters.").waitFor();
    await page.getByRole("button", { name: "Reset" }).click();
    assert.equal((await rowIds()).length, 2);
    await page.getByLabel("Status filter").selectOption("INCONCLUSIVE");
    assert.equal((await rowIds()).length, 2);
    await page.getByLabel("Status filter").selectOption("");
  });

  test("sorting by significance and by id", async () => {
    await page.getByRole("button", { name: /Max \|nominal significance\|/ }).click(); // descending first
    assert.deepEqual(await rowIds(), [C1, C2]); // 10.09 before 3.50
    await page.getByRole("button", { name: /Max \|nominal significance\|/ }).click();
    assert.deepEqual(await rowIds(), [C2, C1]);
    assert.match(page.url(), /cso=significance/);
    await page.getByRole("button", { name: /^Candidate/ }).click();
    assert.deepEqual(await rowIds(), [C1, C2].sort());
    await page.getByRole("button", { name: "Reset" }).click();
  });

  test("detail: NOT_CALIBRATED, not-a-discovery notice, charts with a tooltip", async () => {
    await page.getByRole("button", { name: C2 }).click();
    await page.getByRole("heading", { name: `Evidence for ${C2}` }).waitFor();
    // The heading appears before the rest of the evidence has rendered, so we wait for the pieces we assert on instead of reading the page at once.
    await page.getByText(/NOT_CALIBRATED/).first().waitFor();
    await page.locator("figure").nth(2).waitFor();
    const text = await page.locator("body").innerText();
    assert.match(text, /NOT_CALIBRATED/);
    assert.match(text, /Candidates, not discoveries/);
    assert.match(text, /Not a discovery \(is_discovery = false\)/);
    assert.equal(await page.locator("figure").count(), 3);
    assert.match(text, /nominal significance, not calibrated/);
    assert.match(await page.getByTestId("cand-why").innerText(), /threshold of 5/);
    assert.match(await page.getByTestId("cand-checks").innerText(), /Negative controls against a rule fixed in advance: not run/);
    assert.match(await page.getByTestId("cand-next").innerText(), /Next step: .+/);
    const point = page.locator("figure").first().locator("[data-point]").first();
    await point.focus();
    assert.match(await page.locator("figure").first().locator("[data-tooltip]").innerText(), /nominal significance .* \(uncalibrated\)/);
    assert.match(await point.getAttribute("aria-label"), /Measurement 1/);
  });

  test("cutout inspector: a flag plane can be toggled and changes the picture", async () => {
    await page.getByTestId("stamp-canvas").waitFor();
    await page.getByTestId("flag-note").filter({ hasText: "not proof of an astrophysical event" }).waitFor();
    const shot = () => page.getByTestId("stamp-canvas").evaluate((c) => c.toDataURL());
    const before = await shot();
    const box = page.getByRole("checkbox", { name: /^TRANSIENT/ });
    assert.equal(await box.isChecked(), false);
    await box.check();
    assert.equal(await box.isChecked(), true);
    assert.notEqual(await shot(), before); // TRANSIENT has set pixels in this stamp
    await box.uncheck();
    assert.equal(await shot(), before);
    const c = page.getByTestId("stamp-canvas");
    await c.hover({ position: { x: 100, y: 100 } });
    assert.match(await page.getByTestId("pixel-readout").innerText(), /Pixel \(\d+, \d+\): .*Flags set:/);
  });
  test("charts: x tick labels are distinct plain decimals", async () => {
    const ticks = await page.locator("figure").first().locator("svg text").evaluateAll(
      (ts) => ts.filter((t) => t.getAttribute("text-anchor") === "middle" && /^-?[\d.e+]+$/.test(t.textContent)).map((t) => t.textContent));
    assert.ok(ticks.length >= 2, `x ticks: ${ticks}`);
    assert.ok(new Set(ticks).size > 1, `all x ticks identical: ${ticks}`);
    for (const t of ticks) assert.doesNotMatch(t, /e\+/);
  });

  test("flag planes: the last checkbox is reachable", async () => {
    const boxes = page.getByRole("checkbox");
    const last = page.locator(".cx-flags input[type=checkbox]").last();
    await last.scrollIntoViewIfNeeded();
    await last.waitFor({ state: "visible" });
    assert.ok(await last.isVisible());
    assert.ok((await boxes.count()) > 5);
  });

  test("390 px viewport: no horizontal page scroll on list and detail", async () => {
    const p = await suite.newPage({ width: 390, height: 844 });
    try {
      const over = () => p.evaluate(() => ({ s: document.documentElement.scrollWidth, c: document.documentElement.clientWidth }));
      await p.goto(`${base}/#candidates`);
      await p.getByRole("button", { name: C1 }).waitFor();
      let o = await over();
      assert.ok(o.s <= o.c, `list scrollWidth ${o.s} > clientWidth ${o.c}`);
      await p.getByRole("button", { name: C1 }).click();
      await p.getByRole("heading", { name: `Evidence for ${C1}` }).waitFor();
      await p.getByTestId("stamp-canvas").waitFor();
      o = await over();
      assert.ok(o.s <= o.c, `detail scrollWidth ${o.s} > clientWidth ${o.c}`);
    } finally { await p.close(); }
  });
});

// Regression (network isolation): the suite above runs with HIPPARCHUS_OFFLINE=1 and the Python outbound guard, and its browser aborts every
// non-local request. Earlier, without that, 3 of 8 tests timed out waiting for live cutouts and a run downloaded 47 IRSA cutouts. Here we prove
// that the stamps came from the SYNTHETIC fixture (labelled in the response) and that nothing tried to leave the machine.
describe("Candidates suite: no outbound attempts", { skip: required ? false : (missing ?? false) }, () => {
  let suite;
  before(async () => { suite = await startSynthetic(); });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  test("a full tour of list, detail and both candidates' stamps makes 0 outbound attempts, in the backend and in the browser", async () => {
    const page = await suite.newPage({ width: 1300, height: 1000 });
    await page.goto(`${suite.base}/#candidates`);
    for (const id of [C1, C2]) {
      await page.getByRole("button", { name: id }).click();
      await page.getByTestId("stamp-canvas").waitFor();
      assert.match(await page.getByTestId("flag-note").innerText(), /SYNTHETIC FIXTURE/);
      await page.goto(`${suite.base}/#candidates`);
    }
    const list = await (await fetch(`${suite.base}/api/candidates/${C1}/cutouts`)).json();
    assert.ok(list.cutouts.length >= 1);
    const stamp = await (await fetch(`${suite.base}/api/candidates/${C1}/cutouts/${list.cutouts[0].obs_id}`)).json();
    assert.match(stamp.provenance.path, /^SYNTHETIC\//);
    assert.deepEqual(suite.attempts(), [], "the backend attempted an outbound connection");
    assert.deepEqual(suite.external, [], "the browser tried to reach a non-local URL");
  });
});

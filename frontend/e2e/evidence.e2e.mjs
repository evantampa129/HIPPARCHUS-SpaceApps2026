// Browser-level test of the Scientific Evidence panel, OFFLINE: it needs only the stored evidence files of the repository
// (no 17 GB cache, no IRSA). It starts its own backend (hipparchus.serve:app serves frontend/dist) on a free port.
//   npm run build && npm run test:e2e
// A Chrome/Chromium is looked for in HIPPARCHUS_CHROME, the system and the Playwright cache; if none is found the tests are
// SKIPPED with that reason (nothing is downloaded). The expected numbers are read from the stored artifacts in this file, not typed.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { missingPrerequisite, required, startSuite } from "./harness.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..", "..");
// Ids of the two development candidates.
const C1 = "hc-6f2e8ca680bf", C2 = "hc-8df9b490a668";
// Read a stored benchmark artifact.
const art = (name) => JSON.parse(readFileSync(join(root, "submission", "benchmark", name), "utf8"));

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();

describe("Scientific evidence panel (offline)", { skip: required ? false : (missing ?? false) }, () => {
  let suite, browser, base, page;
  const bayes = art("bayes_baseline_benchmark.json").demonstration;
  const d1 = bayes.details[C1], d2 = bayes.details[C2];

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

  // Open the evidence panel of one candidate.
  const open = async (id) => {
    await page.goto(`${base}/#candidates`);
    await page.getByRole("button", { name: id }).click();
    await page.getByRole("heading", { name: "Scientific evidence (experimental)" }).waitFor();
    await page.getByTestId("evidence-panel").getByRole("heading", { name: /Model comparison/ }).waitFor();
    return page.getByTestId("evidence-panel");
  };

  test("candidate 1: status, stored scores, project record and honest wording", async () => {
    const panel = await open(C1);
    const text = await panel.innerText();
    assert.match(text, /Status:\s*INCONCLUSIVE\. Not a discovery, not validated/);
    assert.match(text, /are not probabilities/i);
    const r = d1.result.log_bf_vs_H0;
    for (const k of ["H1", "H2", "H3", "HT"]) assert.ok(text.includes(r[k].toFixed(3)), `log BF ${k} ${r[k].toFixed(3)} is shown exactly as stored`);
    const sx = d1.single_exposure_reading;
    assert.ok(text.includes(sx.chi2_H0.toFixed(1)) && text.includes(sx.chi2_after_one_free_delta.toFixed(2)));
    const pr = d1.project_record;
    assert.ok(text.includes(pr.empirical_p_numeric.toFixed(3)) && text.includes(pr.empirical_p_bonferroni_adjusted.toFixed(2)));
    assert.match(text, /Project record for the same candidate:\s*INCONCLUSIVE/);
    assert.match(text, /M2 is NOT_CALIBRATED/);
    assert.match(text, /No moving-object linking evidence exists for this candidate/);
    assert.doesNotMatch(text, /discovery confirmed|probability of a real|posterior probability/i);
  });

  test("prior sensitivity shows the stored range and an accessible chart", async () => {
    const panel = await open(C1);
    const ev = d1.sensitivity.filter((p) => p.varied === "event_scale").map((p) => p.log_bf_H2);
    const text = await panel.innerText();
    assert.ok(text.includes(Math.min(...ev).toFixed(2)) && text.includes(Math.max(...ev).toFixed(2)), "stored min and max of the sweep are shown");
    const chart = panel.getByRole("img", { name: /Log Bayes factor of H2 against H0/ });
    assert.ok(await chart.count() === 1);
    assert.match(await chart.getAttribute("aria-label"), new RegExp(Math.max(...ev).toFixed(2).replace(".", "\\.")));
    // the tables scroll inside their own keyboard-focusable region
    for (const name of [/Model comparison table/, /Prior sensitivity table/]) {
      const region = panel.getByRole("region", { name });
      assert.equal(await region.getAttribute("tabindex"), "0");
    }
  });

  test("M1 detectability of candidate 1 restates the stored record; candidate 2 shows it as unavailable, not zero", async () => {
    const m1 = art("injection_recovery.json").candidate1_reproduction;
    let panel = await open(C1);
    let text = await panel.innerText();
    assert.ok(text.includes(String(m1.variance_factor)), "variance factor as stored");
    assert.match(text, /Detections by the variance-map detector at 5 and 3 sigma: none/);
    assert.match(text, /not a completeness claim/);
    panel = await open(C2);
    text = await panel.innerText();
    assert.match(text, /Evidence not available/);
    assert.match(text, /M1, detectability/);
    assert.ok(text.includes(d2.result.log_bf_vs_H0.H2.toFixed(3)));
    assert.match(text, /EXTRA_VARIANCE_H1_H3/);
  });

  test("provenance: the artifacts, their hashes and the module status table", async () => {
    const panel = await open(C1);
    await panel.getByText("Modules and stored artifacts").click();
    const text = await panel.innerText();
    assert.match(text, /submission\/benchmark\/bayes_baseline_benchmark\.json sha256 [0-9a-f]{64}/);
    assert.match(text, /\(verified\)/);
    assert.doesNotMatch(text, /\/home\/|\/tmp\//, "no absolute filesystem path");
    await page.getByText("Scientific module status").click();
    const status = await page.getByTestId("module-status").innerText();
    for (const [m, s] of [["M0", "BLOCKED"], ["M1", "EXPERIMENTAL"], ["M2", "NOT_CALIBRATED"], ["M3", "EXPERIMENTAL"], ["M4", "EXPERIMENTAL"]]) {
      assert.match(status, new RegExp(`${m}[^\\n]*\\t?${s}`));
    }
    assert.match(status, /stale/);
  });

  test("M1 completeness: stored values, synthetic wording and limitations", async () => {
    const m1 = JSON.parse(readFileSync(join(root, "submission", "benchmark", "m1_completeness_summary.json"), "utf8"));
    const panel = await open(C1);
    const box = panel.getByTestId("m1-completeness");
    await box.getByText("M1 detector completeness (synthetic injections)").click();
    await box.getByRole("img", { name: /Completeness of the injected psf_epsf/ }).waitFor();
    const text = await box.innerText();
    assert.match(text, /SYNTHETIC injections into real SPHEREx D1 cutouts/);
    assert.match(text, /not how the detector performs on real unknown sources|not how it performs on real unknown sources/i);
    const five = m1.completeness_by_label.psf_epsf["5"].completeness_var;
    assert.ok(text.includes(`${(100 * five.fraction).toFixed(1)}% (${five.k}/${five.n})`), "stored completeness at label 5 is shown with its counts");
    assert.match(text, /too narrow here/);
    for (const lim of m1.limitations.slice(0, 3)) assert.ok(text.includes(lim.slice(0, 60)), "limitation text is shown");
    assert.match(text, new RegExp(m1.source.sha256));
    assert.match(text, /NOT A VALID NULL/);
    await box.getByLabel("Injected source kind").selectOption("spike");
    assert.match(await box.getByRole("img", { name: /injected spike/ }).getAttribute("aria-label"), /%/);
    assert.equal(await box.getByRole("region", { name: /Completeness by S\/N label table/ }).getAttribute("tabindex"), "0");
    assert.doesNotMatch(text, /probability of detection|discovery confirmed|detection limit/i);
  });

  test("Verify: reproduction bundles and reports, linked under /api, with the historical-record notice", async () => {
    await page.goto(`${base}/#candidates`);
    await page.getByText("Verify: reproduction bundles and reports").click();
    const box = page.getByTestId("reproduction");
    await box.getByRole("link", { name: "report (HTML)" }).first().waitFor();
    const text = await box.innerText();
    assert.match(text, /does not show that the current working tree reproduces it/);
    const hrefs = await box.locator("a").evaluateAll((as) => as.map((a) => a.getAttribute("href")));
    assert.ok(hrefs.length >= 8 && hrefs.every((h) => /^\/api\/(reproduce\/[a-z0-9_]+\.zip|report\/[a-z0-9_]+\.html)$/.test(h)), hrefs.join(" "));
    for (const h of hrefs) assert.equal((await fetch(base + h)).status, 200, h);
    assert.doesNotMatch(text, /\/home\/|\/tmp\//);
  });

  test("a failing or dishonest response is refused, not drawn", async () => {
    await page.route("**/api/evidence/candidates/*", (route) => route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ detail: "boom" }) }));
    await page.goto(`${base}/#candidates`);
    await page.getByRole("button", { name: C1 }).click();
    await page.getByText(/Could not load the stored evidence/).waitFor();
    assert.doesNotMatch(await page.getByTestId("evidence-panel").innerText(), /46\.6/);
    await page.unroute("**/api/evidence/candidates/*");
    await page.route("**/api/evidence/candidates/*", (route) => route.fulfill({ status: 200, contentType: "application/json",
      body: JSON.stringify({ is_discovery: true, validated: false, scientific_status: "INCONCLUSIVE", candidate_id: C1 }) }));
    await page.goto(`${base}/#candidates`);
    await page.getByRole("button", { name: C1 }).click();
    await page.getByText(/does not declare is_discovery=false/).waitFor();
    await page.unroute("**/api/evidence/candidates/*");
  });

  test("responsive: no horizontal overflow at 390 px", async () => {
    await page.setViewportSize({ width: 390, height: 900 });
    await open(C1);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert.ok(over <= 1, `page overflows by ${over}px`);
    await page.setViewportSize({ width: 1300, height: 1000 });
  });
});

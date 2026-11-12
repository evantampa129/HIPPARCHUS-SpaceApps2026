// Browser test of the position form, OFFLINE (guarded backend, HIPPARCHUS_OFFLINE=1, every non-local request blocked; nothing is downloaded).
//   npm run build && node --test e2e/position.e2e.mjs
// It types the official WISE 0855 coordinates exactly as the challenge page prints them and checks: the parsed decimals, the proper-motion notice,
// the cutout warning, that no archive request leaves the page while the target is outside the cutout, and the official-targets panel.
// Uses the same guarded harness as the other suites. Never run an unguarded suite.
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { missingPrerequisite, required, startSuite } from "./harness.mjs";

const missing = missingPrerequisite();
const OFFICIAL_RA = "08h55m10.831s", OFFICIAL_DEC = "-7d14m42.53s";     // verbatim from the official challenge page

describe("Position form and official targets (offline)", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base, page;
  const archiveRequests = [];
  const status = () => page.getByTestId("position-status");
  const typeOfficial = async () => {
    await page.getByLabel("RA (deg)").fill(OFFICIAL_RA);
    await page.getByLabel("Dec (deg)").fill(OFFICIAL_DEC);
  };

  before(async () => {
    if (missing) throw new Error(`offline E2E prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/targets" });
    ({ base } = suite);
    page = await suite.newPage({ width: 1300, height: 1000 });
    page.on("request", (r) => { const u = new URL(r.url()); if (/^\/api\/(analyze|observations)$/.test(u.pathname)) archiveRequests.push(u.pathname + u.search); });
  });
  after(async () => { await suite?.stop(); });

  test("the official coordinates, typed as published, are parsed and the cutout warning appears; nothing is sent to the archive", async () => {
    archiveRequests.length = 0;
    await page.goto(`${base}/#analysis`);
    await page.getByLabel("RA (deg)").waitFor();
    await typeOfficial();
    await page.locator('[data-code="OFF_CUTOUT"]').waitFor({ timeout: 10000 });
    const text = await status().innerText();
    assert.match(text, /RA 133\.7951292° \(hours\)/);
    assert.match(text, /Dec −7\.2451472° \(sexagesimal degrees\)/);
    assert.match(text, /08h55m10\.831s/);
    assert.match(text, /No epoch and proper motion given/);
    const warning = await page.locator('[data-code="OFF_CUTOUT"]').innerText();
    assert.match(warning, /OUTSIDE the cutout/);
    assert.match(warning, /125\.8 arcsec/);
    assert.match(warning, /8\.15 arcsec\/yr/);
    // Both buttons hold the request and say so; the archive is never asked.
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByText("Nothing was sent.").waitFor();
    await page.getByRole("button", { name: "1. Search archive" }).click();
    await page.getByText("Nothing was sent.").waitFor();
    assert.deepEqual(archiveRequests, [], "no analysis or search request while the target is outside the cutout");
    assert.equal(await page.getByRole("button", { name: "Search anyway" }).count(), 1);
  });

  test("the warning region is a polite live region and the optional fields are collapsed by default", async () => {
    assert.equal(await status().getAttribute("aria-live"), "polite");
    assert.equal(await page.locator("[data-testid=advanced]").evaluate((d) => d.open), false);
    assert.equal(await page.getByLabel("Epoch (decimal year)").isVisible(), false);
  });

  test("the epoch and the stored proper motion move the official coordinates onto the preset: the warning goes, the notice says how far", async () => {
    await page.getByRole("button", { name: "Search anyway" }).waitFor();
    // keyboard: the summary opens with Enter
    await page.locator("[data-testid=advanced] summary").focus();
    await page.keyboard.press("Enter");
    assert.equal(await page.locator("[data-testid=advanced]").evaluate((d) => d.open), true);
    await page.getByLabel("Epoch (decimal year)").fill("2010.5");
    await page.getByLabel("PM RA, mu_alpha cos delta (mas/yr)").fill("-8123.7");
    await page.getByLabel("PM Dec (mas/yr)").fill("673.2");
    await page.getByTestId("position-propagation").filter({ hasText: "Moved from epoch 2010.5 to 2026" }).waitFor({ timeout: 10000 });
    assert.equal(await page.locator('[data-code="OFF_CUTOUT"]').count(), 0);
    const text = await status().innerText();
    assert.match(text, /126\.3 arcsec/);
    assert.match(text, /Position used for the archive request/);
    assert.match(text, /0\.\d arcsec from the WISE 0855-0714 preset/);
  });

  test("an epoch without both proper-motion components, and an impossible RA, give precise messages", async () => {
    await page.getByLabel("PM Dec (mas/yr)").fill("");
    await page.getByTestId("position-error").filter({ hasText: "both proper-motion components" }).waitFor({ timeout: 10000 });
    await page.getByLabel("PM Dec (mas/yr)").fill("673.2");
    await page.getByLabel("RA (deg)").fill("25h");
    await page.getByTestId("position-error").filter({ hasText: "outside 0 to 24h" }).waitFor({ timeout: 10000 });
    await page.getByLabel("RA (deg)").fill(OFFICIAL_RA);
  });

  test("the official-targets panel lists the five targets with the fixed status words and no invented coverage", async () => {
    await page.getByRole("heading", { name: "Official test targets" }).waitFor();
    await page.getByText("Show the five targets and their coverage").click();
    const names = await page.locator(".official-list li").evaluateAll((els) => els.map((e) => e.querySelector("b").textContent));
    assert.deepEqual(names, ["Barnard's Star", "Epsilon Indi B", "WISE 0855", "RW Aurigae", "R Draconis"]);
    const cov = async (id) => (await page.getByTestId(`official-${id}`).locator(".cov").innerText()).trim();
    assert.equal(await cov("barnard"), "PRESET_REFUSED_BY_DESIGN");
    assert.equal(await cov("eps_indi_b"), "SEE_LEVELS");        // separate support levels, not one status word (hipparchus/target_evidence.py)
    assert.equal(await cov("wise0855"), "PRESET_WITH_STORED_EVIDENCE");
    assert.equal(await cov("rw_aur"), "PRESET_WITH_STORED_EVIDENCE");
    assert.equal(await cov("r_dra"), "SEE_LEVELS");
    assert.match(await page.getByTestId("levels-eps_indi_b").innerText(), /OBSERVATIONS_AVAILABLE: no[\s\S]*SCIENTIFIC_MEASUREMENT_VALIDATED: no/);   // no evidence directory in this suite
    assert.match(await page.getByTestId("official-barnard").innerText(), /58 of 58 stored epochs have flagged pixels/);
    assert.match(await page.getByTestId("official-wise0855").innerText(), /08h55m10\.831s/);
    assert.equal(await page.getByRole("button", { name: "Use the official coordinates" }).count(), 1);
  });

  test("'Use the official coordinates' fills the form; the preset suggestion then lets the stored analysis run on the preset position", async () => {
    archiveRequests.length = 0;
    await page.getByLabel("RA (deg)").fill("1");           // start from something else
    await page.getByRole("button", { name: "Use the official coordinates" }).click();
    assert.equal(await page.getByLabel("RA (deg)").inputValue(), OFFICIAL_RA);
    assert.equal(await page.getByLabel("Dec (deg)").inputValue(), OFFICIAL_DEC);
    assert.equal(await page.getByLabel("Epoch (decimal year)").inputValue(), "2010.5");
    assert.equal(await page.getByLabel("PM RA, mu_alpha cos delta (mas/yr)").inputValue(), "-8123.7");
    assert.equal(await page.getByLabel("PM Dec (mas/yr)").inputValue(), "673.2");
    assert.equal(await page.locator("[data-testid=advanced]").evaluate((d) => d.open), true);
    await page.getByTestId("position-propagation").filter({ hasText: "Moved from epoch 2010.5" }).waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "Use the WISE 0855-0714 preset position" }).click();
    assert.equal(await page.getByLabel("RA (deg)").inputValue(), "133.76");
    assert.equal(await page.getByLabel("Epoch (decimal year)").inputValue(), "");
    await page.getByRole("button", { name: "1. Search archive" }).click();
    await page.getByText("Archive search").first().waitFor({ timeout: 30000 });
    assert.deepEqual(archiveRequests, ["/api/observations?ra=133.76&dec=-7.2424"], "a preset request is the request it always was");
  });

  test("'Analyze anyway' sends the resolved decimal degrees, once, after the person confirms", async () => {
    archiveRequests.length = 0;
    await page.goto(`${base}/#analysis`);
    await typeOfficial();
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByRole("button", { name: "Analyze anyway" }).click();
    await page.getByRole("alert").waitFor({ timeout: 30000 });      // offline: the server refuses live analysis; what matters is the request
    assert.deepEqual(archiveRequests.map((r) => r.split("&detector")[0]), ["/api/analyze?ra=133.795129&dec=-7.245147"]);
  });

  test("no request left the machine", () => {
    assert.deepEqual(suite.external, []);
    assert.deepEqual(suite.attempts(), []);
  });
});

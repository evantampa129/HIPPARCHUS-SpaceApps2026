// Browser test of the position form, OFFLINE (guarded backend, HIPPARCHUS_OFFLINE=1, every non-local request blocked; nothing is downloaded).
//   npm run build && node --test e2e/position.e2e.mjs
// It types the official WISE 0855 coordinates exactly as the challenge page prints them and checks: the parsed decimals, the proper-motion notice,
// the cutout warning, that no archive request leaves the page while the target is outside the cutout, and the official-targets panel.
// Uses the same guarded harness as the other suites. Never run an unguarded suite.
// RULE CHANGE (owner, home redesign): the second search box ("Find star") was removed; the film's one box does its work through "Find our answer". What each test asserts is unchanged.
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
const OFFICIAL_RA = "08h55m10.831s", OFFICIAL_DEC = "-7d14m42.53s";     // verbatim from the official challenge page

describe("Position form and official targets (offline)", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base, page;
  // Archive requests the page sent, to show none leave while the target is outside the cutout.
  const archiveRequests = [];
  // The status line under the position form.
  const status = () => page.getByTestId("position-status");
  // Type the official coordinates into the form.
  const typeOfficial = async () => {
    await page.getByLabel("RA (deg)").fill(OFFICIAL_RA);
    await page.getByLabel("Dec (deg)").fill(OFFICIAL_DEC);
  };

  // Start the guarded offline backend and browser.
  before(async () => {
    if (missing) throw new Error(`offline E2E prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/targets" });
    ({ base } = suite);
    page = await suite.newPage({ width: 1300, height: 1000 });
    page.on("request", (r) => { const u = new URL(r.url()); if (/^\/api\/(analyze|observations)$/.test(u.pathname)) archiveRequests.push(u.pathname + u.search); });
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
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
    const levels = async (id) => (await page.getByTestId(`levels-${id}`).locator("[data-level]").evaluateAll((els) => els.map((e) => `${e.getAttribute("data-level")}: ${e.querySelector("b").textContent}`).join("\n")));
    const cov = async (id) => (await page.getByTestId(`official-${id}`).locator(".cov").getAttribute("data-status"));
    assert.equal(await cov("barnard"), "PRESET_REFUSED_BY_DESIGN");
    assert.equal(await cov("eps_indi_b"), "SEE_LEVELS");        // separate support levels, not one status word (hipparchus/target_evidence.py)
    assert.equal(await cov("wise0855"), "PRESET_WITH_STORED_EVIDENCE");
    assert.equal(await cov("rw_aur"), "PRESET_WITH_STORED_EVIDENCE");
    assert.equal(await cov("r_dra"), "SEE_LEVELS");
    // RULE CHANGE (owner): the page shows plain words; the level names are in data-level attributes.
    assert.match(await levels("eps_indi_b"), /OBSERVATIONS_AVAILABLE: no[\s\S]*SCIENTIFIC_MEASUREMENT_VALIDATED: no/);   // no evidence directory in this suite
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

  test("coordinates typed in the name box are never sent to a name resolver; the typed position reaches the archive unchanged", async () => {
    // RULE CHANGE (owner): numbers in the star-name box are a position, not a name.
    const seen = [];
    const ex = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });   // the name box lives on the Explore home
    ex.on("request", (r) => { const u = new URL(r.url()); if (/^\/api\//.test(u.pathname)) seen.push(u.pathname + u.search); });
    try {
      // This offline server is stored-only (it has nothing to run live); the page is told it is not, so the live-run offer is what is tested.
      await ex.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
      await ex.goto(`${base}/?autorun=0`);
      await ex.getByTestId("sky-input").fill("279.23 38.78");
      await ex.getByTestId("sky-answer").click();
      // RULE CHANGE (owner): a typed position that is not a stored star is not run at once. The page offers the live run and waits for the click;
      // nothing is requested from the archive before it.
      await ex.getByTestId("position-offer").waitFor({ timeout: 30000 });
      // The page says first that the box was read as a position.
      assert.equal((await ex.getByTestId("typed-note").innerText()).trim(), "Read as a position: RA 279.23, Dec 38.78 (not a star name)");
      assert.match(await ex.getByTestId("start-live-run").innerText(), /^Start a live run \(about 5 minutes\)$/);
      await ex.waitForTimeout(1500);
      assert.equal(seen.some((u) => /^\/api\/(observations|analyze)/.test(u)), false, `a request to the archive was made before the click: ${seen.join(" ")}`);
      const asked = ex.waitForRequest((r) => r.url().includes("/api/observations"), { timeout: 30000 });
      await ex.getByTestId("start-live-run").click();
      await asked;
    } finally { await ex.close(); }
    assert.equal(seen.some((u) => u.includes("/explore/resolve")), false, `a name resolver was called: ${seen.join(" ")}`);
    const obs = seen.find((u) => u.startsWith("/api/observations"));
    assert.match(obs, /ra=279\.23&dec=38\.78/, `the exact typed position must be sent, got ${obs}`);
  });

  test("round A4 item 13: a typed position never hangs if the list of stored stars does not answer (it waits 5 s at most)", async () => {
    const ex = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    try {
      await ex.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
      await ex.route("**/api/explore/stored", () => { /* never answered */ });
      await ex.goto(`${base}/?autorun=0`);
      await ex.getByTestId("sky-input").fill("279.23 38.78");
      const t0 = Date.now();
      await ex.getByTestId("sky-answer").click();
      await ex.getByTestId("position-offer").waitFor({ timeout: 20000 });
      const took = Date.now() - t0;
      assert.ok(took >= 4000 && took < 12000, `the offer came after ${took} ms; the wait should be about 5 s`);
    } finally { await ex.close(); }
  });

  test("Find star with a name that is not stored asks for a click before anything goes to the archive", async () => {
    const seen = [];
    const ex = await suite.newPage({ width: 390, height: 844 }, { mode: "explore" });
    ex.on("request", (r) => { const u = new URL(r.url()); if (/^\/api\//.test(u.pathname)) seen.push(u.pathname); });
    try {
      await ex.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
      await ex.route("**/api/explore/resolve**", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ra: 200.1234, dec: 12.3456, oname: "Some Star", pm_ra_masyr: null, pm_dec_masyr: null }) }));
      await ex.goto(`${base}/?autorun=0`);
      await ex.getByTestId("sky-input").fill("Some Star");
      await ex.getByTestId("sky-answer").click();
      await ex.getByTestId("position-offer").waitFor({ timeout: 30000 });
      assert.match(await ex.getByTestId("position-offer-text").innerText(), /^No stored result is held for this star, so nothing was started\./);
      await ex.waitForTimeout(1500);
      assert.equal(seen.some((u) => /^\/api\/(observations|analyze)/.test(u)), false, `a request to the archive was made before the click: ${seen.join(" ")}`);
    } finally { await ex.close(); }
  });

  test("round A4 item 6: a typed position on a stored star says a stored result exists and never says none is held", async () => {
    const ex = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    try {
      await ex.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
      // The offline server holds no stored cutouts of RW Aurigae; the page is told it holds some, as the deployed server does.
      await ex.route("**/api/targets", async (r) => { const res = await r.fetch(); const j = await res.json(); for (const t of (j.targets ?? j)) if (t.id === "rw_aur") t.stored_epochs = 11; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
      await ex.goto(`${base}/?autorun=0`);
      await ex.getByTestId("sky-input").fill("76.9562 30.4012");
      await ex.getByTestId("sky-answer").click();
      await ex.getByTestId("position-offer").waitFor({ timeout: 30000 });
      await ex.getByTestId("open-stored-offer").waitFor({ timeout: 30000 });
      const body = await ex.locator("body").innerText();
      assert.match(await ex.getByTestId("position-offer-text").innerText(), /^A stored result exists for RW Aurigae; a live run of this position is also possible\./);
      assert.doesNotMatch(body, /No stored result is held for this position/);
      assert.match(body, /Open the stored result for RW Aurigae/);
    } finally { await ex.close(); }
  });

  test("a position that matches a stored analysis (WASP-18) opens the stored answer first, with the live run offered only as a labelled quick look", async () => {
    // RULE CHANGE (owner): stored analysis first, "Quick look" second. RULE CHANGE (owner): the button no longer states a number; the answer states the number the run really used.
    const sent = [];
    const ex = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    ex.on("request", (r) => { const u = new URL(r.url()); if (/^\/api\/(analyze|observations)$/.test(u.pathname)) sent.push(u.pathname); });
    try {
      await ex.goto(`${base}/?autorun=0`);
      await ex.getByTestId("sky-input").fill("24.3546 -45.6777");   // within a few arcsec of WASP-18
      await ex.getByTestId("sky-answer").click();
      const card = ex.getByTestId("stored-card");
      await card.waitFor({ timeout: 30000 });
      const t = await card.innerText();
      assert.match(t, /WASP-18/); assert.match(t, /No clear change/i); assert.match(t, /92 valid pairs/);
      assert.equal((await ex.getByTestId("quick-look").innerText()).trim(), "Quick look");
      assert.doesNotMatch(t, /\b8 epochs\b/);
      assert.match(t, /may differ from the stored one/);
      assert.deepEqual(sent, [], "the stored answer needs no live request");
    } finally { await ex.close(); }
  });

  test("the quick-look sentence shows the number of epochs the live run really used (from the response), and the page sends no epoch limit of its own", async () => {
    const urls = [];
    const ex = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    try {
      // A real synthetic analysis of this server, moved onto WASP-18 and given a known epoch count; the answer to the one live request the click makes.
      // The analysis and the exposure listing come from a second backend on the SYNTHETIC dataset, so the test does not depend on stored cutouts (CI has none; a developer machine does).
      const demoDir = makeSyntheticDataset();
      const syn = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic: true,
        env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
      let real, listing;
      try {
        real = await (await ex.request.get(`${syn.base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1`)).json();
        listing = await (await ex.request.get(`${syn.base}/api/observations?ra=76.956&dec=30.401`)).json();
      } finally { await syn.stop(); }
      assert.ok(!real.detail && real.ra !== undefined, `the synthetic analysis must be a real answer: ${JSON.stringify(real).slice(0, 200)}`);
      assert.ok(!listing.detail, `the synthetic listing must be a real answer: ${JSON.stringify(listing).slice(0, 200)}`);
      const body = { ...real, ra: 24.354568, dec: -45.677734, epoch_cap: { used: 7, available: 20 } };
      await ex.route("**/api/observations**", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...listing, ra: 24.354568, dec: -45.677734 }) }));
      await ex.route("**/api/analyze**", (route) => { urls.push(route.request().url()); return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) }); });
      await ex.goto(`${base}/?autorun=0`);
      await ex.getByTestId("sky-input").fill("24.3546 -45.6777");
      await ex.getByTestId("sky-answer").click();
      await ex.getByTestId("stored-card").waitFor({ timeout: 30000 });
      await ex.getByTestId("quick-look").click();
      const note = ex.getByTestId("quick-look-note");
      await note.waitFor({ timeout: 30000 });
      // RULE CHANGE (owner): the count of the response is in the badge, not in the note.
      assert.match(await ex.getByTestId("result-badge").innerText(), /^Live quick look \(7 of \d+ images\)$/, "the badge must carry the count of the response");
      assert.doesNotMatch(await note.innerText(), /quick look|\b7\b/i, "the note does not repeat the badge");
      assert.equal(urls.length, 1);
      assert.equal(new URL(urls[0]).searchParams.has("limit"), false, "the page must not claim a limit it does not send");
    } finally { await ex.close(); }
  });

  test("no request left the machine", () => {
    assert.deepEqual(suite.external, []);
    assert.deepEqual(suite.attempts(), []);
  });
});

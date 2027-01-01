// Browser tests (OFFLINE, SYNTHETIC dataset). Each test names the item it guards.
//   npm run build && node --test e2e/stagea7.e2e.mjs
// RULE CHANGE (owner, home redesign): a case card opens its answer through a link (it was a button). What each test asserts is unchanged.
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("Round A7 on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Open Epsilon Indi B and start a live run that never answers, with the cancel answer mocked.
  const liveRun = async (answer) => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore", folds: "open" });
    await pg.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
    await pg.route("**/api/cancel/*", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(answer) }));
    await pg.route("**/api/analyze*", () => { /* never answered: a live run in progress */ });
    await pg.goto(`${base}/?star=eps_indi_b`);
    await pg.getByTestId("live-offer").waitFor({ timeout: 60000 });
    await pg.getByTestId("start-live-run").click();
    await pg.getByTestId("busy").waitFor();
    await pg.getByTestId("cancel-run").click();
    await pg.getByTestId("cancel-note").waitFor();
    return pg;
  };

  test("A7 item 1: a confirmed stop says so and shows no countdown; an unconfirmed one shows ONE countdown that ticks", async () => {
    const a = await liveRun({ status: "cancelled" });
    await a.waitForFunction(() => /^Cancelled\. The server stopped this run\.$/.test(document.querySelector("[data-testid=cancel-note]")?.textContent?.trim() ?? ""));
    assert.equal(await a.getByTestId("cancel-wait").count(), 0, "the slot is free: no wait");
    assert.doesNotMatch(await a.locator("body").innerText(), /still finishing|You already have a request running/);
    await a.close();
    const b = await liveRun({ status: "not_confirmed" });
    const wait = b.getByTestId("cancel-wait");
    await wait.waitFor({ timeout: 10000 });
    const first = await wait.innerText();
    assert.match(first, /^Your previous run is still finishing on the server; you can start another in \d+ s\.$/);
    await b.waitForFunction((t) => document.querySelector("[data-testid=cancel-wait]")?.textContent !== t, first, { timeout: 5000 });
    const body = await b.locator("body").innerText();
    assert.equal((body.match(/still finishing on the server/g) ?? []).length, 1, "said once");
    assert.doesNotMatch(body, /You can run another live analysis now|You already have a request running/);
    await b.close();
  });

  test("A7 item 1: a refusal because a request is still running is ONE message with a countdown, never 'run another now' beside it", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore", folds: "open" });
    await pg.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
    await pg.route("**/api/analyze*", (r) => r.fulfill({ status: 429, headers: { "retry-after": "30" }, contentType: "application/json", body: JSON.stringify({ detail: "You already have a request running; wait for it to finish.", code: "request_running" }) }));
    await pg.goto(`${base}/?star=eps_indi_b`);
    await pg.getByTestId("live-offer").waitFor({ timeout: 60000 });
    await pg.getByTestId("start-live-run").click();
    const one = pg.getByTestId("running-notice");
    await one.waitFor({ timeout: 15000 });
    assert.match(await one.innerText(), /^Your previous run is still finishing on the server; you can start another in \d+ s\.$/);
    const body = await pg.locator("body").innerText();
    assert.doesNotMatch(body, /You can run another live analysis now|Capacity:|You already have a request running/);
    await pg.close();
  });

  test("A7 item 2: a pair that is clear on photon noise but inside the calibration allowance never says 'within the noise'", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 });
    await pg.route("**/api/analyze?*", async (r) => {
      const res = await r.fetch(); const j = await res.json();
      for (const c of j.comparisons) { c.significance = 18.5; c.significance_with_floor = 3.6; c.significance_with_floor_conservative = 1.5; c.calibration_floor = 0.0234; c.changed = true; c.flux_ratio = 0.915; }
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
    const num = pg.getByTestId("side-number");
    await num.waitFor({ timeout: 60000 });
    const t = (await num.locator("xpath=..").innerText()).replace(/\s+/g, " ");
    assert.match(t, /Statistically clear \(18\.5σ on photon noise\), but within the calibration allowance \(3\.6σ with the 2\.3% \(0\.025 mag\) floor\): not a confirmed change\./);
    assert.doesNotMatch(t, /within the noise/);
    await pg.getByTestId("to-explore").click();
    const note = pg.getByTestId("ba-note");
    await note.waitFor({ timeout: 30000 });
    assert.match(await note.innerText(), /^Clear on the photos' own noise, but within the calibration allowance \(2\.3%, 0\.025 mag\): not a confirmed change\.$/);
    assert.doesNotMatch(await pg.locator("body").innerText(), /The difference is within the noise/);
    await pg.close();
  });

  test("A7 item 2: where photon noise itself is below the rule, 'within the noise' stays", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 });
    await pg.route("**/api/analyze?*", async (r) => {
      const res = await r.fetch(); const j = await res.json();
      for (const c of j.comparisons) { c.significance = 1.2; c.significance_with_floor = 0.8; c.changed = false; c.flux_ratio = 1.01; }
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
    const num = pg.getByTestId("side-number");
    await num.waitFor({ timeout: 60000 });
    assert.match((await num.locator("xpath=..").innerText()).replace(/\s+/g, " "), /The difference is within the noise\./);
    await pg.close();
  });

  test("A7 item 4: the Calibration floors card and the Control star line carry the size in magnitudes beside every floor percentage", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 });
    await pg.addInitScript(() => localStorage.setItem("hipparchus.mode", "science"));
    await pg.route("**/api/analysis/*/checks*", async (r) => {
      const res = await r.fetch(); const j = await res.json();
      for (const row of j.rows) {
        if (row.id === "floors") { row.state = "passed"; row.value = "25.7σ statistical → 25.7σ with 2.3% → 6.1σ with 10.0%"; row.why = "The change stays at least 5σ with both floors."; }
        if (row.id === "control") { row.state = "passed"; row.value = "control ratio 1.012 (floor ±2.3%)"; }
      }
      if (!j.rows.some((x) => x.id === "floors")) j.rows.push({ id: "floors", title: "Calibration floors", state: "passed", fraction: 1, value: "25.7σ statistical → 25.7σ with 2.3% → 6.1σ with 10.0%", why: "x", source: "s" });
      if (!j.rows.some((x) => x.id === "control")) j.rows.push({ id: "control", title: "Control star", state: "passed", fraction: 1, value: "control ratio 1.012 (floor ±2.3%)", why: "x", source: "s" });
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
    const floors = pg.getByTestId("check-floors");
    await floors.waitFor({ timeout: 60000 });
    assert.match(await floors.locator(".check-value").innerText(), /with 2\.3% \(0\.025 mag\) → 6\.1σ with 10\.0% \(0\.10 mag\)/);
    assert.match(await pg.getByTestId("check-control").locator(".check-value").innerText(), /\(floor ±2\.3% \(0\.025 mag\)\)/);
    await pg.close();
  });

  test("A7 item 5: the Simple view shows the ratio and its magnitude in one line without opening details", async () => {
    const pg = await suite.newPage({ width: 390, height: 900 }, { mode: "explore", folds: "open" });
    await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => {
      const res = await r.fetch(); const ct = res.headers()["content-type"] ?? "";
      if (!ct.includes("json")) return r.fulfill({ response: res });
      const j = await res.json();
      for (const c of j.comparisons ?? []) { c.significance = 175; c.significance_with_floor = 25.7; c.significance_with_floor_conservative = 6.1; c.calibration_floor = 0.0234; c.calibration_floor_conservative = 0.1003; c.control_check = "within_floor"; c.changed = true; c.flux_ratio = 2.56; }
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?autorun=0`);
    await pg.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    const line = pg.getByTestId("plain-mag");
    await line.waitFor({ timeout: 60000 });
    assert.equal((await line.innerText()).trim(), "×2.56 is −1.02 mag (brighter)");
    assert.equal(await pg.getByTestId("how-do-we-know").evaluate((d) => d.open), false, "details stay closed");
    await pg.close();
  });

  test("A7 item 6: the Why not? card belongs to the result on screen: a moving-object example never shows the counts of the star opened before", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await pg.route("**/api/explore/mover_example", async (r) => {
      const res = await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }); const j = await res.json();
      await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "ok", ra: 76.956, dec: 30.401, detector: "SPHEREx-D1", n_frames: j.epochs.length, example: true, what: "stub", tracks: [], detections: [] }) });
    });
    await pg.route("**/api/explore/mover_example/analysis", async (r) => {
      const res = await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }); const j = await res.json();
      j.stored_example = { name: "Kleopatra", kind: "asteroid" }; j.analysis_id = "ffffffffffffffff"; j.comparisons = [];
      await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
    const before = pg.getByTestId("target-checks");
    await before.waitFor({ timeout: 60000 });
    assert.match(await before.locator("summary").innerText(), /\d+ passed/);
    await pg.getByTestId("movers-example").first().click();
    const moving = pg.getByTestId("target-checks-moving");
    await moving.waitFor({ timeout: 30000 });
    assert.equal(await pg.getByTestId("target-checks").count(), 0, "no counts of the earlier result");
    assert.match(await moving.innerText(), /moving object[\s\S]*does not apply/);
    await pg.close();
  });

  test("A7 item 8: opening the moving-object example is a history step, and Back returns to the result before it", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await pg.route("**/api/explore/mover_example", async (r) => {
      const res = await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }); const j = await res.json();
      await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "ok", ra: 150.5, dec: 2.5, detector: "SPHEREx-D1", n_frames: j.epochs.length, example: true, what: "stub", tracks: [], detections: [] }) });
    });
    await pg.route("**/api/explore/mover_example/analysis", async (r) => {
      const res = await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }); const j = await res.json();
      j.stored_example = { name: "Kleopatra", kind: "asteroid" }; j.analysis_id = "ffffffffffffffff"; j.comparisons = []; j.ra = 150.5; j.dec = 2.5;
      await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
    await pg.getByTestId("target-checks").waitFor({ timeout: 60000 });
    await pg.waitForTimeout(900);   // the address settles (the page rewrites its own query after 400 ms)
    const n = await pg.evaluate(() => history.length);
    const before = pg.url();
    await pg.getByTestId("movers-example").first().click();
    await pg.getByTestId("target-checks-moving").waitFor({ timeout: 30000 });
    assert.equal(await pg.evaluate(() => history.length), n + 1, "the example added a history entry");
    await pg.goBack();
    await pg.getByTestId("target-checks").waitFor({ timeout: 30000 });
    assert.ok(pg.url().startsWith(base), "still in the app");
    assert.equal(await pg.getByTestId("target-checks-moving").count(), 0, "the example is gone");
    assert.match(pg.url(), /star=rw_aur/);
    assert.ok(before.length > 0);
    await pg.close();
  });

  test("A7 item 9: the prediction note is visible text under the frame, short, and covers nothing, also at 390 px", async () => {
    for (const w of [1300, 390]) {
      const pg = await suite.newPage({ width: w, height: 1000 }, { mode: "science" });
      await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
      await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
      const note = pg.getByTestId("motion-note");
      await note.waitFor({ timeout: 60000 });
      const text = (await note.innerText()).trim();
      assert.match(text, /predicted from the stored proper motion of this star, not a detection/i);
      assert.ok(text.length < 100, "short");
      const frame = await pg.getByTestId("epoch-frame").boundingBox(), nb = await note.boundingBox();
      assert.ok(nb.y >= frame.y + frame.height - 1, `the note is under the frame at ${w} px`);
      assert.ok(nb.x >= 0 && nb.x + nb.width <= w + 1, "inside the page width");
      await pg.close();
    }
  });

  test("A7 item 10: a stored result says 'Stored listing', never 'CACHED listing (archive offline)'", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await pg.route("**/api/analyze?*", async (r) => {
      const res = await r.fetch(); const j = await res.json();
      j.stored_result = { id: "rw_aur", name: "RW Aurigae" }; j.archive_status = "cached";
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
    const b = pg.getByTestId("stored-listing-badge");
    await b.waitFor({ timeout: 60000 });
    assert.equal((await b.innerText()).trim(), "Stored listing (this result uses stored files)");
    assert.doesNotMatch(await pg.locator("body").innerText(), /CACHED listing \(archive offline\)/);
    await pg.close();
  });

  test("A7 item 12: NEOSSat says 'a minute or two' while it asks, and shows the exposure as a rounded number with its unit", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore", folds: "open" });
    let release; const gate = new Promise((x) => { release = x; });
    await pg.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
    await pg.route("**/api/analyze*", async (r) => { const res = await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }); await r.fulfill({ response: res }); });
    await pg.route("**/api/explore/neossat*", async (r) => { await gate; await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "ok", reason: null, archive: "CADC", credit: "CADC", note: "Metadata only.", radius_deg: 0.1, observations: [{ observation_id: "A_NEOS_SCI_1", date: "2026-01-01", exposure_s: 1.0999999, url: "https://www.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/en/search/?id=1" }] }) }); });
    await pg.goto(`${base}/?star=eps_indi_b`);
    await pg.getByTestId("live-offer").waitFor({ timeout: 60000 });
    await pg.getByTestId("start-live-run").click();
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.getByTestId("neossat-ask").scrollIntoViewIfNeeded();
    await pg.getByTestId("neossat-ask").click();
    await pg.getByText(/Asking the CADC archive/).waitFor();
    const asking = await pg.getByText(/Asking the CADC archive/).innerText();
    assert.match(asking, /this can take a minute or two\./);
    assert.doesNotMatch(asking, /up to a minute/);
    release();
    await pg.getByTestId("neossat-table").waitFor({ timeout: 30000 });
    assert.match(await pg.getByTestId("neossat-table").innerText(), /\b1\.1 s\b/);
    assert.doesNotMatch(await pg.getByTestId("neossat-table").innerText(), /1\.0999/);
    await pg.close();
  });
  test("A7 item 11: a target with no detection shows the significance row as NOT AVAILABLE with its reason, never REFUSED", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 });
    await pg.addInitScript(() => localStorage.setItem("hipparchus.mode", "science"));
    await pg.route("**/api/analysis/*/checks*", async (r) => {
      const res = await r.fetch(); const j = await res.json();
      const row = { id: "significance", title: "Statistical significance", state: "na", fraction: null, value: "no detection in either epoch (largest pair 1.93σ)", why: "No detection in either epoch, so no significance can be computed.", source: "comparisons.significance" };
      const k = j.rows.findIndex((x) => x.id === "significance");
      if (k >= 0) j.rows[k] = row; else j.rows.push(row);
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await pg.getByRole("button", { name: "2. Analyze epochs" }).click();
    const row = pg.getByTestId("check-significance");
    await row.waitFor({ timeout: 60000 });
    const text = await row.innerText();
    assert.match(text, /NOT AVAILABLE/);
    assert.doesNotMatch(text, /REFUSED/);
    assert.match(text, /No detection in either epoch, so no significance can be computed\./);
    assert.match(await row.getAttribute("aria-label"), /^NOT AVAILABLE: Statistical significance/);
    await pg.close();
  });
});

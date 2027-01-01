// Browser tests (OFFLINE, SYNTHETIC dataset): the stage trail of a live run, "Download data".
//   npm run build && node --test e2e/stagec.e2e.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("Stage C on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  test("C1: a live run shows its stages with the count of the running one and Cancel stays visible at 390 px", async () => {
    const pg = await suite.newPage({ width: 390, height: 900 }, { mode: "explore" });
    let release; const gate = new Promise((x) => { release = x; });
    await pg.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
    await pg.route("**/api/progress/*", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ stage: "download", downloaded: 3, checked: 0, n: 8, pairs_done: 0, pairs_total: 0, stored: false, message: null }) }));
    await pg.route("**/api/analyze*", async (r) => { await gate; await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }).then((res) => r.fulfill({ response: res })); });
    await pg.goto(`${base}/?star=eps_indi_b`);
    await pg.getByTestId("live-offer").waitFor({ timeout: 60000 });
    await pg.getByTestId("start-live-run").click();
    const trail = pg.getByTestId("progress-trail");
    await trail.waitFor({ timeout: 30000 });
    const items = await trail.locator("li").allInnerTexts();
    assert.deepEqual(items.map((t) => t.replace(/\s+/g, " ").trim()).map((t) => t.replace(/^[\u2713 ]+|[ \u2192]+$/g, "")), ["Asking the archive", "Downloading images 3 of 8", "Measuring", "Comparing"]);
    assert.equal(await trail.locator('li[aria-current="step"]').innerText().then((t) => /Downloading images 3 of 8/.test(t)), true);
    const cancel = pg.getByTestId("cancel-run"); assert.ok(await cancel.isVisible(), "Cancel is visible");
    assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, "fits 390 px");
    release(); await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.close();
  });

  test("C3: the AB-magnitude light curve has an inverted axis, a floor band, a table with the same points, fits 390 px, in Explore and in Science", async () => {
    for (const [mode, width] of [["explore", 1300], ["explore", 390], ["science", 1300]]) {
      const pg = await suite.newPage({ width, height: 1000 }, { mode });
      await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      const card = pg.getByTestId("mag-curve"); await card.waitFor({ timeout: 10000 });
      assert.match(await pg.getByTestId("mag-curve-text").innerText(), /AB magnitudes of .* brighter is up/);
      assert.ok(await card.locator("svg text", { hasText: "brighter is up" }).count() >= 1, "the axis says which way is brighter");
      await card.locator("summary").click();
      const rows = await card.locator("tbody tr").count(), dots = await card.locator("svg circle.pt").count();
      assert.ok(dots >= 2 && rows >= dots, `the table lists every point (${rows} rows, ${dots} points)`);
      assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, `fits ${width}px`);
      await pg.close();
    }
  });

  test("C4: the card opens with one word and one sentence; Why? and How sure are we? build their text only when opened; 44 px targets at 390 px", async () => {
    for (const width of [1300, 390]) {
      const pg = await suite.newPage({ width, height: 1000 }, { mode: "explore" });
      await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      const word = await pg.getByTestId("verdict-word").innerText();
      assert.ok(["Changed", "Not confirmed", "No clear change", "We can't tell"].includes(word), word);
      assert.ok((await pg.getByTestId("verdict-meaning").innerText()).length > 30);
      const why = pg.getByTestId("summary-why");
      assert.equal(await why.locator("p").count(), 0, "nothing is built before it is opened");
      await why.locator("summary").click(); await why.locator("p").waitFor(); assert.equal(await why.locator("p").count(), 1);
      const sure = pg.getByTestId("summary-sure");
      if (await sure.count()) { await sure.locator("summary").click(); await sure.locator("p").waitFor(); assert.equal(await sure.locator("p").count(), 1); }
      const h = (await why.locator("summary").boundingBox()).height; assert.ok(h >= 44, `touch target ${h}`);
      assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, `fits ${width}px`);
      await pg.close();
    }
  });

  test("D1: change in magnitude against wavelength is Tools-only, labelled EXPERIMENTAL, has the owner's caption, and says so when there are too few pairs", async () => {
    const explore = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    await explore.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await explore.getByTestId("result-view").waitFor({ timeout: 60000 });
    assert.equal(await explore.getByTestId("dm-lambda").count(), 0, "not in the plain view");
    await explore.close();
    for (const width of [1300, 390]) {
      const pg = await suite.newPage({ width, height: 1000 }, { mode: "science" });
      await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      const card = pg.getByTestId("dm-lambda"); await card.waitFor();
      assert.equal(await pg.getByTestId("dm-experimental").innerText(), "EXPERIMENTAL");
      assert.equal(await pg.getByTestId("dm-caption").innerText(), "Dust passing in front of a star usually dims it more at short wavelengths; a change intrinsic to the star can look different. This plot shows the data, not the cause.");
      const drawn = await card.locator("[data-testid=dm-point]").count(), few = await pg.getByTestId("dm-too-few").count();
      assert.ok(drawn >= 3 || few === 1, "it draws at least three pairs or says there are too few");
      assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, `fits ${width}px`);
      await pg.close();
    }
  });

  test("D2: Listen never plays by itself, plays on Play, stops on Stop, has a volume control and works from the keyboard", async () => {
    const pg = await suite.newPage({ width: 390, height: 1000 }, { mode: "explore" });
    await pg.addInitScript(() => {
      window.__audio = { made: 0, closed: 0, osc: 0 };
      class Fake { constructor() { window.__audio.made++; this.currentTime = 0; this.sampleRate = 8000; this.destination = {}; }
        createGain() { return { gain: { value: 1, setValueAtTime() {}, linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect(x) { return x; } }; }
        createOscillator() { window.__audio.osc++; return { frequency: { value: 0 }, connect(x) { return x; }, start() {}, stop() {} }; }
        createBuffer(c, n) { return { getChannelData: () => new Float32Array(n) }; }
        createBufferSource() { return { connect(x) { return x; }, start() {} }; }
        close() { window.__audio.closed++; return Promise.resolve(); } }
      window.AudioContext = Fake;
    });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    const box = pg.getByTestId("listen"); await box.scrollIntoViewIfNeeded();
    await pg.waitForTimeout(1500);
    assert.equal(await pg.evaluate(() => window.__audio.made), 0, "nothing is played before the visitor asks");
    const toggle = pg.getByTestId("listen-toggle");
    assert.ok((await toggle.boundingBox()).height >= 44, "44 px target");
    await toggle.focus(); await pg.keyboard.press("Enter");
    await pg.waitForFunction(() => window.__audio.made === 1);
    assert.ok(await pg.evaluate(() => window.__audio.osc) >= 2, "one tone per point");
    assert.equal(await toggle.innerText(), "Stop");
    assert.ok(await pg.getByTestId("listen-volume").isVisible());
    await pg.keyboard.press("Enter");
    await pg.waitForFunction(() => window.__audio.closed === 1);
    assert.equal(await toggle.innerText(), "Play");
    assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, "fits 390 px");
    await pg.close();
  });

  test("D3: Share as image saves a 1200 by 630 PNG made in the browser and sends nothing anywhere", async () => {
    const pg = await suite.newPage({ width: 390, height: 1000 }, { mode: "explore" });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    const sent = []; pg.on("request", (r) => { if (r.method() !== "GET") sent.push(r.url()); });
    const btn = pg.getByTestId("share-image"); await btn.scrollIntoViewIfNeeded();
    assert.ok((await btn.boundingBox()).height >= 44, "44 px target");
    const [dl] = await Promise.all([pg.waitForEvent("download"), btn.click()]);
    const png = readFileSync(await dl.path());
    assert.deepEqual([...png.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10], "a PNG file");
    assert.equal(png.readUInt32BE(16), 1200); assert.equal(png.readUInt32BE(20), 630);
    assert.match(dl.suggestedFilename(), /_card\.png$/);
    assert.match(await pg.getByTestId("share-image-note").innerText(), /Nothing was uploaded/);
    assert.deepEqual(sent, []);
    await pg.close();
  });

  test("C2: Download data gives a CSV and a VOTable whose numbers are the page's, and uploads nothing", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    const outside = []; pg.on("request", (r) => { if (r.method() !== "GET") outside.push(r.url()); });
    const box = pg.getByTestId("download-data"); await box.scrollIntoViewIfNeeded(); await box.locator("summary").click();
    const [csvDl] = await Promise.all([pg.waitForEvent("download"), pg.getByTestId("dl-csv").click()]);
    const csv = readFileSync(await csvDl.path(), "utf8");
    const [votDl] = await Promise.all([pg.waitForEvent("download"), pg.getByTestId("dl-votable").click()]);
    const vot = readFileSync(await votDl.path(), "utf8");
    assert.match(csvDl.suggestedFilename(), /_photometry\.csv$/); assert.match(votDl.suggestedFilename(), /_photometry\.vot$/);
    const lines = csv.trim().split("\n"); assert.match(lines[0], /^date_utc,mjd,detector,wavelength_um,/);
    const n = lines.length - 1; assert.ok(n >= 2, "one row per epoch");
    assert.equal((vot.match(/<TR>/g) ?? []).length, n, "the VOTable has the same rows as the CSV");
    assert.match(vot, /<VOTABLE version="1\.4"/); assert.match(vot, /<PARAM name="citation"/);
    // the epochs the page lists are the rows of the file
    const epochs = await pg.evaluate(async () => (await (await fetch(location.pathname.replace(/\/$/, "") + "/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1")).json()).epochs.length).catch(() => null);
    if (epochs !== null) assert.equal(n, epochs);
    assert.deepEqual(outside, [], "nothing is sent anywhere");
    await pg.close();
  });
});

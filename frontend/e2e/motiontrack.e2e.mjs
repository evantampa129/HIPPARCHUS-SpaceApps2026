// Browser test of the measured motion-track panel (item "motion track"), OFFLINE on the SYNTHETIC dataset. The proper-motion answer itself is served by the
// test (page.route on a local URL, no network), because the synthetic target has no stored proper-motion evidence: what is tested is the drawing and the
// playback, not the science. Also checks that a 404 draws nothing and that the panel fits at 390 px.
//   npm run build && node --test e2e/motiontrack.e2e.mjs
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();
// The query of the stored preset star, as it appears in the page address.
const PRESET = "ra=76.956&dec=30.401&detector=SPHEREx-D1";

// Build one measured position a number of years after the start.
const at = (yr, i) => ({ obs_id: `SYN_${i}`, mjd: 60000 + yr * 365.25, ra: 76.956 + (2 * yr) / 3600 / Math.cos((30.401 * Math.PI) / 180), dec: 30.401 - yr / 3600,
  sx_px: 0.1, sy_px: 0.1, pix_arcsec: 6.15, selected: true });
// A made-up motion track returned by the mocked route.
const TRACK = { label: "EXPERIMENTAL", name: "Synthetic mover", published: null,
  fit: { status: "measured", ref_ra_deg: 76.956, ref_dec_deg: 30.401, t0_mjd: 60000, mu_E_arcsec_yr: 2, mu_N_arcsec_yr: -1, mu_E_err: 0.1, mu_N_err: 0.1, n_selected: 5, baseline_days: 730 },
  epochs: [-1, -0.5, 0, 0.5, 1].map(at) };

// A made-up summary returned with the track.
const SUMMARY = { name: "Synthetic mover", label: "EXPERIMENTAL", speed_arcsec_yr: 2.236, speed_err: 0.14, bearing_deg: 116.6, compass: "east-south-east", baseline_days: 730, n_epochs: 5,
  parallax_mas: 100, parallax_source: "synthetic test value", old_speed_arcsec_yr: 2.3, old_speed_err: 0.15, gaia_note: null,
  catalogues: [{ label: "Gaia DR3", source: "synthetic test row", reliable: true, speed_arcsec_yr: 2.25, bearing_deg: 116, difference_sigma: -0.1, agrees: true }] };

describe("Motion-track panel on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Open the page with the motion-track response mocked to the given track.
  const open = async (viewport, track) => {
    const page = await suite.newPage(viewport);
    // The server says which presets have a stored track; this mock stands for a server that has one (the page does not ask for a track otherwise).
    await page.route(/\/targets(\?.*)?$/, async (r) => {
      const res = await r.fetch();
      const body = (await res.json()).map((t) => ({ ...t, has_motion_track: !!track }));
      await r.fulfill({ response: res, json: body });
    });
    await page.route("**/motion_track/*", (r) => (track ? r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(track) })
      : r.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "none" }) })));
    await page.route("**/motion_summary/*", (r) => (track ? r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(SUMMARY) })
      : r.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "none" }) })));
    await page.goto(`${base}/?${PRESET}&autorun=0`);
    await page.getByRole("tab", { selected: true }).waitFor();
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByRole("button", { name: "Inspect native pixels" }).waitFor({ timeout: 60000 });
    return page;
  };

  test("the panel is labelled EXPERIMENTAL, states the fit, and plays frame by frame", async () => {
    const page = await open({ width: 1300, height: 1000 }, TRACK);
    const panel = page.getByTestId("motion-track");
    await panel.waitFor();
    const text = await panel.innerText();
    assert.match(text, /EXPERIMENTAL/);
    assert.match(text, /Fitted motion 2\.00 ± 0\.10 arcsec\/yr east, -1\.00 ± 0\.10 north/);
    assert.match(text, /Not a detection claim/);
    assert.match(await page.getByTestId("motion-track-svg").getAttribute("aria-label"), /Synthetic mover: Fitted motion/);
    assert.equal(await page.locator("[data-testid=motion-track-svg] circle").count(), 1, "frame 1 shows one point");
    assert.match(await page.getByTestId("motion-frame").innerText(), /^1 of 5: SYN_0/);
    await page.getByTestId("motion-slider").fill("3");
    assert.equal(await page.locator("[data-testid=motion-track-svg] circle").count(), 4);
    assert.match(await page.getByTestId("motion-frame").innerText(), /^4 of 5: SYN_3/);
    assert.equal(await page.locator("[data-testid=motion-track-svg] polyline.trail").count(), 1, "the points seen so far are joined by a trail");
    assert.deepEqual(await page.getByTestId("motion-speed").locator("option").allInnerTexts(), ["0.5×", "1×", "2×", "4×"]);
    await page.getByTestId("motion-speed").selectOption("4");
    await page.getByTestId("motion-play").click();
    await page.getByTestId("motion-frame").filter({ hasText: /^5 of 5/ }).waitFor({ timeout: 8000 });
    assert.equal(await page.locator("[data-testid=motion-track-svg] circle").count(), 5);
    assert.equal(await page.getByTestId("motion-play").innerText(), "Play", "playback stops at the last epoch");
    await page.close();
  });

  test("no evidence (404) draws nothing", async () => {
    const page = await open({ width: 1300, height: 1000 }, null);
    await page.waitForTimeout(500);
    assert.equal(await page.getByTestId("motion-track").count(), 0);
    await page.close();
  });

  test("the panel does not overflow at 390 px", async () => {
    const page = await open({ width: 390, height: 900 }, TRACK);
    await page.getByTestId("motion-track").waitFor();
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert.ok(over <= 1, `horizontal overflow of ${over}px`);
    const box = await page.getByTestId("motion-track-svg").boundingBox();
    assert.ok(box.width <= 390 && box.width > 200);
    await page.close();
  });
  test("motion first: the sentence with speed and direction, the catalogue value with its source and the earlier fit are on the page; a 404 draws nothing", async () => {
    const page = await open({ width: 1300, height: 1000 }, TRACK);
    await page.getByTestId("motion-first").waitFor();
    assert.equal(await page.getByTestId("motion-sentence").innerText(), "Moves 2.2\u2033 per year toward the east south east.");
    assert.match(await page.getByTestId("motion-catalogues").innerText(), /Gaia DR3: 2\.25\u2033 per year \(agrees with the fit.*Source: synthetic test row/s);
    assert.match(await page.getByTestId("motion-first").innerText(), /earlier fit gave 2\.30 \u00b1 0\.15.*kept for comparison/s);
    await page.close();
    const none = await open({ width: 1300, height: 1000 }, null);
    assert.equal(await none.getByTestId("motion-first").count(), 0);
    await none.close();
  });
});

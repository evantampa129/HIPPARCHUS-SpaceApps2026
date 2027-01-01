// Regenerates the README screenshots of the app that screenshots.mjs does not write, and adds the feature screenshots (docs/img/ui_*.png).
// The REAL local build, stored listings only (HIPPARCHUS_PUBLIC=1), every non-local request refused, nothing downloaded. Not a test.
//   npm run build && HIPPARCHUS_SHOTS_CACHE=<directory of stored cutouts> node e2e/readme_shots.mjs [name ...]
// RULE CHANGE (owner, home redesign): a case card opens its answer through a link (it was a button). What each test asserts is unchanged.
import { startSuite } from "./harness.mjs";
import { join } from "node:path";
// Folder of stored cutouts the screenshots are taken from.
const cache = process.env.HIPPARCHUS_SHOTS_CACHE ?? join("..", "data", "cache");
// Names of the shots to make; all of them when none is given.
const only = process.argv.slice(2);
const suite = await startSuite({ probePath: "/api/health", cacheDir: cache, env: { HIPPARCHUS_PUBLIC: "1" } });
const base = suite.base, out = "../docs/img/";
// Browser window size used for the shots.
const V = { width: 1300, height: 900 };
// One function per screenshot, keyed by its name.
const shots = {
  async rw_aur_result() {
    const page = await suite.newPage(V, { mode: "explore" });
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("case-rw_aur").getByRole("link").click();
    await page.getByTestId("result-view").waitFor({ timeout: 120000 });
    await page.getByTestId("stage").waitFor(); await page.waitForTimeout(800);
    await page.evaluate(() => window.scrollTo(0, 0)); await page.waitForTimeout(400);
    await page.screenshot({ path: out + "tester/02_rw_aur_result.png" }); await page.close();
  },
  async barnard_refusal() {
    const page = await suite.newPage(V, { mode: "explore" });
    await page.goto(`${base}/?autorun=0`);
    await page.getByTestId("case-barnard").getByRole("link").click();
    await page.getByTestId("result-view").waitFor({ timeout: 120000 }); await page.waitForTimeout(1500);
    await page.evaluate(() => window.scrollTo(0, 0)); await page.waitForTimeout(400);
    await page.screenshot({ path: out + "ui_barnard_refusal.png" }); await page.close();
  },
  async series_player() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    await page.goto(`${base}/?star=barnard`);   // The stored result of Barnard's Star, so the picture carries the stored label and no live-run wording
    await page.getByTestId("open-series").waitFor({ timeout: 120000 });
    await page.getByTestId("open-series").click();
    await page.getByTestId("epoch-section").waitFor();
    // a flagged frame: step until the FLAGGED label is drawn
    for (let i = 0; i < 60; i++) { if (await page.locator("[data-testid=frame-flagged], .frame-flag").count()) break; await page.getByTestId("step-forward").click(); }
    await page.waitForTimeout(600);
    await page.addStyleTag({ content: ".runtag { display: none !important; }" });   // the run tag carries the date of this run: no development date goes into a public picture
    await page.getByTestId("epoch-section").screenshot({ path: out + "ui_series_player.png" });
    // The Gaia DR3 and CatWISE2020 overlay pictures need the live catalogues: readme_shots_catalogues.mjs takes them; this offline run must not overwrite them.
    await page.close();
  },
  async mover_example() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    page.setDefaultTimeout(90000);
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    const analyzed = []; page.on("request", (r) => { if (/\/analyze\?/.test(r.url())) analyzed.push(r.url()); });
    await page.getByTestId("result-view").waitFor({ timeout: 120000 });
    analyzed.length = 0;
    await page.getByTestId("movers-example").click();
    await page.getByTestId("movers-example-what").waitFor();
    await page.getByTestId("mover-overlay").waitFor();
    // The example is the stored one: its own name and no other target's, seven frames, no live analysis, no ?star= left in the address.
    await page.waitForTimeout(900);   // the page rewrites its address after a short delay
    const head = await page.getByTestId("result-view").innerText();
    if (!/Kleopatra/.test(head) || /RW Aur/i.test(head)) throw new Error("the example result carries the wrong name: " + head.slice(0, 120));
    // A moving object is never called a star, and no brightness verdict is given for it.
    if (!/tracked across 7 frames; no brightness comparison is made for a moving object/.test(head)) throw new Error("the example headline is not the moving-object wording: " + head.slice(0, 160));
    if (/\bstar\b/i.test(head)) throw new Error("the example result calls the moving object a star: " + (head.match(/.{30}\bstar\b.{30}/i) ?? [""])[0]);
    if (analyzed.length) throw new Error("the example started an /analyze request: " + analyzed.join(" "));
    // A moving object has no comparison, so the "photos · good enough to use · pick one to compare" line is not shown.
    if (await page.getByTestId("timeline-count").count()) throw new Error("the moving object still shows the pick-one-to-compare line");
    if (/pick one to compare/.test(head)) throw new Error("the moving object still says pick one to compare");
    if (/star=/.test(page.url())) throw new Error("a star id is left in the address: " + page.url());
    if (!/Frame 1 of 7\b/.test(await page.getByTestId("frame-caption").innerText())) throw new Error("the example does not show seven frames");
    await page.waitForTimeout(600);
    await page.getByTestId("epoch-section").screenshot({ path: out + "ui_mover_example.png" }); await page.close();
  },
  async movers() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    page.setDefaultTimeout(60000);
    try {
      await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
      await page.getByTestId("open-series").waitFor();
      await page.getByTestId("open-series").click();
      await page.getByTestId("epoch-section").waitFor();
      await page.getByTestId("find-movers").click();
      await page.getByTestId("movers-summary").waitFor({ timeout: 120000 });
    } catch (e) { await page.screenshot({ path: "/tmp/claude-1000/movers_debug.png", fullPage: true }); throw e; }
    await page.waitForTimeout(800);
    await page.getByTestId("series-card").screenshot({ path: out + "ui_movers.png" });
    await page.getByTestId("epoch-section").screenshot({ path: out + "ui_movers_player.png" }); await page.close();
  },
  async animation() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    page.setDefaultTimeout(90000);
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await page.getByTestId("open-series").waitFor({ timeout: 120000 });
    await page.getByTestId("open-series").click();
    await page.getByTestId("download-animation").waitFor();
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId("download-animation").click()]);
    await dl.saveAs("../local/animation_check.gif");
    await page.waitForTimeout(600);
    await page.getByTestId("epoch-section").screenshot({ path: out + "ui_animation.png" }); await page.close();
  },
  async compass() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    page.setDefaultTimeout(90000);
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await page.getByTestId("open-series").waitFor({ timeout: 120000 });
    await page.getByTestId("open-series").click();
    await page.getByTestId("frame-compass").waitFor();
    await page.waitForTimeout(600);
    await page.getByTestId("epoch-frame").screenshot({ path: out + "ui_compass.png" }); await page.close();
  },
  async player_keys() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    page.setDefaultTimeout(90000);
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await page.getByTestId("open-series").waitFor({ timeout: 120000 });
    await page.getByTestId("open-series").click();
    await page.getByTestId("player-keys-hint").waitFor();
    await page.getByTestId("epoch-section").scrollIntoViewIfNeeded();
    await page.keyboard.press("ArrowRight"); await page.keyboard.press("ArrowRight"); await page.waitForTimeout(500);
    const col = await page.getByTestId("player-keys-hint").locator("..").boundingBox();
    const opts = await page.locator(".player-opts").boundingBox();
    await page.screenshot({ path: out + "ui_player_keys.png", clip: { x: col.x - 6, y: col.y - 6, width: col.width + 12, height: opts.y + opts.height - col.y + 12 } }); await page.close();
  },
  async citation() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    page.setDefaultTimeout(90000);
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await page.getByTestId("copy-citation").waitFor({ timeout: 120000 });
    await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: async () => undefined }, configurable: true }));
    await page.getByTestId("copy-citation").click();
    await page.getByTestId("citation-note").waitFor();
    await page.getByTestId("series-card").screenshot({ path: out + "ui_citation.png" }); await page.close();
  },
  async form_path() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    page.setDefaultTimeout(90000);
    // Barnard's Star at its catalogue (SIMBAD, J2000) position with its catalogue proper motion, as a LIVE analysis (Quick look), so the path comes from the form.
    await page.goto(`${base}/?ra=269.4463&dec=4.7667&epoch=2026&pm_ra=-801.551&pm_dec=10362.394&detector=SPHEREx-D6&autorun=0`);
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    const quick = page.getByTestId("quick-look");
    if (await quick.waitFor({ timeout: 8000 }).then(() => true, () => false)) await quick.click();
    await page.getByTestId("show-motion").waitFor({ timeout: 120000 });
    await page.waitForTimeout(800);
    await page.getByTestId("epoch-section").screenshot({ path: out + "ui_form_path.png" }); await page.close();
  },
  async suggested_pairs() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    page.setDefaultTimeout(90000);
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
    await page.getByTestId("suggested-pairs").waitFor();
    await page.getByTestId("suggested-pair").first().click();
    await page.waitForTimeout(2500);
    await page.getByTestId("series-card").screenshot({ path: out + "ui_suggested_pairs.png" }); await page.close();
  },
  async coadds() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("coadd-card-tools").waitFor({ timeout: 120000 });
    await page.getByTestId("open-detector-coadds").click();
    await page.getByTestId("detector-coadds").waitFor({ timeout: 120000 }); await page.waitForTimeout(800);
    await page.getByTestId("coadd-card-tools").screenshot({ path: out + "ui_coadds.png" }); await page.close();
  },
  async rdra_asassn() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await page.goto(`${base}/?autorun=0`);
    await page.getByRole("button", { name: "R Draconis", exact: true }).first().click();
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("optical-check").waitFor({ timeout: 180000 }); await page.waitForTimeout(600);
    await page.getByTestId("optical-check").screenshot({ path: out + "ui_rdra_asassn.png" }); await page.close();
  },
  async motion_parallax() {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await page.goto(`${base}/?ra=269.4463&dec=4.7667&detector=SPHEREx-D6&autorun=0`);
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("motion-first").waitFor({ timeout: 180000 }); await page.waitForTimeout(600);
    await page.getByTestId("motion-first").screenshot({ path: out + "ui_motion_parallax.png" }); await page.close();
  },
};
try {
  // Run the chosen shots one by one.
  for (const [name, fn] of Object.entries(shots)) {
    if (only.length && !only.includes(name)) continue;
    try { await fn(); console.log("ok", name); } catch (e) { console.log("FAILED", name, String(e.message).split("\n")[0]); }
  }
} finally { await suite.stop(); }

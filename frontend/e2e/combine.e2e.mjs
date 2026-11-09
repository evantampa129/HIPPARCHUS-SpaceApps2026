// Browser suite of the EXPLORATORY combination views (image combination, co-added spectrum, predicted-motion overlay), OFFLINE and guarded:
// the SYNTHETIC cutout dataset (generated pixels, backend/scripts/synthetic_cutouts.py), HIPPARCHUS_OFFLINE=1, the Python outbound guard, and every
// non-local browser request aborted. The components are driven on a test host page (combine-host.html), because App.tsx does not mount them yet:
// the backend is the demo app plus the api_combine router (backend/tests/e2e_hosts/combine_host.py). This is NOT a test of App.tsx.
//   npm run build && HIPPARCHUS_PYTHON=<python> node --test e2e/combine.e2e.mjs
// HIPPARCHUS_E2E_REQUIRED=1 turns a missing prerequisite into a failure instead of a skip.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
// The reason the suite cannot run here (the combine host page must be built too).
const missing = missingPrerequisite([[join(root, "frontend", "dist", "combine-host.html"), "frontend/dist/combine-host.html is missing: run `npm run build` first"]]);
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("Combination views on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base, page, external, epochs;

  // Start the guarded offline backend and browser.
  before(async () => {
    if (missing) throw new Error(`prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/health", cacheDir: join(demoDir, "cache"), synthetic: true,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir },
      appModule: "combine_host:app", appDir: join(root, "backend", "tests", "e2e_hosts") });
    ({ base, external } = suite);
    page = await suite.newPage({ width: 1300, height: 1000 });
    const a = await (await fetch(`${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1`)).json();
    epochs = a.epochs;                                           // 4 D1 epochs: three at 1.100 um, one at 1.250 um
    await page.goto(`${base}/combine-host.html?target=rw_aur`);
    await page.getByTestId("combine-panel").waitFor({ timeout: 60000 });
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  // Tick the given epochs in the epoch list.
  const pick = async (ids) => {
    for (const cb of await page.locator('[data-testid="combine-panel"] fieldset.cb-epochs input[type=checkbox]').all()) if (await cb.isChecked()) await cb.uncheck();
    for (const id of ids) await page.locator("label.check", { hasText: id }).first().locator("input").check();
  };
  // The radio button of one combination operation.
  const op = (label) => page.getByRole("radio", { name: label });
  // The status line of the combination panel.
  const status = () => page.getByTestId("combine-status");

  test("the panel states that it is exploratory before anything is chosen, and asks for epochs", async () => {
    const txt = await page.getByTestId("combine-notice").innerText();
    assert.match(txt, /Exploratory visualisation, not a measurement/);
    assert.match(txt, /only the valid pairs of the comparison/);
    assert.match(await status().innerText(), /Choose epochs/);
    assert.equal(await status().getAttribute("aria-live"), "polite");
    assert.equal(await page.getByRole("button", { name: "Show", exact: true }).isDisabled(), true);
  });

  test("a co-add of three compatible epochs: result image, validity map, legend, statistics, notice that it is not a measurement", async () => {
    const ids = epochs.filter((e) => Math.abs(e.wavelength_um - 1.1) < 0.01).map((e) => e.obs_id);
    assert.equal(ids.length, 3);
    await pick(ids);
    await op("Sum (co-add)").check();
    await page.getByRole("button", { name: "Show", exact: true }).click();
    await page.getByTestId("combine-result").waitFor({ timeout: 30000 });
    assert.match(await status().innerText(), /Result ready: Sum \(co-add\) of 3 epochs; \d+ of \d+ pixels valid/);
    const notice = await page.getByTestId("compat-notice").innerText();
    assert.match(notice, /Exploratory visualisation, not a measurement/);
    assert.match(notice, /passes the compatibility rule/);
    assert.doesNotMatch(notice, /does not satisfy/);
    const imgs = page.locator('[data-testid="combine-result"] img');
    assert.equal(await imgs.count(), 2);
    await page.waitForFunction(() => [...document.querySelectorAll('[data-testid="combine-result"] img')].every((i) => i.complete && i.naturalWidth === 320));
    assert.match(await imgs.nth(0).getAttribute("alt"), /Sum \(co-add\) of .* Exploratory, not a measurement/);
    assert.match(await page.getByTestId("legend").innerText(), /MJy\/sr, asinh stretch/);
    const result = await page.getByTestId("combine-result").innerText();
    assert.match(result, /Valid\s+\d+ \(\d+\.\d%\)/); assert.match(result, /Robust scatter/); assert.match(result, /Weights\s+(ivar|none)/);
  });

  test("the response behind the image is exploratory, bounded and reports exclusions and the bad flag planes", async () => {
    const ids = epochs.map((e) => e.obs_id);
    const d = await (await fetch(`${base}/api/combine/${(await (await fetch(`${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1`)).json()).analysis_id}?epochs=${ids.slice(0, 3).join(",")}&op=mean`)).json();
    assert.equal(d.is_measurement, false); assert.ok(d.bad_planes.includes("OUTLIER")); assert.equal(d.excluded_pixels.length, 3);
    assert.ok(d.shape[0] <= 128 && d.shape[1] <= 128);
  });

  test("the common brightness scale option changes the scale the legend reports", async () => {
    const own = await page.getByTestId("legend").innerText();
    await page.getByLabel("Common brightness scale with the epochs").check();
    await page.getByRole("button", { name: "Show", exact: true }).click();
    await page.getByTestId("combine-result").getByText(/common scale with the epochs/).waitFor({ timeout: 30000 });
    assert.notEqual(await page.getByTestId("legend").innerText(), own);
    await page.getByLabel("Common brightness scale with the epochs").uncheck();
  });

  test("a mixed-wavelength selection is shown as visual only, with the reason", async () => {
    const far = epochs.find((e) => e.wavelength_um > 1.2).obs_id, near = epochs.find((e) => Math.abs(e.wavelength_um - 1.1) < 0.01).obs_id;
    await pick([near, far]);
    await op("Difference A − B").check();
    await page.getByRole("button", { name: "Show", exact: true }).click();
    await page.getByTestId("combine-result").getByText(/does not satisfy the measurement compatibility rule/).waitFor({ timeout: 30000 });
    const t = await page.getByTestId("combine-result").innerText();
    assert.match(t, /Visual only, not a measurement/);
    assert.match(t, /half a channel/);
    assert.match(await page.getByTestId("legend").innerText(), /MJy\/sr/);
  });

  test("significance map uses the fixed ±5 sigma legend; a difference of three epochs is refused before any request", async () => {
    const near = epochs.filter((e) => Math.abs(e.wavelength_um - 1.1) < 0.01).map((e) => e.obs_id);
    await pick(near.slice(0, 2));
    await op("Significance map").check();
    await page.getByRole("button", { name: "Show", exact: true }).click();
    await page.getByTestId("legend").filter({ hasText: "sigma" }).waitFor({ timeout: 30000 });
    assert.match(await page.getByTestId("legend").innerText(), /-5\.000.*5\.000/s);
    assert.match(await page.getByTestId("combine-result").innerText(), /about 1 for noise alone/);
    await pick(near);
    assert.equal(await page.getByRole("button", { name: "Show", exact: true }).isDisabled(), true);
    assert.match(await page.locator('[data-testid="combine-panel"] p.hint').first().innerText() + await page.locator('[data-testid="combine-panel"]').innerText(), /needs exactly two epochs/);
    await op("Sum (co-add)").check();
  });

  test("keyboard only: Space ticks an epoch, Enter in the form shows the result, the status is announced", async () => {
    await pick([]);
    const boxes = page.locator('[data-testid="combine-panel"] fieldset.cb-epochs input[type=checkbox]');
    await boxes.nth(0).focus(); await page.keyboard.press("Space");
    await boxes.nth(1).focus(); await page.keyboard.press("Space");
    assert.equal(await boxes.nth(0).isChecked(), true); assert.equal(await boxes.nth(1).isChecked(), true);
    await op("Mean").focus(); await page.keyboard.press("Space");
    await page.getByRole("button", { name: "Show", exact: true }).focus(); await page.keyboard.press("Enter");
    await page.getByText(/Result ready: Mean of 2 epochs/).waitFor({ timeout: 30000 });
  });

  test("the predicted-motion overlay on RW Aurigae is a labelled prediction from the stored proper motion", async () => {
    const svg = page.getByTestId("motion-overlay");
    await svg.waitFor({ timeout: 10000 });
    assert.match(await svg.getAttribute("aria-label"), /prediction from stored proper motion, not a detection/);
    const note = await page.getByTestId("motion-notice").innerText();
    assert.match(note, /Prediction from stored proper motion, not a detection/);
    assert.match(note, /7\.23 mas\/yr in RA·cos δ, -20\.33 mas\/yr in Dec \(submission\/evidence\/catalog_match\.json\)/);
    await page.getByLabel("Show predicted positions (stored proper motion)").uncheck();
    assert.equal(await page.getByTestId("motion-overlay").count(), 0);
    await page.getByLabel("Show predicted positions (stored proper motion)").check();
  });

  test("the co-added spectrum: caveat with the date range, bins from the measured exposures, window selector", async () => {
    const box = page.getByTestId("coadd-spectrum");
    await box.getByText(/Co-added spectrum ready: \d+ wavelength bins from \d+ exposures/).waitFor({ timeout: 60000 });
    const notice = await page.getByTestId("coadd-notice").innerText();
    assert.match(notice, /Co-add of measurements taken at different times/); assert.match(notice, /span \d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2}/); assert.match(notice, /not a snapshot/);
    assert.ok(await box.locator("svg").count() >= 1);
    assert.match(await box.locator("svg").first().getAttribute("aria-label"), /Co-added flux versus wavelength: \d+ bins of \d+ exposures taken between/);
    const opts = await box.getByLabel("Time window").locator("option").allInnerTexts();
    assert.ok(opts.length >= 3 && opts[0] === "All dates" && opts.at(-1).startsWith("Custom"), opts.join("|"));
    const all = Number((await box.getByTestId("coadd-status").innerText()).match(/from (\d+) exposures/)[1]);
    await box.getByLabel("Time window").selectOption({ index: 1 });
    await box.getByText(/Co-added spectrum ready|No exposure is left/).waitFor();
    await page.waitForFunction((n) => { const m = document.querySelector('[data-testid="coadd-status"]').textContent.match(/from (\d+) exposures/); return m && Number(m[1]) < n; }, all, { timeout: 30000 });
    await box.getByLabel("Time window").selectOption("all");
    await page.waitForFunction((n) => { const m = document.querySelector('[data-testid="coadd-status"]').textContent.match(/from (\d+) exposures/); return m && Number(m[1]) === n; }, all, { timeout: 30000 });
  });

  test("a bad bin width is explained, not sent", async () => {
    const box = page.getByTestId("coadd-spectrum");
    await box.getByLabel(/Bin width/).fill("-1");
    await box.getByText("The bin width must be a number between 0 and 2 µm.").waitFor();
    assert.equal(await box.getByLabel(/Bin width/).getAttribute("aria-invalid"), "true");
    await box.getByLabel(/Bin width/).fill("");
    await box.getByText(/Co-added spectrum ready/).waitFor({ timeout: 30000 });
  });

  test("CSV export of the displayed spectrum carries the provenance and the caveat", async () => {
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download this spectrum (CSV)" }).click()]);
    assert.match(dl.suggestedFilename(), /^hipparchus_coadd_spectrum_[0-9a-f]{16}\.csv$/);
    const csv = readFileSync(await dl.path(), "utf8");
    const head = csv.split("\n").filter((l) => l.startsWith("#")).join("\n");
    assert.match(head, /EXPLORATORY, not a calibrated spectrum/); assert.match(head, /DIFFERENT TIMES \(\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2}; time window: all dates\)/);
    assert.match(head, /Provenance: analysis [0-9a-f]{16}; RA 76\.956 Dec 30\.401; detectors SPHEREx-D1/); assert.match(head, /Data: SPHEREx .*exposures used/);
    const rows = csv.split("\n").filter((l) => l && !l.startsWith("#"));
    assert.match(rows[0], /^detector,lambda_um/); assert.ok(rows.length >= 2);
    assert.match(rows[1], /^SPHEREx-D1,1\.\d+,/);
  });

  test("the per-exposure spectral explorer and the two-epoch comparison are still there", async () => {
    await page.getByRole("heading", { name: /Spectral Explorer/ }).waitFor();
    assert.match(await page.locator("main").innerText(), /Single exposures only/);
    await page.getByRole("heading", { name: "Compare two epochs" }).waitFor();
  });

  test("accessibility structure of the new views (DOM-level audit, not axe): names, labels, live regions, unique ids", async () => {
    const bad = await page.evaluate(() => {
      const out = [];
      const root = document.querySelector('[data-testid="combine-panel"]'), co = document.querySelector('[data-testid="coadd-spectrum"]');
      for (const scope of [root, co]) {
        for (const el of scope.querySelectorAll("input, select, button")) {
          const name = (el.getAttribute("aria-label") || "").trim() || [...(el.labels ?? [])].map((l) => l.textContent.trim()).join("") || el.textContent.trim();
          if (!name) out.push(`unnamed control <${el.tagName.toLowerCase()}>`);
        }
        for (const img of scope.querySelectorAll("img")) if (!img.alt.trim()) out.push("image without alt");
        for (const s of scope.querySelectorAll("svg[role=img]")) if (!(s.getAttribute("aria-label") || "").trim()) out.push("svg without a name");
        if (!scope.querySelector('[aria-live="polite"][role="status"]')) out.push("no polite status region");
        if (!scope.querySelector('[role="note"]')) out.push("notice is not a note");
        const h = scope.querySelector("h2"); if (!h || !scope.getAttribute("aria-labelledby") || document.getElementById(scope.getAttribute("aria-labelledby")) !== h) out.push("section not labelled by its heading");
      }
      const ids = new Map(); for (const e of document.querySelectorAll("[id]")) ids.set(e.id, (ids.get(e.id) ?? 0) + 1);
      for (const [id, n] of ids) if (n > 1) out.push(`duplicate id ${id}`);
      for (const e of document.querySelectorAll("[aria-describedby],[aria-labelledby]")) for (const id of ((e.getAttribute("aria-describedby") ?? "") + " " + (e.getAttribute("aria-labelledby") ?? "")).split(/\s+/).filter(Boolean)) if (!document.getElementById(id)) out.push(`dangling reference ${id}`);
      return out;
    });
    assert.deepEqual(bad, []);
  });

  test("at phone width the page does not scroll sideways", async () => {
    const p = await suite.newPage({ width: 360, height: 800 });
    await p.goto(`${base}/combine-host.html?target=rw_aur`);
    await p.getByTestId("combine-panel").waitFor({ timeout: 60000 });
    await p.getByTestId("coadd-spectrum").getByText(/Co-added spectrum ready/).waitFor({ timeout: 60000 });
    const labels = p.locator("label.check", { hasText: epochs[0].obs_id }).first();
    await labels.locator("input").check(); await p.locator("label.check", { hasText: epochs[1].obs_id }).first().locator("input").check();
    await p.getByRole("button", { name: "Show", exact: true }).click();
    await p.getByTestId("combine-result").waitFor({ timeout: 30000 });
    assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), "horizontal page scroll at 360 px");
  });

  test("Barnard's Star (saturated epochs): the overlay shows the large stored proper motion; rejected epochs are labelled", async () => {
    const p = await suite.newPage({ width: 1300, height: 1000 });
    await p.goto(`${base}/combine-host.html?target=barnard`);
    await p.getByTestId("combine-panel").waitFor({ timeout: 60000 });
    const ids = await p.locator('[data-testid="combine-panel"] fieldset.cb-epochs label.check').evaluateAll((ls) => ls.map((l) => l.querySelector(".mono").textContent));
    assert.ok(ids.length >= 2);
    for (const id of ids.slice(0, 2)) await p.locator("label.check", { hasText: id }).first().locator("input").check();
    await p.getByRole("button", { name: "Show", exact: true }).click();
    await p.getByTestId("combine-result").waitFor({ timeout: 30000 });
    const t = await p.getByTestId("combine-result").innerText();
    assert.match(t, /Visual only/); assert.match(t, /Rejected by the quality checks/);
    const note = await p.getByTestId("motion-notice").innerText();
    assert.match(note, /-801\.551 mas\/yr in RA·cos δ, 10362\.394 mas\/yr in Dec/);
  });

  test("no request left the machine, and no download happened", () => {
    assert.deepEqual(external, []);
    assert.deepEqual(suite.attempts(), []);
  });
});

// Browser tests (OFFLINE, SYNTHETIC dataset). Each test names the item it guards.
//   npm run build && node --test e2e/stagea8.e2e.mjs
// RULE CHANGE (owner, home redesign): a case card opens its answer through a link (it was a button). What each test asserts is unchanged.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { checkGolden } from "./golden.mjs";
import { lint, openEverything, visibleText } from "./renderedLint.mjs";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("Round A8 on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Opens the stored result "case-rw_aur" with every comparison replaced by the given numbers (or none), and returns the page.
  const openStored = async (patch, { width = 1300 } = {}) => {
    const pg = await suite.newPage({ width, height: 1000 }, { mode: "explore", folds: "open" });
    await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => {
      const res = await r.fetch(); const ct = res.headers()["content-type"] ?? "";
      if (!ct.includes("json")) return r.fulfill({ response: res });
      const j = await res.json();
      patch(j);
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?autorun=0`);
    await pg.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    return pg;
  };
  // A response patch that marks every comparison as changed with fixed numbers, plus the given overrides.
  const numbers = (o) => (j) => { for (const c of j.comparisons ?? []) Object.assign(c, { changed: true, significance: 175, flux_ratio: 2.56, calibration_floor: 0.0234, calibration_floor_conservative: 0.1003 }, o); };

  test("A8 item 1: the one-word verdict and the chip agree for every kind (both floors pass, central only, no change, refused)", async () => {
    const cases = [
      ["both floors pass, comparison star disagrees (RW Aurigae)", numbers({ significance_with_floor: 25.7, significance_with_floor_conservative: 6.1, control_check: "outside_floor" }), "Likely changed", "chip-likely"],
      ["central floor only (Epsilon Indi B live)", numbers({ significance_with_floor: 6.1, significance_with_floor_conservative: 1.7, control_check: "within_floor" }), "Not confirmed", "chip-likely"],
      ["no change (WISE 0855)", (j) => { for (const c of j.comparisons ?? []) Object.assign(c, { changed: false, significance: 1.3, significance_with_floor: 0.5, significance_with_floor_conservative: 0.1 }); }, "No clear change", "chip-notsig"],
      ["refused (Barnard's Star)", (j) => { j.comparisons = []; }, "We can't tell", "chip-refused"],
    ];
    for (const [name, patch, word, chipId] of cases) {
      const pg = await openStored(patch);
      const top = (await pg.getByTestId("verdict-word").innerText()).trim();
      const chip = (await pg.getByTestId("result-view").locator(`[data-testid^="chip-"]`).first().innerText()).replace(/^[▲≈✕\s]+/, "").trim();
      assert.equal(top, word, name);
      assert.equal(await pg.getByTestId("result-view").locator(`[data-testid="${chipId}"]`).count() > 0, true, `${name}: ${chipId}`);
      assert.equal(top, chip, `${name}: word ${top} versus chip ${chip}`);
      await pg.close();
    }
  });

  test("A8 item 1: a moving object (the Kleopatra example) has no verdict word and no chip, so there is nothing to disagree", async () => {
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
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.getByTestId("movers-example").first().click();
    await pg.getByTestId("target-checks-moving").waitFor({ timeout: 30000 });
    assert.equal(await pg.getByTestId("verdict-word").count(), 0);
    assert.equal(await pg.getByTestId("result-view").locator(`[data-testid^="chip-"]`).count(), 0);
    await pg.close();
  });
  test("A8 item 4: a pair picked from the suggested list shows its OWN reason, not the comparison-star sentence of the headline pair", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore", folds: "open" });
    await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => {
      const res = await r.fetch(); const ct = res.headers()["content-type"] ?? "";
      if (!ct.includes("json")) return r.fulfill({ response: res });
      const j = await res.json();
      const base = j.comparisons[0];
      const head = { ...base, pair_id: 9001, changed: true, significance: 175, flux_ratio: 2.56, calibration_floor: 0.0234, calibration_floor_conservative: 0.1003,
        significance_with_floor: 25.7, significance_with_floor_conservative: 6.1, control_check: "outside_floor", control_star: { ratio: 1.14, ratio_err: 0.09 } };
      const second = { ...base, pair_id: 9002, changed: true, significance: 18.5, flux_ratio: 1.3, calibration_floor: 0.0234, calibration_floor_conservative: 0.1003,
        significance_with_floor: 3.6, significance_with_floor_conservative: 1.4, control_check: "no_control_star", control_star: null, lambda_b_um: base.lambda_a_um };
      head.lambda_b_um = base.lambda_a_um;
      j.comparisons = [head, second];
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?autorun=0`);
    await pg.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    await pg.getByTestId("plain-answer").waitFor({ timeout: 60000 });
    assert.match(await pg.getByTestId("plain-answer").innerText(), /comparison star differs/, "the headline pair keeps its own sentence");
    const buttons = pg.getByTestId("suggested-pair");
    await buttons.first().waitFor();
    const n = await buttons.count();
    let picked = false;
    for (let i = 0; i < n; i++) {
      await buttons.nth(i).click();
      const t = await pg.getByTestId("plain-answer").innerText();
      if (/cautious calibration allowance|within the calibration allowance/.test(t) && !/comparison star differs/.test(t)) { picked = true; break; }
    }
    assert.equal(picked, true, "the second pair shows its own reason");
    await pg.close();
  });
  // Every chart: drawn at about scale 1, labels at least 12 px on screen, nothing clipped, a plot at least 190 px high.
  const chartAudit = (pg) => pg.evaluate(() => [...document.querySelectorAll(".series svg")].map((svg) => {
    const vb = svg.viewBox.baseVal, scale = svg.getBoundingClientRect().width / vb.width;
    const texts = [...svg.querySelectorAll("text")].map((t) => { const b = t.getBoundingClientRect(), o = svg.getBoundingClientRect(); return { t: t.textContent, px: parseFloat(getComputedStyle(t).fontSize) * scale, out: b.left < o.left - 1 || b.top < o.top - 1 || b.right > o.right + 1 || b.bottom > o.bottom + 1 }; });
    return { id: svg.closest("figure")?.dataset.testid ?? "mag", scale, height: svg.getBoundingClientRect().height, texts };
  }));
  for (const width of [1300, 390]) {
    test(`A8 item 5: the light curves are readable at ${width} px (labels >= 12 px on screen, none clipped, a plot at least 190 px high, the band is labelled)`, async () => {
      const pg = await openStored(numbers({ significance_with_floor: 25.7, significance_with_floor_conservative: 6.1, control_check: "within_floor" }), { width });
      await pg.getByTestId("light-curve").waitFor({ timeout: 60000 });
      const sci = await suite.newPage({ width, height: 1000 }, { mode: "science" });
      await sci.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
      await sci.getByRole("button", { name: "2. Analyze epochs" }).click();
      await sci.getByTestId("chart-flux").waitFor({ timeout: 60000 });
      for (const [name, page] of [["simple", pg], ["tools", sci]]) {
        await page.waitForTimeout(400);
        const audit = await chartAudit(page);
        assert.ok(audit.length >= 1, `${name}: a chart is drawn`);
        for (const c of audit) {
          assert.ok(c.scale > 0.9 && c.scale < 1.1, `${name} ${c.id}: drawn at scale ${c.scale.toFixed(2)}`);
          assert.ok(c.height - 52 >= 190, `${name} ${c.id}: plot height ${c.height - 52}`);
          for (const t of c.texts) { assert.ok(t.px >= 11.9, `${name} ${c.id}: "${t.t}" is ${t.px.toFixed(1)} px`); assert.equal(t.out, false, `${name} ${c.id}: "${t.t}" is clipped`); }
        }
      }
      assert.equal(await pg.getByTestId("chart-lightcurve-band-label").count(), 1);
      assert.match(await pg.getByTestId("chart-lightcurve-band-label").textContent(), /calibration allowance around the median level/);
      assert.match(await pg.getByTestId("chart-lightcurve").locator("figcaption").innerText(), /light band is the calibration allowance/);
      await pg.close(); await sci.close();
    });
  }
  test("A8 item 8: a slow live run says 'Time left: estimating…' from the start and then gives the estimate", async () => {
    const pg = await suite.newPage({ width: 1300, height: 900 }, { mode: "explore", folds: "open" });
    let release; const gate = new Promise((x) => { release = x; });
    let started = false;
    await pg.route("**/api/fov**", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_only = false; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
    await pg.route("**/api/progress/*", (r) => started
      ? r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ stage: "download", downloaded: 4, checked: 0, n: 8, pairs_done: 0, pairs_total: 0, stored: false, message: null }) })
      : r.fulfill({ status: 404, contentType: "application/json", body: "{}" }));
    await pg.route("**/api/analyze*", async (r) => { await gate; await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }).then((res) => r.fulfill({ response: res })); });
    await pg.goto(`${base}/?star=eps_indi_b`);
    await pg.getByTestId("live-offer").waitFor({ timeout: 60000 });
    await pg.getByTestId("start-live-run").click();
    const left = pg.getByTestId("time-left");
    await left.waitFor({ timeout: 10000 });
    assert.equal((await left.innerText()).trim(), "Time left: estimating…", "estimating from the start, before any step reports");
    started = true;
    await pg.waitForFunction(() => /left, by this run's own pace/.test(document.querySelector('[data-testid="time-left"]')?.textContent ?? ""), null, { timeout: 40000 });
    assert.match(await left.innerText(), /left, by this run's own pace; this can change\./);
    release(); await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.close();
  });
  test("A8 item 9: result -> moving-object example -> Back -> Forward returns to the example, not to the home page", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science", folds: "open" });
    await pg.route("**/api/explore/mover_example", async (r) => {
      const res = await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }); const j = await res.json();
      await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "ok", ra: 150.5, dec: 2.5, detector: "SPHEREx-D1", n_frames: j.epochs.length, example: true, what: "stub", tracks: [], detections: [] }) });
    });
    await pg.route("**/api/explore/mover_example/analysis", async (r) => {
      const res = await r.fetch({ url: `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` }); const j = await res.json();
      j.stored_example = { name: "Kleopatra", kind: "asteroid" }; j.analysis_id = "ffffffffffffffff"; j.comparisons = []; j.ra = 150.5; j.dec = 2.5;
      await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?star=rw_aur`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.waitForTimeout(900);
    await pg.getByTestId("movers-example").first().click();
    await pg.getByTestId("target-checks-moving").waitFor({ timeout: 30000 });
    assert.match(pg.url(), /example=moving/);
    await pg.goBack();
    await pg.getByTestId("result-view").waitFor({ timeout: 30000 });
    assert.equal(await pg.getByTestId("target-checks-moving").count(), 0, "Back shows the result before the example");
    assert.match(pg.url(), /star=rw_aur/);
    await pg.goForward();
    await pg.getByTestId("target-checks-moving").waitFor({ timeout: 30000 });
    assert.match(pg.url(), /example=moving/);
    assert.ok(pg.url().startsWith(base), "still in the app");
    // The example is never in the address together with a star or a position, and a reload on it shows the example again, read-only.
    const noMix = (u) => { const q = new URL(u).searchParams; assert.ok(!(q.has("example") && (q.has("star") || q.has("ra") || q.has("dec"))), `example with star/ra/dec in ${u}`); };
    noMix(pg.url());
    const live = []; pg.on("request", (rq) => { if (/\/api\/(analyze|explore\/(search|live))/.test(rq.url())) live.push(rq.url()); });
    await pg.reload();
    await pg.getByTestId("target-checks-moving").waitFor({ timeout: 30000 });
    assert.match(pg.url(), /example=moving/); noMix(pg.url());
    await pg.waitForTimeout(1500);
    assert.deepEqual(live.filter((u) => !/mover_example/.test(u)), [], "nothing live started by the reload");
    for (const b of lint(await (async () => { await openEverything(pg); return visibleText(pg); })())) assert.fail(`Kleopatra example: ${b}`);
    await pg.waitForTimeout(900);   // the address follows the form after 400 ms: it must still name the example alone
    assert.match(new URL(pg.url()).search, /^\?example=moving$/, `the address names the example alone: ${pg.url()}`);
    // The path a visitor takes: the logo goes home, RW Aurigae is opened from the gallery, and the address names the star and no longer the example.
    await pg.getByTestId("brand-home").click();
    await pg.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.waitForTimeout(900);
    assert.ok(new URL(pg.url()).searchParams.get("star") === "rw_aur" && !new URL(pg.url()).searchParams.has("example"), `star=rw_aur and no example= in ${pg.url()}`);
    noMix(pg.url());
    await pg.close();
  });

  test("A8 item 10: the Δm(λ) plot fits its x axis to the data, draws one time gap at a time and says the gap in days (1300 and 390 px)", async () => {
    for (const width of [1300, 390]) {
      const pg = await suite.newPage({ width, height: 1000 }, { mode: "science" });
      await pg.route("**/api/analyze*", async (r) => {
        const res = await r.fetch(); const j = await res.json();
        const base0 = j.comparisons[0];
        const mk = (n, lam, dt) => ({ ...base0, a: `${base0.a}-${n}`, b: `${base0.b}-${n}`, pair_id: `${base0.pair_id}-${n}`, lambda_a_um: lam, lambda_b_um: lam, dt_days: dt });
        j.comparisons = [base0, mk(1, 1.3, base0.dt_days ?? 100), mk(2, 2.2, base0.dt_days ?? 100), mk(3, 3.1, base0.dt_days ?? 100), mk(4, 4.0, 7)];
        j.comparisons[0] = { ...base0, lambda_a_um: 1.0, lambda_b_um: 1.0 };
        await r.fulfill({ response: res, body: JSON.stringify(j), contentType: "application/json" });
      });
      await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=1`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      const card = pg.getByTestId("dm-lambda"); await card.waitFor();
      assert.equal(await pg.getByTestId("dm-too-few").count(), 0, "the stubbed pairs are enough to draw");
      const span = await pg.getByTestId("dm-span").innerText();
      assert.match(span, /same time gap, \d+(?:\u2013\d+)? days, between the two photos/);
      assert.match(span, /not mixed in/, "another time gap exists and the caption says it is not mixed in");
      const m = await card.locator("svg").evaluate((svg) => {
        const vb = svg.viewBox.baseVal, r = svg.getBoundingClientRect();
        const xs = [...svg.querySelectorAll("text.tick")].map((t) => ({ t: t.textContent, px: parseFloat(getComputedStyle(t).fontSize) * (r.width / vb.width), box: t.getBoundingClientRect() }));
        return { scale: r.width / vb.width, ticks: xs, left: r.left, right: r.right };
      });
      assert.ok(Math.abs(m.scale - 1) < 0.02, `drawn at scale 1 (got ${m.scale})`);
      for (const t of m.ticks) { assert.ok(t.px >= 11.9, `label ${t.t} is ${t.px}px`); assert.ok(t.box.left >= m.left - 1 && t.box.right <= m.right + 1, `label ${t.t} inside the chart`); }
      assert.ok(await card.locator("[data-testid=dm-point]").count() <= 4, "the other time gap is not drawn");
      assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true);
      await pg.close();
    }
  });

  test("G1: the visible text of every stored result (all folds and tabs open, Simple and Tools view) follows the typography rules", async () => {
    const problems = [];
    for (const mode of ["explore", "science"]) {
      for (const star of ["rw_aur", "barnard", "wise0855"]) {
        const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode, folds: "open" });
        // The offline dataset has no WISE 0855 files, so for it the page gets the RW Aurigae numbers: this test reads the TEXT the page draws around a result, not the star's numbers (those are checked in pytest).
        await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => { const res = await r.fetch({ url: star === "wise0855" ? `${base}/api/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1` : r.request().url() }); await r.fulfill({ response: res }); });
        if (mode === "explore") { await pg.goto(`${base}/?autorun=0`); await pg.getByTestId(`case-${star}`).getByRole("link", { name: /Open/ }).click(); } else await pg.goto(`${base}/?star=${star}`);
        await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
        await pg.waitForTimeout(900);
        await openEverything(pg);
        for (const b of lint(await visibleText(pg))) problems.push(`[${mode} ${star}] ${b}`);
        await pg.close();
      }
    }
    assert.deepEqual([...new Set(problems)], [], "rendered text breaks the typography rules");
  });

  test("A8 item 10 (stored data): the stored RW Aurigae pairs draw the plot in Tools at 1300 and 390 px, from the 182\u2013188 day group, and the caption says why", async () => {
    const real = JSON.parse(readFileSync(new URL("./fixtures/rwaur_pairs.json", import.meta.url), "utf8")).comparisons;
    for (const width of [1300, 390]) {
      const pg = await suite.newPage({ width, height: 1000 }, { mode: "science" });
      await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => {
        const res = await r.fetch(); const ct = res.headers()["content-type"] ?? "";
        if (!ct.includes("json")) return r.fulfill({ response: res });
        const j = await res.json(); j.comparisons = real;
        await r.fulfill({ response: res, body: JSON.stringify(j) });
      });
      await pg.goto(`${base}/?star=rw_aur`);
      await pg.getByTestId("dm-lambda").waitFor({ timeout: 60000 });
      assert.equal(await pg.getByTestId("dm-too-few").count(), 0, `drawn, not "too few", at ${width} px`);
      assert.ok(await pg.locator("[data-testid=dm-point]").count() >= 3);
      const span = await pg.getByTestId("dm-span").innerText();
      assert.match(span, /the headline pair \(371 days\) has too few pairs; showing 182\u2013188 days \(6 pairs\)/);
      assert.match(span, /Drawn: 6 pairs with the same time gap, 182\u2013188 days, between the two photos/);
      assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, `fits ${width}px`);
      await pg.close();
    }
  });

  test("G5: the visible text of the home pages and of every stored result, with all folds and tabs open, equals its golden file", async () => {
    const problems = [];
    const snap = async (mode, name, open) => {
      const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode, folds: "open" });
      await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res }); });
      await open(pg);
      await pg.waitForTimeout(900);
        await openEverything(pg);
      // The golden text records the later blink frame, which alternates every 650 ms. We wait for the earlier one first, so that the later one has just
      // appeared when it is found and the text is read well inside its 650 ms.
      if (mode === "science" && name === "rw_aur") {
        for (const frame of ["2026W10_2B_0591_3", "2026W37_1A_0234_2"]) await pg.locator(".pv").getByText(`${frame} · zoom ×1.0`, { exact: true }).waitFor();
      }
      // The sky film plays by itself, so its caption would differ from run to run: it is paused on its first picture before the text is read.
      if (name === "home" && mode === "explore") {
        // RULE CHANGE (first screen): the long film is what plays on arrival; it is paused on its first picture.
        await pg.getByTestId("motion-play").waitFor();
        if ((await pg.getByTestId("motion-play").innerText()) === "Pause") await pg.getByTestId("motion-play").click();
        await pg.locator(".motion-film .tick").first().click();
      }
      const bad = checkGolden(`page_${mode}_${name}`, await visibleText(pg));
      if (bad) problems.push(bad);
      await pg.close();
    };
    for (const mode of ["explore", "science"]) {
      await snap(mode, "home", async (pg) => { await pg.goto(`${base}/?autorun=0`); await pg.waitForTimeout(1500); });
      for (const star of ["rw_aur", "barnard"]) {
        await snap(mode, star, async (pg) => {
          if (mode === "explore") { await pg.goto(`${base}/?autorun=0`); await pg.getByTestId(`case-${star}`).getByRole("link", { name: /Open/ }).click(); } else await pg.goto(`${base}/?star=${star}`);
          await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
        });
      }
    }
    {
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
      await pg.goto(`${base}/?star=rw_aur`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      await pg.waitForTimeout(900);
      await pg.getByTestId("movers-example").first().click();
      await pg.getByTestId("target-checks-moving").waitFor({ timeout: 30000 });
      await pg.waitForTimeout(900);
        await openEverything(pg);
      const bad = checkGolden("page_science_kleopatra_example", await visibleText(pg));
      if (bad) problems.push(bad);
      await pg.close();
    }
    assert.deepEqual(problems, [], "golden text differs (re-record only for text an item of the round changed on purpose)");
  });
});

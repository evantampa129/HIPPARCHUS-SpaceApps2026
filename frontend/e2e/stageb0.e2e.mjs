// Browser tests (OFFLINE, SYNTHETIC dataset). Each test names the item it guards.
//   npm run build && node --test e2e/stageb0.e2e.mjs
// RULE CHANGE (owner, home redesign): a case card opens its answer through a link (it was a button). What each test asserts is unchanged.
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { lint, openEverything, visibleText } from "./renderedLint.mjs";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("Item 0 of the final list on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  for (const [label, only] of [["first five", ["1.10", "1.20", "1.30", "1.40", "1.50"]], ["no comparison star", ["1.10", "1.60", "1.50"]]]) {
  test(`0.3: every valid RW Aurigae pair (${label}), opened one by one, gives a reason that matches its own numbers`, async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore", folds: "open" });
    // Calibration floors used for every pair of this test.
    const F = { calibration_floor: 0.0234, calibration_floor_conservative: 0.1003 };
    // ratio -> the pair's own numbers; the ratio identifies the pair on the page
    const all = {
      "1.10": { changed: true, significance: 175, ...F, significance_with_floor: 25.7, significance_with_floor_conservative: 6.1, control_check: "outside_floor", control_star: { ratio: 1.14, ratio_err: 0.09, significance: 1.5 } },
      "1.20": { changed: true, significance: 90, ...F, significance_with_floor: 20, significance_with_floor_conservative: 6.5, control_check: "within_floor", control_star: { ratio: 1.01, ratio_err: 0.02, significance: 0.5 } },
      "1.30": { changed: true, significance: 80, ...F, significance_with_floor: 9, significance_with_floor_conservative: 2.1, control_check: "within_floor", control_star: { ratio: 1.01, ratio_err: 0.02, significance: 0.5 } },
      "1.40": { changed: true, significance: 40, ...F, significance_with_floor: 3.2, significance_with_floor_conservative: 1.2, control_check: "within_floor", control_star: { ratio: 1.01, ratio_err: 0.02, significance: 0.5 } },
      "1.50": { changed: false, significance: 2.1, ...F, significance_with_floor: 0.7, significance_with_floor_conservative: 0.3, control_check: "within_floor", control_star: { ratio: 1.01, ratio_err: 0.02, significance: 0.5 } },
      "1.60": { changed: true, significance: 30, ...F, significance_with_floor: 7, significance_with_floor_conservative: 5.4, control_check: "no_control_star", control_star: null },
    };
    const kinds = Object.fromEntries(Object.entries(all).filter(([k]) => only.includes(k)));
    await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => {
      const res = await r.fetch(); const ct = res.headers()["content-type"] ?? "";
      if (!ct.includes("json")) return r.fulfill({ response: res });
      const j = await res.json();
      const b = j.comparisons[0];
      j.comparisons = Object.entries(kinds).map(([ratio, o], i) => ({ ...b, pair_id: 9100 + i, flux_ratio: Number(ratio), lambda_b_um: b.lambda_a_um, ...o }));
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?autorun=0`);
    await pg.getByTestId("case-rw_aur").getByRole("link", { name: /Open/ }).click();
    await pg.getByTestId("plain-answer").waitFor({ timeout: 60000 });
    const buttons = pg.getByTestId("suggested-pair");
    await buttons.first().waitFor();
    const n = await buttons.count();
    const seen = new Set();
    for (let i = 0; i < n; i++) {
      await buttons.nth(i).click();
      await pg.waitForTimeout(150);
      const det = pg.getByTestId("how-do-we-know");
      if (!(await det.evaluate((d) => d.open))) await det.locator("summary").click();
      const ratio = (await det.getByTestId("side-number").first().innerText()).match(/×(\d\.\d\d)/)?.[1];
      const answer = await pg.getByTestId("plain-answer").innerText();
      const how = await det.getByTestId("side-sentence").innerText();
      const both = `${answer}\n${how}`;
      assert.ok(ratio in kinds, `the pair shown has one of the stubbed ratios (${ratio})`);
      seen.add(ratio);
      assert.doesNotMatch(both, /differ a little/, ratio);
      const hasStar = /comparison star/.test(both);
      switch (ratio) {
        case "1.10": assert.match(answer, /A comparison star differs by 14% ± 9%/, ratio); assert.ok(hasStar, ratio); break;
        case "1.20": assert.match(answer, /got 1\.20 times brighter/, ratio); assert.ok(!hasStar && !/not confirmed/.test(both), `${ratio}: ${both}`); break;
        case "1.30": assert.match(answer, /not confirmed: it does not hold once the cautious calibration allowance is counted/, ratio); assert.ok(!hasStar, `${ratio}: ${both}`); break;
        case "1.40": assert.match(answer, /differ clearly on their own noise, but the difference is within the calibration allowance/, ratio); assert.ok(!hasStar, `${ratio}: ${both}`); break;
        case "1.50": assert.match(answer, /no clear change/, ratio); assert.ok(!/differ clearly/.test(both) && !hasStar, `${ratio}: ${both}`); break;
        case "1.60": assert.match(answer, /no comparison star to check the readings with/, ratio); assert.match(how, /no comparison star in these photos could check the calibration/, ratio); break;
      }
      if (ratio !== "1.10") assert.ok(!/A comparison star differs by/.test(answer), `${ratio}: the comparison-star reason belongs to the outside-floor pair only`);
    }
    assert.deepEqual([...seen].sort(), Object.keys(kinds).sort(), "every stubbed pair was opened one by one");
    await pg.close();
  });
  }

  test("0.5: every date-like string on the rendered pages of the stored results is the observation date of a shown epoch", async () => {
    const DATE = /\b20\d\d-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d)?)?\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December) (?:\d{1,2}, )?20\d\d\b/g;
    const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    const problems = [];
    for (const mode of ["explore", "science"]) for (const star of ["rw_aur", "barnard"]) {
      const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode, folds: "open" });
      const days = new Set();
      pg.on("response", async (res) => {
        if (!/\/api\/(analyze|explore\/stored_preset)/.test(res.url()) || !(res.headers()["content-type"] ?? "").includes("json")) return;
        try { for (const e of (await res.json()).epochs ?? []) if (e.date_obs) days.add(e.date_obs.slice(0, 10)); } catch { /* not an analysis */ }
      });
      if (mode === "explore") { await pg.goto(`${base}/?autorun=0`); await pg.getByTestId(`case-${star}`).getByRole("link", { name: /Open/ }).click(); } else await pg.goto(`${base}/?star=${star}`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      await pg.waitForTimeout(900);
      await openEverything(pg);
      const ext = await (await pg.request.get(`${base}/api/external_check/rw_aur`)).json();   // the observation months of the ASAS-SN check, quoted on several pages
      const months = new Set([...days].map((d) => `${MONTHS[Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}`));
      for (const p of ext.pairs ?? []) { months.add(p.from); months.add(p.to); }
      // Chart axis ticks (text inside an svg) are calendar labels, not dates of anything that happened; every other text node is checked.
      const lines = await pg.evaluate(() => { const out = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); for (let n = w.nextNode(); n; n = w.nextNode()) { const el = n.parentElement; if (!el || el.closest("script,style,noscript,svg")) continue; const t = n.textContent.replace(/\s+/g, " ").trim(); if (t) out.push(t); } return out; });
      for (const line of lines) for (const m of line.matchAll(DATE)) if (!days.has(m[0].slice(0, 10)) && !months.has(m[0])) problems.push(`${mode}/${star}: ${m[0]} in ${line.slice(0, 100)}`);
      assert.ok(days.size > 0, `${mode}/${star}: the observation dates were read from the analysis`);
      await pg.close();
    }
    assert.deepEqual(problems, []);
  });
  test("0.8: '← All cases' on the moving-object example leaves neither ?example= nor ?star= in the address", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    // The two example routes are stubbed with the stored RW Aurigae analysis, so the test needs no real moving-object files.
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
    await pg.getByTestId("new-target").click();
    await pg.waitForTimeout(900);   // the address follows the form after 400 ms
    const q = new URL(pg.url()).searchParams;
    assert.ok(!q.has("example") && !q.has("star"), `no example= or star= after All cases: ${pg.url()}`);
    assert.equal(await pg.getByTestId("target-checks-moving").count(), 0, "the example is gone from the page");
    await pg.close();
  });
  test("0.8: the 'Epochs over time' strip draws its date labels at 12 px or more at 390 px, with no sideways scroll", async () => {
    const pg = await suite.newPage({ width: 390, height: 900 }, { mode: "science" });
    await pg.goto(`${base}/?star=rw_aur`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.waitForTimeout(900);
    const svg = pg.getByTestId("timeline");
    await svg.waitFor({ timeout: 30000 });
    const m = await svg.evaluate((el) => {
      const vb = el.viewBox.baseVal, drawn = el.getBoundingClientRect().width;
      const sizes = [...el.querySelectorAll("text")].map((t) => parseFloat(getComputedStyle(t).fontSize) * (drawn / vb.width));
      return { sizes, scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth };
    });
    assert.ok(m.sizes.length >= 2, "the strip names its first and last date");
    for (const z of m.sizes) assert.ok(z >= 11.95, `a label is drawn at ${z.toFixed(2)} px`);
    assert.ok(m.scrollW <= m.innerW, `no horizontal scroll: ${m.scrollW} > ${m.innerW}`);
    await pg.close();
  });
  test("1: the shift-and-stack panel states the false-alarm rate on real frames, says SIMULATED and EXPERIMENTAL, passes the lint and fits 390 px", async () => {
    for (const width of [1300, 390]) {
      const pg = await suite.newPage({ width, height: 1000 }, { mode: "science" });
      await pg.goto(`${base}/?star=rw_aur`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      const panel = pg.getByTestId("shift-stack-panel");
      await panel.waitFor({ timeout: 30000 });
      const text = await panel.innerText();
      assert.match(text, /EXPERIMENTAL/); assert.match(text, /SIMULATED/);
      assert.match(text, /with nothing injected, 3 of 8 searches of the real frames reached a stacked S\/N of 6 or more \(95% interval 14% to 69%\)/);
      assert.match(text, /not a detection/);
      assert.ok(!/Planet X (found|detected)/i.test(text));
      const w = await pg.evaluate(() => ({ s: document.documentElement.scrollWidth, i: window.innerWidth }));
      assert.ok(w.s <= w.i, `no horizontal scroll at ${width} px: ${w.s} > ${w.i}`);
      for (const b of lint(await (async () => { await openEverything(pg); return visibleText(pg); })())) assert.fail(`${width}px: ${b}`);
      await pg.close();
    }
  });
  test("O1: the shift-and-stack note shows its first sentence, keeps the rest word for word in a More fold that Enter opens, and fits 390 px", async () => {
    for (const width of [1300, 390]) {
      const pg = await suite.newPage({ width, height: 1000 }, { mode: "science" });
      await pg.goto(`${base}/?star=rw_aur`);
      await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
      const panel = pg.getByTestId("shift-stack-panel");
      await panel.waitFor({ timeout: 30000 });
      const fold = pg.getByTestId("shift-stack-more");
      assert.equal(await fold.evaluate((d) => d.open), false, "the fold starts closed");
      const first = "Every injected source in this panel is SIMULATED; no real moving object is claimed.";
      const rest = "The figures come from the stored study on real RW Aurigae cutouts, not from the result above.";
      assert.ok((await panel.innerText()).includes(first), "the first sentence is visible");
      assert.ok(!(await panel.innerText()).includes(rest), "the rest is folded");
      await fold.locator("summary").focus();
      await pg.keyboard.press("Enter");
      assert.equal(await fold.evaluate((d) => d.open), true, "Enter opens the fold");
      assert.ok((await panel.innerText()).includes(rest), "the rest is there, unchanged, once opened");
      const size = await fold.locator("summary").evaluate((e) => parseFloat(getComputedStyle(e).fontSize));
      assert.ok(size >= 12, `the More label is ${size} px`);
      const w = await pg.evaluate(() => ({ s: document.documentElement.scrollWidth, i: window.innerWidth }));
      assert.ok(w.s <= w.i, `no horizontal scroll at ${width} px`);
      await pg.close();
    }
  });
  test("3: the Download PDF button gives the PDF the server made, and says plainly when the server cannot", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "science" });
    await pg.goto(`${base}/?star=rw_aur`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    const btn = pg.getByTestId("download-pdf");
    await btn.waitFor({ timeout: 30000 });
    assert.equal((await btn.innerText()).trim(), "Download PDF");
    // The offline test server has no TeX in some setups, so both answers are checked with a stubbed route.
    await pg.route("**/report.pdf", (r) => r.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "The PDF is not available on this server. Use the LaTeX source (.tex.zip) and compile it on your own machine." }) }));
    await btn.click();
    await pg.getByTestId("download-pdf-note").filter({ hasText: "not available on this server" }).waitFor({ timeout: 10000 });
    assert.match(await pg.getByTestId("download-pdf-note").innerText(), /\.tex\.zip/);
    await pg.unroute("**/report.pdf");
    await pg.route("**/report.pdf", (r) => r.fulfill({ status: 200, contentType: "application/pdf", body: "%PDF-1.5 stub" }));
    const [dl] = await Promise.all([pg.waitForEvent("download", { timeout: 10000 }), btn.click()]);
    assert.match(dl.suggestedFilename(), /^hipparchus_.*\.pdf$/);
    await pg.close();
  });

  test("3: the Download PDF button fits a 390 px screen and passes the rendered-text lint", async () => {
    const pg = await suite.newPage({ width: 390, height: 900 }, { mode: "science" });
    await pg.goto(`${base}/?star=rw_aur`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    await pg.getByTestId("download-pdf").waitFor({ timeout: 30000 });
    const m = await pg.evaluate(() => { const b = document.querySelector('[data-testid="download-pdf"]').getBoundingClientRect(); return { right: b.right, w: window.innerWidth, s: document.documentElement.scrollWidth, fs: parseFloat(getComputedStyle(document.querySelector('[data-testid="download-pdf"]')).fontSize) }; });
    assert.ok(m.right <= m.w && m.s <= m.w, `no overflow: ${JSON.stringify(m)}`);
    assert.ok(m.fs >= 12, `label ${m.fs}px`);
    for (const b of lint(await (async () => { await openEverything(pg); return visibleText(pg); })())) assert.fail(b);
    await pg.close();
  });
});

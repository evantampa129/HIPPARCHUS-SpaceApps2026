// Browser test of the trust map, the first-run hint and the empty-result messages, OFFLINE on the SYNTHETIC dataset (generated pixels, never data).
// The trust map itself is served by the real backend (GET /explore/trust_map/{aid}); the layout is also checked at 390 px.
//   npm run build && node --test e2e/trustmap.e2e.mjs
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, overflowMessage, overflowProbe, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();
// The query of the stored preset star, as it appears in the page address.
const PRESET = "ra=76.956&dec=30.401&detector=SPHEREx-D1";

describe("Trust map and first-run hint on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Open the preset result at the given size.
  const analyse = async (viewport) => {
    const page = await suite.newPage(viewport);
    await page.goto(`${base}/?${PRESET}&autorun=0`);
    await page.getByRole("tab", { selected: true }).waitFor();
    return page;
  };

  test("the first-run hint shows four steps before any analysis, can be closed, and is gone once an analysis exists", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    const hint = page.getByTestId("first-run");
    assert.equal(await hint.count(), 0, "U2: the tour is collapsed by default");
    await page.getByTestId("home-more").locator("summary").click();   // RULE CHANGE (owner): "How it works?" now sits behind More
    await page.getByTestId("how-it-works").click();
    await hint.waitFor();
    assert.equal(await hint.locator("ol li").count(), 4);
    assert.match(await hint.innerText(), /Pick a target[\s\S]*Analyze epochs[\s\S]*Read the trust map[\s\S]*Ask Why not/);
    await page.getByTestId("first-run-close").click();
    assert.equal(await hint.count(), 0);
    await page.reload();
    await page.getByRole("tab", { selected: true }).waitFor();
    assert.equal(await page.getByTestId("first-run").count(), 0, "a closed hint stays closed");
    await page.close();
  });

  test("a running analysis shows its steps and a progress bar, polled from /progress, and both are gone when the result arrives", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    const stages = [
      { stage: "archive", downloaded: 0, checked: 0, n: 0, pairs_done: 0, pairs_total: 0 },
      { stage: "download", downloaded: 12, checked: 10, n: 56, pairs_done: 0, pairs_total: 0 },
      { stage: "pairs", downloaded: 56, checked: 56, n: 56, pairs_done: 700, pairs_total: 1540 },
    ];
    let polls = 0, sentId = null, release;
    const gate = new Promise((r) => { release = r; });
    await page.route("**/api/progress/*", (route) => route.fulfill({ json: stages[Math.min(polls++, stages.length - 1)] }));
    await page.route("**/api/analyze?*", async (route) => { sentId = new URL(route.request().url()).searchParams.get("progress_id"); await gate; await route.continue(); });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    const step = page.getByTestId("progress-step");
    await step.waitFor();
    assert.match(sentId ?? "", /^[0-9a-f]{16}$/);
    await page.getByText(/Step 4 of 4: comparing pairs, 700 of 1,540\./).waitFor({ timeout: 15000 });
    assert.match(await page.getByTestId("busy").innerText(), /Step 2 of 4|Step 4 of 4/);
    const bar = page.getByTestId("progress-bar");
    assert.equal(await bar.getAttribute("aria-label"), "Analysis progress");
    assert.ok(Number(await bar.getAttribute("value")) > 75);
    assert.equal(await page.getByTestId("busy").getAttribute("role"), "status");
    release();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    assert.equal(await page.getByTestId("busy").count(), 0);
    await page.close();
  });

  test("a 429 on a second live analysis keeps the first result and shows a countdown that ticks", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const before = await page.getByTestId("epoch-cap-notice").count();
    await page.route("**/api/analyze?*", (route) => route.fulfill({
      status: 429, headers: { "retry-after": "5" }, contentType: "application/json",
      body: JSON.stringify({ detail: "You have reached the limit of live analyses for your address; results already on screen are kept. Try again in 5 s." }),
    }));
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    const left = page.getByTestId("rate-wait-left");
    await left.waitFor({ timeout: 15000 });
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 15000 });   // the restored result draws its map again
    assert.equal(await page.getByTestId("trust-map-svg").count(), 1, "the previous result is still on screen");
    assert.equal(await page.getByTestId("epoch-cap-notice").count(), before);
    const first = await left.innerText();
    assert.match(first, /^[1-5] s$/);
    await page.waitForFunction((t) => document.querySelector('[data-testid="rate-wait"]')?.textContent !== t || !document.querySelector('[data-testid="rate-wait-left"]'), `You can run another live analysis in ${first}. The result on screen is kept; stored targets are not limited.`, { timeout: 5000 });
    const text = await page.getByTestId("rate-wait").innerText();
    assert.doesNotMatch(await page.getByRole("alert").first().innerText(), /Try again in 5 s/, "the static server sentence is replaced by the countdown");
    await page.waitForFunction(() => /now\./.test(document.querySelector('[data-testid="rate-wait"]')?.textContent ?? ""), null, { timeout: 15000 });
    assert.ok(text.length > 0);
    await page.close();
  });

  test("a refused request shows a Capacity line: which limit, when it resets, and that the stored targets still work", async () => {
    const cases = [
      [429, "700", "You have reached the limit of live analyses for your address; results already on screen are kept. Try again in 700 s.", "visitor-rate", /Your own limit of requests per hour.*11 min 40 s/],
      [503, "12600", "The daily live analyses budget of this public server is used up. Live access resumes at 00:00 UTC; stored targets remain available.", "daily-budget", /shared daily budget.*00:00 UTC.*3 h 30 min/],
      [503, "60", "The server is busy with other analyses; please try again in a minute.", "busy", /as many live analyses as it can.*1 min 00 s/],
    ];
    for (const [status, retry, detail, kind, text] of cases) {
      const page = await analyse({ width: 1300, height: 1000 });
      await page.route("**/api/analyze?*", (route) => route.fulfill({ status, headers: { "retry-after": retry }, contentType: "application/json", body: JSON.stringify({ detail }) }));
      await page.getByRole("button", { name: "2. Analyze epochs" }).click();
      const cap = page.getByTestId("capacity");
      await cap.waitFor({ timeout: 15000 });
      assert.equal(await cap.getAttribute("data-kind"), kind);
      const t = await cap.innerText();
      assert.match(t, /^Capacity:/);
      assert.match(t, text);
      assert.match(t, /RW Aurigae, Barnard's Star, WISE 0855/);
      await page.close();
    }
  });

  test("U2: each disclaimer appears exactly once on the Analysis page, and the details are behind ⓘ and Privacy", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    const text = await page.evaluate(() => document.body.textContent.replace(/\s+/g, " "));
    const count = (needle) => text.split(needle).length - 1;
    for (const d of ["Independent student project, not endorsed by NASA.", "a flag or a significance is not a discovery", "Simulated values are labelled SIMULATED.", "Logos are AI-generated."]) {
      assert.equal(count(d), 1, `"${d}" appears ${count(d)} times`);
    }
    assert.equal(count("uncalibrated"), 0, "the footer sentence does not say uncalibrated");
    // the RA/Dec formats are in an ⓘ, closed until asked, and the field still points at them
    const tip = page.locator("#coord-help");
    assert.equal(await tip.isVisible(), false);
    await page.getByRole("button", { name: /Coordinate formats/ }).focus();
    await page.keyboard.press("Enter");
    assert.equal(await tip.isVisible(), true);
    assert.match(await tip.innerText(), /a plain number is read as degrees/);
    await page.keyboard.press("Escape");
    assert.equal(await tip.isVisible(), false);
    assert.equal(await page.getByLabel("RA (deg)").getAttribute("aria-describedby"), "coord-help");
    // the tour link is there, the tour is not
    await page.getByTestId("home-more").locator("summary").click();
    assert.equal(await page.getByTestId("how-it-works").innerText(), "How it works?");
    assert.equal(await page.getByTestId("first-run").count(), 0);
    await page.close();
  });

  test("the footer carries the privacy note of the Space README", async () => {
    const page = await analyse({ width: 390, height: 900 });
    // RULE CHANGE (owner): the footer has one short line and a Privacy link; the full note is on its own page (#privacy).
    assert.match(await page.getByTestId("foot-privacy").innerText(), /No cookies, no accounts, no analytics/);
    await page.getByTestId("foot-privacy-link").click();
    await page.getByTestId("privacy-note").waitFor();
    const note = (await page.getByTestId("privacy-note").innerText()).replace(/\s+/g, " ");
    assert.match(note, /salted hash of your address/);
    assert.match(note, /no cookies/);
    assert.match(note, /Hugging Face/);
    await page.close();
  });

  test("every section that shows numbers from a stored run carries that run's label", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("stability-label").waitFor({ timeout: 60000 });
    const sections = page.locator("section.card");
    const tagged = [];
    for (const heading of [/^Valid comparisons/, /^Timeline/, /^How stable/]) {
      const sec = sections.filter({ has: page.getByRole("heading", { level: 2, name: heading }) });
      assert.equal(await sec.count(), 1, `section ${heading} missing`);
      tagged.push(await sec.getByTestId("run-tag").first().getAttribute("data-run"));
      const source = await sec.getByTestId("run-tag").first().getAttribute("data-source");
      // this suite runs on the synthetic offline dataset, so the analysis is "cached"; the stability table always names its stored evidence run
      if (/^How stable/.test(String(heading.source.slice(1)))) assert.equal(source, "stored");
      else assert.match(source, /^(cached|live|stored)$/);
    }
    const summary = sections.filter({ has: page.locator("[data-testid=run-stats]") }).first();
    const tag = (await summary.getByTestId("run-tag").innerText()).trim();
    // RULE CHANGE (owner): the run tag no longer carries a date, so the expected form is "Run <id> (<cached|live|stored> result, N epochs)".
    assert.match(tag, /^Run [0-9a-f]{8} \((cached|live|stored) result, \d+ epochs?\)$/);
    assert.equal(await summary.getByTestId("run-tag").getAttribute("data-run"), tagged[0], "the comparison table is not from the run of the summary");
    assert.match(tagged[2], /\.json$/, "the stability table names the stored evidence file it was computed on");
    // No section that holds a stat block or a table of numbers lacks a label.
    const bare = await page.evaluate(() => [...document.querySelectorAll("section.card")]
      .filter((s) => (s.querySelector("[data-testid=run-stats], [data-testid=pairs-table], [data-testid=timeline]")) && !s.querySelector("[data-testid=run-tag]")).length);
    assert.equal(bare, 0, "a section with numbers has no run label");
    await page.close();
  });

  test("the stability table is labelled with the stored run it was computed on", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    const label = page.getByTestId("stability-label");
    await label.waitFor({ timeout: 60000 });
    assert.equal(await label.innerText(), "Stored run, all 56 epochs");
    assert.match(await page.getByTestId("stability-note").innerText(), /stored evidence file for the whole series/);
    const stats = await page.locator("[data-testid=run-stats]").first().innerText();
    if (/null test not possible/.test(stats)) {
      assert.match(await page.getByTestId("null-test-status").innerText(), /^Null test not possible for this target, because .*not a pass/s);
    } else {
      assert.match(stats, /same-visit null tests?/);
    }
    await page.close();
  });

  test("progress card fits at 390 px and 320 px", async () => {
    for (const w of [390, 320]) {
      const page = await analyse({ width: w, height: 900 });
      let release; const gate = new Promise((r) => { release = r; });
      await page.route("**/api/progress/*", (route) => route.fulfill({ json: { stage: "download", downloaded: 1234, checked: 1000, n: 5678, pairs_done: 0, pairs_total: 0 } }));
      await page.route("**/api/analyze?*", async (route) => { await gate; await route.continue(); });
      await page.getByRole("button", { name: "2. Analyze epochs" }).click();
      await page.getByTestId("progress-step").waitFor();
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, "the page")); }
      release();
      await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
      await page.close();
    }
  });

  test("the wavelength and flux charts show real epochs; a click opens the epoch, and hovering a trust-map square marks its two epochs", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const wl = page.getByTestId("chart-wavelength");
    await wl.waitFor();
    const nEpochs = await page.locator("[data-testid=timeline] circle").count();
    assert.equal(await wl.locator("circle.pt").count(), nEpochs, "the wavelength chart has one point per epoch");
    const flux = page.getByTestId("chart-flux");
    const nFlux = await flux.locator("circle.pt").count();
    assert.ok(nFlux <= nEpochs);
    // a click on a chart point selects that epoch everywhere (timeline point and chart point both become pressed)
    const target = wl.locator("circle.pt").nth(1);
    const label = await target.getAttribute("aria-label");
    const id = label.split(",")[0];
    await target.click();
    assert.equal(await target.getAttribute("aria-pressed"), "true");
    assert.equal(await page.locator(`[data-testid=timeline] circle[aria-label^="Epoch ${id},"]`).getAttribute("aria-pressed"), "true");
    // the keyboard works too
    const other = wl.locator("circle.pt").nth(2);
    await other.focus();
    await page.keyboard.press("Enter");
    assert.equal(await other.getAttribute("aria-pressed"), "true");
    // hovering a square of the trust map marks the two exposures of that pair in the timeline and in both charts
    const cell = page.getByTestId("tm-cell").nth(3);
    await cell.hover();
    assert.equal(await page.locator("[data-testid=timeline] circle.hl").count(), 2);
    assert.equal(await wl.locator("circle.pt.hl").count(), 2);
    await page.mouse.move(5, 5);
    assert.equal(await page.locator("[data-testid=timeline] circle.hl").count(), 0);
    await page.close();
  });

  test("the charts fit at 390 px and 320 px", async () => {
    for (const w of [390, 320]) {
      const page = await analyse({ width: w, height: 900 });
      await page.getByRole("button", { name: "2. Analyze epochs" }).click();
      await page.getByTestId("chart-flux").waitFor({ timeout: 60000 });
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, "the page")); }
      await page.close();
    }
  });

  test("the epoch player has a speed control and a crossfade: 4× changes frame much sooner than 0.5×, and a frame fades in over the last one", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const speed = page.getByTestId("player-speed");
    assert.deepEqual(await speed.locator("option").allInnerTexts(), ["0.5×", "1×", "2×", "4×"]);
    assert.equal(await speed.inputValue(), "1");
    const title = () => page.locator("[data-testid=epoch-section] h2").innerText();
    const play = page.getByRole("button", { name: /^Play (usable|all) epochs in time order/ });
    await speed.selectOption("0.5");
    const first = await title();
    await play.click();
    await page.waitForTimeout(1000);
    assert.equal(await title(), first, "at 0.5× one frame lasts 1.4 s");
    await page.getByRole("button", { name: "Pause" }).click();
    await speed.selectOption("4");
    await page.getByRole("button", { name: /^Play (usable|all) epochs/ }).click();
    await page.waitForFunction((t) => document.querySelector("[data-testid=epoch-section] h2")?.textContent !== t, first, { timeout: 1500 });
    await page.waitForSelector(".xf-prev, .xf-in", { timeout: 2000 });
    assert.equal(await page.locator('[data-testid="epoch-frame"] img').count(), 1, "still exactly one image");
    await page.getByRole("button", { name: "Pause" }).click();
    await page.close();
  });

  test("with reduced motion the crossfade is off and cannot be switched on", async () => {
    const page = await suite.newPage({ width: 1300, height: 1000 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(`${base}/?${PRESET}&autorun=0`);
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const box = page.getByTestId("player-crossfade");
    assert.equal(await box.isDisabled(), true);
    assert.equal(await box.isChecked(), false);
    await page.close();
  });

  test("the results page offers the LaTeX source as a zip with report.tex and figures", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const link = page.getByTestId("latex-download");
    await link.waitFor();
    assert.equal(await link.innerText(), "Download LaTeX source");
    const href = await link.getAttribute("href");
    assert.match(href, /\/analysis\/[0-9a-f]+\/report\.tex\.zip$/);
    const res = await page.request.get(new URL(href, base).toString());
    assert.equal(res.status(), 200);
    assert.equal(res.headers()["content-type"], "application/zip");
    const body = await res.body();
    assert.equal(body.subarray(0, 2).toString(), "PK");
    const names = body.toString("latin1");
    for (const n of ["report.tex", "evidence.json", "figures/epochs.png"]) assert.ok(names.includes(n), n);
    await page.close();
  });

  test("the guided tour has four steps: Next and Back move, each step outlines its part of the page, and Got it is remembered", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    const tour = page.getByTestId("first-run");
    await page.getByTestId("home-more").locator("summary").click();   // RULE CHANGE (owner): "How it works?" now sits behind More
    await page.getByTestId("how-it-works").click();
    await tour.waitFor();
    const status = page.getByTestId("tour-status");
    assert.equal(await status.innerText(), "Step 1 of 4");
    await page.locator(".presets.tour-focus").waitFor();
    assert.equal(await page.locator(".presets.tour-focus").count(), 1, "step 1 marks the preset targets");
    assert.equal(await page.getByTestId("tour-back").isDisabled(), true);
    assert.equal(await tour.locator("li[aria-current=step]").count(), 1);
    await page.getByTestId("tour-next").click();
    assert.equal(await status.innerText(), "Step 2 of 4");
    await page.locator("button.tour-focus").waitFor();   // the page marks the part a step is about one render after the step changes
    assert.equal(await page.locator("button.tour-focus").innerText(), "2. Analyze epochs");
    assert.equal(await page.locator(".presets.tour-focus").count(), 0);
    await page.getByTestId("tour-next").click();
    assert.equal(await status.innerText(), "Step 3 of 4");
    await page.locator(".tour-focus").waitFor({ state: "detached" });
    assert.equal(await page.locator(".tour-focus").count(), 0, "step 3 is about the result, which does not exist yet");
    await page.getByTestId("tour-next").click();
    assert.equal(await status.innerText(), "Step 4 of 4");
    assert.equal(await page.getByTestId("tour-next").count(), 0);
    await page.getByTestId("tour-back").click();
    assert.equal(await status.innerText(), "Step 3 of 4");
    await page.getByTestId("tour-next").click();
    await page.getByTestId("first-run-close").click();
    assert.equal(await tour.count(), 0);
    assert.equal(await page.locator(".tour-focus").count(), 0, "the outlines go with the tour");
    await page.reload();
    await page.getByRole("tab", { selected: true }).waitFor();
    assert.equal(await page.getByTestId("first-run").count(), 0, "a dismissed tour stays dismissed");
    await page.close();
  });

  test("the tour card fits at 390 px and 320 px", async () => {
    for (const w of [390, 320]) {
      const page = await analyse({ width: w, height: 900 });
      await page.getByTestId("home-more").locator("summary").click();   // RULE CHANGE (owner): "How it works?" now sits behind More
    await page.getByTestId("how-it-works").click();
      await page.getByTestId("first-run").waitFor();
      { const o = await page.evaluate(overflowProbe); assert.ok(o.over <= 1, overflowMessage(o, "the page")); }
      await page.close();
    }
  });

  test("the trust map lists every kind in its legend, has a text title per square, and a summary sentence", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    assert.equal(await page.getByTestId("first-run").count(), 0, "no first-run hint once there is a result");
    const label = await page.getByTestId("trust-map-svg").getAttribute("aria-label");
    assert.match(label, /^Trust map\. [\d,]+ pairs? of [\d,]+ epochs?: /);
    const rects = await page.locator("[data-testid=trust-map-svg] rect").count();
    assert.ok(rects >= 1);
    const titles = await page.locator("[data-testid=trust-map-svg] rect title").allTextContents();
    assert.equal(titles.length, rects);
    assert.ok(titles.every((t) => /\d{4}-\d\d-\d\d \(.*\) and \d{4}-\d\d-\d\d \(.*\): (Comparison|Null test|Refused|Not measured)/.test(t)), titles[0]);
    const legend = await page.getByRole("list", { name: "Trust map legend" }).innerText();
    for (const w of ["Comparison", "Null test", "Refused", "Not measured"]) assert.match(legend, new RegExp(w));
    await page.close();
  });

  test("a refused pair opens a Why not? drawing, from the picker (keyboard) or by clicking its square, and it fits at 390 px", async () => {
    const page = await analyse({ width: 390, height: 900 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const refused = await page.locator("[data-testid=trust-map-svg] rect.tm-refused").count();
    assert.ok(refused >= 1, "the synthetic dataset has at least one refused pair");
    const pick = page.getByTestId("why-select");
    await pick.waitFor();
    assert.equal(await page.getByTestId("why-not").count(), 0, "nothing is drawn until a pair is chosen");
    await pick.selectOption({ index: 1 });
    const panel = page.getByTestId("why-not");
    await panel.waitFor();
    assert.match(await panel.getByRole("heading").innerText(), /^Why not\? \d{4}-\d\d-\d\d and \d{4}-\d\d-\d\d$/);
    assert.match(await panel.getByTestId("why-meaning").innerText(), /What does this mean\?[\s\S]*not compared[\s\S]*not a result about the star/);
    await panel.locator("figure").first().waitFor({ timeout: 15000 });
    const captions = await panel.locator("figcaption").allInnerTexts();
    assert.ok(captions.length >= 1 && captions.every((c) => c.length > 20), captions.join(" | "));
    for (const svg of await panel.locator("svg[role=img]").all()) assert.ok((await svg.getAttribute("aria-label")).length > 20);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert.ok(over <= 1, `horizontal overflow of ${over}px`);
    await pick.selectOption("");
    assert.equal(await page.getByTestId("why-not").count(), 0);
    await page.locator("[data-testid=trust-map-svg] rect.tm-refused").first().click({ force: true });
    await page.getByTestId("why-not").waitFor();
    await page.close();
  });

  test("a term explains itself on hover, tap and keyboard, closes with Escape, and fits at 390 px", async () => {
    const page = await analyse({ width: 390, height: 900 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const term = page.getByTestId("term-refused");
    await term.click();
    const tip = page.getByTestId("term-tip");
    await tip.waitFor();
    assert.match(await tip.innerText(), /will not compare/);
    assert.equal(await term.getAttribute("aria-expanded"), "true");
    assert.equal(await term.getAttribute("aria-describedby"), await tip.getAttribute("id"));
    await page.keyboard.press("Escape");
    assert.equal(await page.getByTestId("term-tip").count(), 0);
    await term.focus();
    await page.keyboard.press("Enter");
    await tip.waitFor();
    const box = await tip.boundingBox();
    assert.ok(box.x >= 0 && box.x + box.width <= 390, "the explanation stays on the screen");
    await page.mouse.click(5, 5);
    assert.equal(await page.getByTestId("term-tip").count(), 0, "a tap elsewhere closes it");
    await page.close();
  });

  test("a valid comparison shows two plain sentences under its verdict", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const row = page.locator("[data-testid=pairs-table] tbody tr").first();
    await row.waitFor();
    await row.click();
    const m = page.getByTestId("pair-meaning");
    await m.waitFor();
    assert.equal(await m.locator("p").count(), 2);
    assert.match(await m.innerText(), /^What does this mean\?/);
    await page.close();
  });

  test("at 390 px the trust map fits the screen and nothing scrolls sideways", async () => {
    const page = await analyse({ width: 390, height: 900 });
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("trust-map-svg").waitFor({ timeout: 60000 });
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert.ok(over <= 1, `horizontal overflow of ${over}px`);
    const box = await page.getByTestId("trust-map-svg").boundingBox();
    assert.ok(box.width <= 390 && box.width > 200, `map width ${box.width}`);
    await page.close();
  });
});

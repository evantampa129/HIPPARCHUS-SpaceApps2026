// Browser suite of the stored target evidence (Epsilon Indi B, R Draconis) on the REAL retrieved cutouts, OFFLINE and guarded: HIPPARCHUS_OFFLINE=1, the Python outbound
// guard, every non-local browser request aborted. Nothing is downloaded; the cutouts are read from the operator's directory:
//   npm run build && HIPPARCHUS_TARGET_EVIDENCE_DIR=<p3/evidence/targets> node --test e2e/targets.e2e.mjs
// Without that variable (or without the directory) the suite is SKIPPED and says why: the files are not in the repository.
// What it exercises is what backend/hipparchus/target_evidence.py BROWSER_VERIFIED claims: the time-ordered view of both targets and the spectral view of Epsilon Indi B.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { missingPrerequisite, startSuite } from "./harness.mjs";

// Folder of the operator's real stored cutouts.
const dir = process.env.HIPPARCHUS_TARGET_EVIDENCE_DIR ?? "";
// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The reason the suite is skipped, or false.
const skip = missing ?? (!dir ? "HIPPARCHUS_TARGET_EVIDENCE_DIR is not set: the stored cutouts of Epsilon Indi B and R Draconis are operator-supplied and not in the repository"
  : !existsSync(join(dir, "retrieval_ledger.json")) ? `HIPPARCHUS_TARGET_EVIDENCE_DIR=${dir} has no retrieval_ledger.json` : false);

describe("Stored target evidence in the browser: Epsilon Indi B and R Draconis (real cutouts)", { skip }, () => {
  let suite, base, page, aid = {};
  // Run the analysis of a named stored target.
  const analyze = async (name) => {
    await page.goto(`${base}/#analysis`);
    await page.getByRole("button", { name, exact: true }).click();
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("evidence-notice").waitFor({ timeout: 60000 });
  };
  // Wait until the epoch frame image has loaded.
  const frameLoaded = () => page.waitForFunction(() => { const i = document.querySelector('[data-testid="epoch-frame"] img'); return i && i.complete && i.naturalWidth === 320; }, null, { timeout: 30000 });
  // The text of the Status cell of the result table.
  const statusCell = async () => (await page.locator("table.kv tr", { hasText: "Status" }).locator("td").first().innerText()).trim();
  // The heading of the epoch section.
  const heading = async () => (await page.locator("[data-testid=epoch-section] h2").innerText()).trim();

  // Start the guarded offline backend and browser.
  before(async () => {
    suite = await startSuite({ probePath: "/api/targets", env: { HIPPARCHUS_TARGET_EVIDENCE_DIR: dir } });
    ({ base } = suite);
    page = await suite.newPage({ width: 1300, height: 1000 });
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  test("the two presets appear after the three existing ones, and the existing ones are unchanged", async () => {
    const t = await (await fetch(`${base}/api/targets`)).json();
    assert.deepEqual(t.map((x) => x.id), ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"]);
    assert.deepEqual(t.slice(0, 3).map((x) => [x.ra, x.dec, x.detector]), [[76.956, 30.401, "SPHEREx-D1"], [269.4463, 4.7667, "SPHEREx-D6"], [133.76, -7.2424, "SPHEREx-D6"]]);
    await page.goto(`${base}/#analysis`);
    for (const n of ["Epsilon Indi B", "R Draconis"]) await page.getByRole("button", { name: n, exact: true }).waitFor();
    const st = await (await fetch(`${base}/api/target-evidence/status`)).json();
    assert.equal(st.targets.eps_indi_b.available, true); assert.equal(st.targets.r_dra.available, true);
    assert.equal(st.targets.eps_indi_b.n_files, 12); assert.equal(st.targets.r_dra.n_files, 11);
    assert.ok(!JSON.stringify(st).includes(dir), "the operator's path is never returned");
  });

  test("Search archive on a stored preset shows the stored listing, labelled, not an archive answer", async () => {
    await page.goto(`${base}/#analysis`);
    await page.getByRole("button", { name: "Epsilon Indi B", exact: true }).click();
    await page.getByRole("button", { name: "1. Search archive" }).click();
    const txt = await page.getByTestId("obs-stored").innerText();
    assert.match(txt, /258 distinct exposures/); assert.match(txt, /read from the evidence directory, not from the archive/);
    assert.match(await page.locator("section", { hasText: "Archive search" }).first().innerText(), /STORED evidence/);
  });

  test("Epsilon Indi B: 12 stored epochs, 8 usable, the identification note says what the evidence is and never says confirmed", async () => {
    await analyze("Epsilon Indi B");
    const stats = await page.locator("[data-testid=run-stats]").first().innerText();
    assert.match(stats, /12\s+stored epochs/); assert.match(stats, /8\s+passed quality checks/); assert.match(stats, /0\s+valid comparisons/);
    const a = await (await fetch(`${base}/api/target-evidence/eps_indi_b/analysis`)).json();
    aid.eps = a.analysis_id;
    assert.deepEqual(a.epochs.filter((e) => e.usable).map((e) => e.wavelength_um.toFixed(2)).sort(), ["1.35", "1.56", "1.64", "1.93", "2.42", "4.12", "4.34", "4.43"]);
    const note = await page.getByTestId("identification-note").innerText();
    assert.match(note, /positional|position predicted/); assert.match(note, /consistent with/); assert.match(note, /does not prove/);
    assert.match(note, /Ba\/Bb/); assert.match(note, /6\.15 arcsec/); assert.match(note, /6\.7 arcmin/); assert.match(note, /not a simultaneous spectrum/);
    assert.doesNotMatch(await page.getByTestId("evidence-notice").innerText(), /confirmed/i);
    assert.match(await page.getByTestId("evidence-position").innerText(), /moved linearly to 2026/);
    assert.match(await page.getByTestId("evidence-notice").innerText(), /six detectors at different wavelengths on one brightness scale: a frame-to-frame difference is mostly wavelength, not time/);
    assert.equal(await page.getByTestId("display-only-banner").count(), 0, "Epsilon Indi B is not display-only");
  });

  test("Epsilon Indi B: epoch images load, the predicted-motion overlay is drawn with its notice, and the compare and combine panels stay", async () => {
    await frameLoaded();
    await page.getByTestId("motion-overlay").waitFor();
    assert.match(await page.getByTestId("motion-notice").innerText(), /prediction from stored proper motion, not a detection/i);
    assert.match(await page.getByTestId("motion-notice").innerText(), /3981\.977/);
    assert.equal(await page.getByTestId("combine-panel").count(), 1, "the exploratory combine panel is mounted for the usable series");
    assert.equal(await page.getByRole("heading", { name: "Compare two epochs" }).count(), 1);
    await page.getByTestId("show-motion").uncheck();
    assert.equal(await page.getByTestId("motion-overlay").count(), 0);
    await page.getByTestId("show-motion").check();
  });

  test("Epsilon Indi B: playback of usable epochs shows only usable frames; the labelled option adds the flagged ones as images", async () => {
    // RULE CHANGE (owner): the player shows every epoch with an image by default, flagged ones labelled; unticking the option returns to usable epochs only.
    assert.equal(await page.getByTestId("show-flagged").isChecked(), true, "on by default");
    await page.getByTestId("show-flagged").uncheck();
    const play = page.getByRole("button", { name: "Play usable epochs in time order" });
    assert.equal(await play.isEnabled(), true, "8 usable epochs: playback is available as before");
    assert.match(await page.locator("label.show-flagged").innerText(), /Show flagged epochs as images \(not measurements\)/);
    await play.click();
    const seen = new Set(), order = [];
    for (let i = 0; i < 12; i++) { seen.add(await statusCell()); const h = (await heading()).replace(/^Epoch /, ""); if (order[order.length - 1] !== h) order.push(h); await page.waitForTimeout(350); }
    assert.deepEqual([...seen], ["usable"], "only usable frames are played by default");
    // frame order: time order (MJD never decreases except once, at the wrap from the last frame to the first)
    const a = await (await fetch(`${base}/api/target-evidence/eps_indi_b/analysis`)).json();
    const mjd = Object.fromEntries(a.epochs.map((e) => [e.obs_id, e.mjd]));
    assert.ok(order.length >= 5 && order.every((id) => id in mjd && a.epochs.find((e) => e.obs_id === id).usable), `usable frames only: ${order}`);
    assert.ok(order.slice(1).filter((id, i) => mjd[id] < mjd[order[i]]).length <= 1, `playback is in time order: ${order.map((i) => mjd[i].toFixed(1))}`);
    await page.getByRole("button", { name: "Pause" }).click();
    await page.getByTestId("show-flagged").check();
    const playAll = page.getByRole("button", { name: /Play all epochs in time order \(flagged ones are labelled\)/ });
    await playAll.click();
    let flagged = false;
    for (let i = 0; i < 40 && !flagged; i++) { flagged = (await page.getByTestId("flagged-banner").count()) > 0; if (!flagged) await page.waitForTimeout(300); }
    assert.ok(flagged, "a flagged frame appears while playing all epochs");
    assert.match(await page.getByTestId("flagged-banner").innerText(), /FLAGGED EPOCH: shown as an image only, not a measurement/);
    assert.match(await statusCell(), /flagged/);
    await page.getByRole("button", { name: "Pause" }).click();
    await page.getByTestId("show-flagged").uncheck();
  });

  test("Epsilon Indi B: a flagged epoch is explained in plain words, and the spectral view holds 8 measured single-exposure points", async () => {
    const c = page.locator('[data-testid=timeline] circle[aria-label*="rejected"]').first();
    await c.focus(); await page.keyboard.press("Enter");
    await page.getByTestId("flag-explainer").waitFor();
    assert.match(await page.getByTestId("flag-explainer").innerText(), /FLAGGED EPOCH/);
    await page.getByRole("tab", { name: "Spectral Explorer" }).click();
    await page.getByTestId("spectrum-evidence-note").waitFor({ timeout: 30000 });
    assert.match(await page.getByTestId("spectrum-evidence-note").innerText(), /not a simultaneous spectrum/);
    const sp = await (await fetch(`${base}/api/explore/spectrum/${aid.eps}`)).json();
    assert.equal(sp.points.length, 12); assert.equal(sp.points.filter((p) => p.measured).length, 8); assert.equal(sp.coadded, false);
    assert.ok(sp.points.filter((p) => !p.usable).every((p) => p.flux === null), "no flux for a flagged epoch");
    assert.equal(await page.locator('svg[role=img][aria-label^="Flux versus wavelength"] circle.fp').count(), 8, "8 measured points are plotted, none for the 4 flagged epochs");
    assert.equal(await page.getByLabel(/^Channel \(/).count(), 0, "no per-detector channel selector for the six-detector analysis");
    await page.getByTestId("coadd-spectrum").waitFor();
    await page.getByRole("tab", { name: "Analysis" }).click();
  });

  test("R Draconis: display only. Images with flags, plain-language explanations, and no photometry, pairs, spectrum or co-add", async () => {
    await analyze("R Draconis");
    const a = await (await fetch(`${base}/api/target-evidence/r_dra/analysis`)).json();
    aid.dra = a.analysis_id;
    assert.equal(a.n_epochs, 11); assert.equal(a.n_usable, 0);
    const banner = await page.getByTestId("display-only-banner").innerText();
    assert.match(banner, /Display only: nothing here is a measurement/);
    const dis = await page.getByTestId("disabled-features").innerText();
    for (const f of ["photometry", "pair comparison", "spectrum points", "combine images", "coadd spectrum"]) assert.match(dis, new RegExp(`Disabled: ${f}`));
    assert.equal(await page.getByTestId("combine-panel").count(), 0, "no combine panel");
    assert.equal(await page.getByRole("heading", { name: "Compare two epochs" }).count(), 0);
    assert.equal(await page.getByRole("heading", { name: "Valid comparisons" }).count(), 0);
    assert.match(await page.getByTestId("disabled-compare").innerText(), /DISABLED/);
    await frameLoaded();
    // RULE CHANGE (owner): flagged frames play by default, so the usable-only rule is checked after unticking the option.
    await page.getByTestId("show-flagged").uncheck();
    assert.equal(await page.getByRole("button", { name: "Play usable epochs in time order" }).isDisabled(), true, "usable playback needs two usable epochs: not relaxed");
    await page.getByTestId("show-flagged").check();
    await page.getByTestId("flag-explainer").waitFor();
    const ex = await page.getByTestId("flag-explainer").innerText();
    assert.match(ex, /OVERFLOW/); assert.match(ex, /saturation/); assert.match(ex, /SUR_ERROR/); assert.match(ex, /BLOOM/); assert.match(ex, /bloom artefact/);
    assert.match(ex, /No value at all/);
    assert.match(await page.getByTestId("flagged-banner").innerText(), /not a measurement/);
  });

  test("R Draconis: the labelled option plays every flagged epoch as an image; nothing becomes usable", async () => {
    await page.getByTestId("show-flagged").check();
    const play = page.getByRole("button", { name: /Play all epochs in time order/ });
    assert.equal(await play.isEnabled(), true);
    await play.click();
    const heads = new Set();
    for (let i = 0; i < 14; i++) { heads.add(await heading()); assert.match(await statusCell(), /flagged/); await page.waitForTimeout(450); }
    assert.ok(heads.size >= 4, `several epochs were shown (${heads.size})`);
    await page.getByRole("button", { name: "Pause" }).click();
    await frameLoaded();
    const spec = await (await fetch(`${base}/api/explore/spectrum/${aid.dra}`)).json();
    assert.equal(spec.points.length, 11); assert.equal(spec.points.filter((p) => p.measured).length, 0);
    assert.ok(spec.points.every((p) => p.flux === null && p.flux_mjy === null)); assert.match(spec.measurement_disabled, /nothing valid to measure/);
  });

  test("R Draconis: the backend refuses combination and co-add, and the spectral view is disabled with the reason", async () => {
    const a = await (await fetch(`${base}/api/target-evidence/r_dra/analysis`)).json();
    const ids = a.epochs.slice(0, 2).map((e) => e.obs_id).join(",");
    for (const path of [`/api/combine/${aid.dra}?epochs=${ids}&op=sum`, `/api/combine/${aid.dra}/spectrum`]) {
      const r = await fetch(base + path); assert.equal(r.status, 409, path); assert.match((await r.json()).detail, /Combination is disabled/);
    }
    assert.equal((await fetch(`${base}/api/combine/${aid.dra}/motion`)).status, 200, "the predicted-motion overlay is a prediction, not a measurement");
    await page.getByRole("tab", { name: "Spectral Explorer" }).click();
    const d = await page.getByTestId("spectrum-disabled").innerText();
    assert.match(d, /No spectrum is offered for this target/); assert.match(d, /nothing valid to measure/);
    assert.equal(await page.getByTestId("coadd-spectrum").count(), 0);
    await page.getByRole("tab", { name: "Analysis" }).click();
  });

  test("official targets: separate support levels, SCIENTIFIC_MEASUREMENT_VALIDATED is no for both, the other three entries keep their status", async () => {
    await page.goto(`${base}/#analysis`);
    await page.getByText("Show the five targets and their coverage").click();
    for (const [id, spectral] of [["eps_indi_b", "yes"], ["r_dra", "no"]]) {
      // RULE CHANGE (owner): level names are in data-level attributes, the page shows plain words.
      const lv = (await page.getByTestId(`levels-${id}`).locator("[data-level]").evaluateAll((els) => els.map((e) => `${e.getAttribute("data-level")}: ${e.querySelector("b").textContent}`).join("\n")) + " " + await page.getByTestId(`levels-${id}`).innerText());
      assert.match(lv, /SEARCH_SUPPORTED: yes/); assert.match(lv, /OBSERVATIONS_AVAILABLE: yes/); assert.match(lv, /TEMPORAL_VIEW_VERIFIED: yes/);
      assert.match(lv, new RegExp(`SPECTRAL_VIEW_VERIFIED: ${spectral}`)); assert.match(lv, /SCIENTIFIC_MEASUREMENT_VALIDATED: no/);
      assert.equal(await page.getByTestId(`official-${id}`).locator(".cov").getAttribute("data-status"), "SEE_LEVELS");
    }
    const j = await (await fetch(`${base}/api/official-targets`)).json();
    assert.deepEqual(Object.fromEntries(j.targets.map((t) => [t.id, t.status])), { barnard: "PRESET_REFUSED_BY_DESIGN", eps_indi_b: "SEE_LEVELS", wise0855: "PRESET_WITH_STORED_EVIDENCE", rw_aur: "PRESET_WITH_STORED_EVIDENCE", r_dra: "SEE_LEVELS" });
    assert.equal(j.targets.filter((t) => t.levels === null).length, 3);
  });

  test("zero outbound connections: the browser asked for nothing outside, and the backend's guard log is empty", async () => {
    assert.deepEqual(suite.external, []);
    assert.deepEqual(suite.attempts(), []);
  });
});

describe("Without the evidence directory the two targets say so and nothing is invented (guarded backend)", { skip: missing ?? false }, () => {
  let suite, base, page;
  // Start the guarded offline backend and browser.
  before(async () => { suite = await startSuite({ probePath: "/api/targets" }); ({ base } = suite); page = await suite.newPage(); });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  test("/targets keeps the three presets and adds the two live presets, the status says why, the official panel shows the levels as not available", async () => {
    const t = await (await fetch(`${base}/api/targets`)).json();
    // RULE CHANGE (owner): Epsilon Indi B and R Draconis are public presets that are fetched live from IRSA when the operator cutouts are not here.
    assert.deepEqual(t.map((x) => x.id), ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"]);
    assert.deepEqual(t.filter((x) => x.live).map((x) => x.id), ["eps_indi_b", "r_dra"]);
    assert.ok(t.every((x) => !x.evidence), "no stored cutouts are claimed for them");
    const st = await (await fetch(`${base}/api/target-evidence/status`)).json();
    assert.equal(st.directory_configured, false); assert.match(st.reason, /No stored cutouts of this target are available on this server/);
    assert.equal((await fetch(`${base}/api/target-evidence/eps_indi_b/analysis`)).status, 503);
    await page.goto(`${base}/#analysis`);
    await page.getByText("Show the five targets and their coverage").click();
    const id = "eps_indi_b";
    const lv = (await page.getByTestId(`levels-${id}`).locator("[data-level]").evaluateAll((els) => els.map((e) => `${e.getAttribute("data-level")}: ${e.querySelector("b").textContent}`).join("\n")) + " " + await page.getByTestId(`levels-${id}`).innerText());
    assert.match(lv, /OBSERVATIONS_AVAILABLE: no/); assert.match(lv, /TEMPORAL_VIEW_VERIFIED: no/); assert.match(lv, /No stored cutouts of this target are available on this server/);
    assert.ok((await page.getByRole("button", { name: "Epsilon Indi B", exact: true }).count()) >= 1, "the live preset is a button");
  });
});

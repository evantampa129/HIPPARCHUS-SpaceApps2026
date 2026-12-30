// Written mostly by an AI coding assistant (Anthropic Claude).
// "Can you spot the false discovery?": the student journey (Look, Guess, Learn why, Score, The big picture, Help), offline, on a phone and a wide
// screen, in both themes, by mouse and by keyboard.
// RULE CHANGE (owner, student journey): this file held the four-step exercise; stored pairs with a guess each replace it (four since the owner asked
// that every star be seen by eye). The whole walk, Look to Help, stays within 350 words as counted below. Every answer and
// number is read from the same data files the page shows, and the axe, sideways-scroll, button-size and focus rules are kept.
import assert from "node:assert/strict";
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { root, startSuite } from "./harness.mjs";

const axeSource = readFileSync(createRequire(import.meta.url).resolve("axe-core"), "utf8");
const read = (p) => JSON.parse(readFileSync(join(root, "frontend", "public", p), "utf8"));
const data = read("fooled/data.json");
const big = read("bigpicture/data.json");
const fool = read("foolus/data.json");
const shots = process.env.FOOLED_SHOTS;
const WORD = { changed: "It changed", no_change: "No clear change", cant_tell: "We can't tell" };
const BADGE = { trust: "Yes", unsure: "Not sure", distrust: "No" };
const WORD_LIMIT = 350;

describe("the false discovery journey (offline, stored pairs)", () => {
  let suite;
  before(async () => { suite = await startSuite({ probePath: "/api/targets" }); });
  after(async () => { await suite?.stop(); });

  const open = async (width, height, theme = "dark", motion = "no-preference") => {
    const page = await suite.newPage({ width, height }, { mode: "explore" });
    await page.emulateMedia({ reducedMotion: motion });
    await page.addInitScript((t) => window.localStorage.setItem("hipparchus.theme", t), theme);
    await page.goto(suite.base + "/?autorun=0");
    await page.getByTestId("fooled-open").click();
    await page.getByTestId("journey-title").waitFor();
    return page;
  };
  // What every screen of the journey must satisfy.
  const check = async (page, name) => {
    await page.waitForFunction(() => [...document.querySelectorAll(".fooled img")].every((i) => i.complete && i.naturalWidth > 0));
    await page.addScriptTag({ content: axeSource });
    const bad = await page.evaluate(async () => (await window.axe.run(".fooled")).violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`));
    assert.deepEqual(bad, [], name);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `no sideways scroll: ${name}`);
    for (const b of await page.locator(".fooled button:visible, .fooled a.btn:visible").all()) assert.ok((await b.boundingBox()).height >= 44, `a button under 44 px: ${name}`);
    if (shots) { mkdirSync(shots, { recursive: true }); await page.screenshot({ path: join(shots, `${name}.png`), fullPage: true }); }
  };

  for (const theme of ["light", "dark"]) for (const [width, height] of [[390, 844], [1280, 800]]) {
    test(`look, four guesses, why, score, big picture, help (${theme}, ${width} px)`, async () => {
      const page = await open(width, height, theme);
      const at = `${theme}-${width}`;
      // Every word the walk puts on the screen, screen by screen (the hidden numbers fold, the optional "Can you fool" and an opened dot are not on the walk).
      let words = 0;
      const tokens = (t) => t.split(/\s+/).filter((x) => /[\p{L}\p{N}]/u.test(x)).length;
      let before = new Set();
      // A line that stays on the same screen (the big picture before and after the dots leave) is read once.
      const count = async (same = false) => {
        const lines = (await page.getByTestId("fooled").innerText()).split("\n");
        words += lines.filter((l) => !same || !before.has(l)).reduce((n, l) => n + tokens(l), 0);
        before = new Set(lines);
      };
      assert.equal(await page.getByRole("complementary", { name: /Data provenance/ }).count(), 0, "provenance only at the end");
      await count();
      await check(page, `${at}-0-look`);
      await page.getByTestId("fooled-next").click();
      for (const [i, p] of data.journey.entries()) {
        assert.match(await page.getByTestId("fooled-step").innerText(), new RegExp(`^${i + 1} of ${data.journey.length} ·`));
        // Red marks only where ignored pixels are the reason, until the visitor asks for them.
        const marked = async () => (await page.getByTestId("pair-a").getAttribute("src")).includes("_marked");
        assert.equal(await page.getByTestId("journey-marks").isChecked(), p.cause === "saturation", p.key);
        assert.equal(await marked(), p.cause === "saturation", p.key);
        for (const figure of await page.locator(".fooled-pictures figcaption").allInnerTexts()) assert.match(figure, /^NASA SPHEREx/, p.key);
        if (p.date_a === p.date_b) assert.match(await page.locator(".fooled-pictures").innerText(), new RegExp(`${p.time_a} UT[\\s\\S]*${p.time_b} UT`));
        await count();
        await check(page, `${at}-${i + 1}-guess`);
        await page.getByTestId("journey-marks").click();
        assert.equal(await marked(), p.cause !== "saturation", p.key);
        await page.getByTestId(`answer-${p.answer}`).click();
        // RULE CHANGE: the RW Aur pair that passes also says "likely, not confirmed".
        assert.equal((await page.getByTestId("journey-verdict").innerText()).trim(), p.cause === "calibration" ? "Right. Likely, not confirmed." : "Right.");
        assert.equal((await page.getByTestId("journey-title").innerText()).replace(/^\S+\s+/, "").trim(), `Can we trust this comparison? ${BADGE[p.badge]}`);
        const why = await page.getByTestId("fooled-text").innerText();
        assert.ok(why.split(/\s+/).length <= 25, `${p.key}: ${why}`);
        for (const n of [p.percent, p.times, p.control_percent]) if (n !== undefined) assert.ok(why.includes(String(n)), `${p.key}: ${n} is not said`);
        assert.equal(await page.getByTestId("journey-evidence").getAttribute("href"), `?star=${p.star}`);
        assert.equal(await page.getByTestId("journey-not-same").count(), p.key === "trap" ? 1 : 0, p.key);
        await count();
        await check(page, `${at}-${i + 1}-why`);
        await page.getByTestId("fooled-next").click();
      }
      assert.match(await page.getByTestId("journey-title").innerText(), /4 of 4/);
      const c = data.counts;
      assert.match(await page.getByTestId("fooled-count").innerText(), new RegExp(`${c.naive_changes} of ${c.clean_pairs}.*${c.naive_changes_in_refused_pairs}`));
      await count();
      await check(page, `${at}-6-score`);
      await page.getByTestId("fooled-next").click();
      await page.getByTestId("bigpicture").getByTestId("big-dots").waitFor();
      await count();
      await page.getByTestId("big-numbers").locator("summary").click();
      assert.equal(await page.getByTestId("big-count-all").innerText(), String(big.total));
      for (const cause of big.causes) assert.equal(await page.getByTestId(`big-count-${cause}`).innerText(), String(big.counts[cause]));
      await check(page, `${at}-7-all-dots`);
      await page.getByTestId("big-numbers").locator("summary").click();
      await page.getByTestId("big-remove").click();
      await page.waitForFunction((n) => document.querySelector('[data-testid="big-dots"]').dataset.removed === String(n), big.causes.length - 1);
      assert.match(await page.getByTestId("big-lead").innerText(), new RegExp(`^${big.counts.kept} comparisons`));
      assert.match(await page.getByTestId("big-bright").innerText(), /^Main reason: a star too bright/);
      await count(true);
      await page.getByTestId("big-next").click();
      await page.getByTestId("big-pair").waitFor();
      await check(page, `${at}-8-one-pair`);
      await page.getByTestId("fooled-next").click();
      assert.match(await page.getByTestId("journey-worlds").getAttribute("href"), /^https:\/\/backyardworlds\.org\/$/);   // RULE CHANGE (final order 20): the address the challenge itself names
      assert.equal(await page.getByRole("complementary", { name: /Data provenance/ }).count(), 1);
      await count();
      await check(page, `${at}-9-help`);
      assert.ok(words <= WORD_LIMIT, `${words} words`);
      console.log(`journey words (${theme}, ${width} px): ${words}`);
      // "Can you fool HIPPARCHUS?": both pairs at all six slider positions, each answer as stored, and the SIMULATED label always in sight.
      await page.getByTestId("journey-fool").click();
      await page.getByTestId("foolus").waitFor();
      for (const pair of fool.pairs) for (const [i, a] of pair.answers.entries()) {
        await page.getByTestId(`fool-slider-${pair.key}`).fill(String(i));
        assert.ok((await page.getByTestId(`fool-answer-${pair.key}`).innerText()).startsWith(`Our answer: ${a.word}.`), `${pair.key} × ${a.times}`);
        assert.match(await page.getByTestId("fool-label").innerText(), /SIMULATED CHANGE on a real image · EXPERIMENTAL/);
      }
      assert.match(await page.getByTestId("fool-answer-comparable").innerText(), /You fooled us/);
      assert.match(await page.getByTestId("fool-answer-refused").innerText(), /Not fooled/);
      await check(page, `${at}-10-fool`);
      await page.close();
    });
  }

  test("by keyboard: each new screen takes focus on its heading, a wrong answer says the right one, progress survives a reload, Exit leaves", async () => {
    const page = await open(1280, 800);
    const press = async (testid) => { await page.getByTestId(testid).focus(); await page.keyboard.press("Enter"); };
    const focused = () => page.evaluate(() => document.activeElement?.getAttribute("data-testid"));
    await press("fooled-next");
    assert.equal(await focused(), "journey-title");
    const first = data.journey[0];
    const wrong = Object.keys(WORD).find((a) => a !== first.answer);
    await press(`answer-${wrong}`);
    assert.equal(await focused(), "journey-title");
    assert.ok((await page.getByTestId("journey-verdict").innerText()).includes(WORD[first.answer]));
    await page.reload();
    await page.getByTestId("journey-verdict").waitFor();
    // the answer screen has no step line any more (fewer words): the saved step shows on the next pair
    await press("fooled-next");
    assert.match(await page.getByTestId("fooled-step").innerText(), /^2 of 4 ·/);
    await press("fooled-back");
    await page.getByTestId("fooled-open").waitFor();
    await page.close();
  });

  test("with less motion asked for, the drawings stand still and the dots leave at once", async () => {
    const page = await open(390, 844, "dark", "reduce");
    await page.getByTestId("fooled-next").click();
    await page.getByTestId(`answer-${data.journey[0].answer}`).click();
    assert.equal(await page.evaluate(() => document.querySelector(".journey-draw").getAnimations({ subtree: true }).length), 0);
    await page.evaluate(() => window.localStorage.setItem("hipparchus.journey", JSON.stringify({ screen: "big", i: 3, answers: [] })));
    await page.reload();
    await page.getByTestId("big-remove").click();
    await page.waitForFunction((n) => document.querySelector('[data-testid="big-dots"]').dataset.removed === String(n), big.causes.length - 1, { timeout: 500 });
    await page.close();
  });
});

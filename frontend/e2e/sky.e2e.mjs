// Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
// The sky film on the front door, on the shipped films of the five challenge targets, offline: first picture without a click, playback controls,
// a moved object's position, a shared link, an honest refusal, and an axe check in both themes and on a phone.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { root, startSuite } from "./harness.mjs";

const axeSource = readFileSync(createRequire(import.meta.url).resolve("axe-core"), "utf8");

describe("the sky film (offline, shipped films)", () => {
  let suite;
  before(async () => {
    assert.ok(existsSync(join(root, "frontend", "dist", "sky", "index.json")), "the prepared films are not in the build");
    suite = await startSuite({ probePath: "/api/targets" });
  });
  after(async () => { await suite?.stop(); });

  const pictures = async (page) => {
    await page.waitForSelector('[data-testid="motion-switch"], [data-testid="sky-frame"], [data-testid="sky-offer"], [data-testid="sky-error"]', { timeout: 30000 }).catch(() => {});
    if (await page.getByTestId("motion-switch").count()) await page.getByTestId("motion-switch").click();
  };
  const open = async (path = "/?autorun=0", viewport = { width: 1300, height: 1000 }) => {
    const page = await suite.newPage(viewport, { mode: "explore" });
    await page.goto(suite.base + path);
    // RULE CHANGE (owner, final order part C): a star that moves opens with its long film (old surveys, then SPHEREx). These tests are about the SPHEREx
    // pictures, so they ask for those once; the long film has its own tests in front.e2e.mjs.
    await pictures(page);
    return page;
  };
  const date = (page) => page.getByTestId("sky-date").innerText();
  // RULE CHANGE (owner, home redesign): only previous, play, next, time and "Show what changed" stay on view; the rest is under "More controls".
  // RULE CHANGE (owner, one first screen): time, "Show what changed", the ready-made stars and "Measure this position" are under "More controls" too.
  const more = async (page) => { const d = page.getByTestId("sky-controls-more"); await d.waitFor(); if (!(await d.evaluate((n) => n.open))) await d.locator("> summary").click(); };

  test("a film is playing on arrival, with no click, and can be paused and stepped", async () => {
    const page = await open();
    await page.getByTestId("sky-frame").waitFor();
    const first = await date(page);
    await page.waitForFunction((d) => document.querySelector('[data-testid="sky-date"]').textContent !== d, first);
    await page.getByTestId("sky-play").click();
    assert.equal(await page.getByTestId("sky-play").innerText(), "Play");
    await more(page);
    await page.getByTestId("sky-scrub").fill("0");
    const a = await date(page), src = await page.getByTestId("sky-frame").getAttribute("src");
    await page.getByRole("button", { name: "Next picture" }).click();
    assert.notEqual(await date(page), a);
    await page.getByTestId("sky-change").check();
    assert.notEqual(await page.getByTestId("sky-frame").getAttribute("src"), src);
    assert.match(await page.getByTestId("sky-frame").getAttribute("alt"), /what differs from the first picture/);
    await page.close();
  });

  test("catalogued Gaia stars can be drawn over the film, and Barnard's Star's own square follows it", async () => {
    const page = await open();
    await page.getByTestId("sky-frame").waitFor();
    assert.equal(await page.getByTestId("sky-gaia-star").count(), 0);
    await more(page);
    await page.getByTestId("sky-gaia").check();
    assert.ok((await page.getByTestId("sky-gaia-star").count()) >= 5);
    await page.getByTestId("sky-play").click();
    const tops = [];
    for (const i of ["0", "3"]) {
      await page.getByTestId("sky-scrub").fill(i);
      tops.push(parseFloat(await page.locator(".gaia-star.fast").first().evaluate((n) => n.style.top)));
    }
    assert.ok(tops[1] < tops[0] - 1, `the fast star moves north between the first and last visit: ${tops}`);
    await page.getByTestId("sky-target-r_dra").click();
    await page.getByTestId("sky-saturated").waitFor();
    await page.close();
  });

  test("an out-of-date position typed in is named, and the star can be shown where it is now", async () => {
    const page = await open();
    await page.getByTestId("sky-frame").waitFor();
    await page.getByTestId("sky-input").fill("269.452077 4.693365");     // Barnard's Star, J2000
    await page.getByTestId("sky-go").click();
    // RULE CHANGE (owner, part B): the five stars open at once from their older coordinates too, so the film is already the one of where the star is now.
    assert.match(await page.getByTestId("sky-stale").innerText(), /old coordinates for Barnard's Star.*shows it where it is now/);
    assert.match(await page.getByTestId("sky-caption").innerText(), /Barnard's Star/);
    await page.close();
  });

  test("the picture can be magnified and moved with the keyboard, and the stars read as a list", async () => {
    const page = await open();
    await page.getByTestId("sky-frame").waitFor();
    await page.getByTestId("sky-play").click();
    await more(page);
    const at = () => page.getByTestId("sky-zoomed").evaluate((e) => e.style.transform);
    await page.getByTestId("sky-zoom-4").click();
    assert.match(await at(), /scale\(4\) translate\(0%, 0%\)/);
    await page.getByTestId("sky-view").focus();
    await page.keyboard.press("ArrowRight");
    assert.match(await at(), /translate\(-10%, 0%\)/);
    await page.getByTestId("sky-zoom-1").click();
    assert.match(await at(), /scale\(1\) translate\(0%, 0%\)/);
    await page.getByTestId("sky-gaia").check();
    await page.getByTestId("sky-gaia-list").locator("summary").click();
    assert.match(await page.getByTestId("sky-gaia-list").locator("li").first().innerText(), /G \d+\.\d: \d+″ (east|west), \d+″ (north|south) of the centre/);
    await page.close();
  });

  // Which positions can be measured depends on what the server holds, and a fresh checkout holds no cached cutouts.
  // So the server's answer is fixed here, both ways, instead of being read from the machine that runs the test.
  const openWith = async (change) => {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    for (const [path, edit] of Object.entries(change)) await page.route(new RegExp(`/api/${path}(\\?|$)`), async (route) => {
      const response = await route.fetch();
      await route.fulfill({ response, json: edit(await response.json()) });
    });
    await page.goto(suite.base + "/?autorun=0");
    await pictures(page);
    await page.getByTestId("sky-frame").waitFor();
    return page;
  };

  test("a server that can fetch new positions offers to measure the film's position", async () => {
    const page = await openWith({ fov: (limits) => ({ ...limits, stored_only: false }) });
    await more(page);
    const href = await page.getByTestId("sky-measure").getAttribute("href");
    assert.match(href, /ra=269\.4463&dec=4\.7667&detector=SPHEREx-D6$/);
    await page.getByTestId("sky-measure").click();
    await page.waitForURL(/detector=SPHEREx-D6/);
    await page.close();
  });

  test("a stored-only server with nothing stored at the position offers no measurement", async () => {
    const answered = [];
    const page = await openWith({
      fov: (limits) => { answered.push("fov"); return { ...limits, stored_only: true }; },
      targets: (body) => { answered.push("targets"); const bare = (t) => ({ ...t, evidence: false, stored_epochs: 0 }); return Array.isArray(body) ? body.map(bare) : { ...body, targets: body.targets.map(bare) }; },
    });
    await page.waitForLoadState("networkidle");
    assert.deepEqual([...new Set(answered)].sort(), ["fov", "targets"]);
    assert.equal(await page.getByTestId("sky-measure").count(), 0);
    await page.close();
  });

  // RULE CHANGE (owner, one first screen): the introduction now stands above the film; what follows the film is the why, who and how.
  test("while the first film is on its way, what follows it stays below the first screen", async () => {
    const page = await suite.newPage({ width: 390, height: 844 }, { mode: "explore" });
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    // RULE CHANGE (first screen): the first film is now the long one, so that is the file held back.
    await page.route(/\/motion\/barnard\.json$/, async (route) => { await held; await route.continue(); });
    await page.goto(suite.base + "/?autorun=0");
    await page.getByTestId("why-how").waitFor({ state: "attached" });
    const top = () => page.getByTestId("why-how").evaluate((e) => e.getBoundingClientRect().top);
    assert.ok(await top() >= 844, `what follows the film starts at ${await top()} px before the film arrives`);
    release();
    await page.getByTestId("motion-frame").waitFor();
    assert.ok(await top() >= 844);
    await page.close();
  });

  for (const theme of ["light", "dark"]) for (const [width, height] of [[390, 844], [1300, 1000]]) {
    test(`a SIMULATED Planet X moves with Earth's parallax, says SIMULATED on the picture and passes axe (${theme}, ${width} px)`, async () => {
      const page = await suite.newPage({ width, height }, { mode: "explore" });
      await page.addInitScript((t) => window.localStorage.setItem("hipparchus.theme", t), theme);
      // RULE CHANGE (owner, home redesign): the SIMULATED Planet X moved off the home; it is in Tools, behind its own button.
      await page.goto(suite.base + "/?autorun=0");
      await pictures(page);
      await page.getByTestId("sky-frame").waitFor();
      assert.equal(await page.getByTestId("sky-sim").count(), 0, "the home offers no simulated body");
      await page.getByTestId("mode-science").click();
      await page.getByTestId("sim-tool").click();
      await page.getByTestId("sky-frame").waitFor();
      await page.getByTestId("sky-play").click();
      assert.equal(await page.getByTestId("sky-sim-badge").count(), 0);
      await page.getByTestId("sky-sim").check();
      await page.getByTestId("sky-sim-badge").waitFor();
      await page.getByTestId("sky-sim-au").fill("2000");
      const words = () => page.getByTestId("sky-sim-words").innerText();
      const seen = new Set();
      const count = Number((await page.getByTestId("sky-caption").innerText()).match(/of (\d+)/)[1]);
      for (let n = 0; n < count; n++) {
        await page.getByTestId("sky-scrub").fill(String(n));
        assert.match(await words(), /^SIMULATED: on this date the body is [\d.]+′ (east|west), [\d.]+′ (north|south) of the centre/);
        assert.equal(await page.getByTestId("sky-sim-badge").innerText(), "SIMULATED Planet X");
        assert.match(await page.getByTestId("sky-caption").innerText(), /includes a SIMULATED body/);
        seen.add(await words());
      }
      assert.ok(seen.size > 1, "the body moves from picture to picture");
      assert.equal(await page.getByTestId("sky-sim-body").innerText(), "SIMULATED");
      assert.match(await page.getByTestId("sky-sim-controls").innerText(), /up to 1\.7′ either side/);
      assert.match(await page.getByTestId("sky-sim-controls").innerText(), /not in the data: no such body has been found/);
      await page.addScriptTag({ content: axeSource });
      const bad = await page.evaluate(async () => (await window.axe.run('[data-testid="sky-player"]')).violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`));
      assert.deepEqual(bad, []);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "no sideways scroll");
      if (process.env.SKY_SHOTS) await page.locator(".sky-stage").screenshot({ path: join(process.env.SKY_SHOTS, `sim-${theme}-${width}.png`) });
      await page.getByTestId("sky-sim-au").fill("400");
      assert.match(await page.getByTestId("sky-sim-controls").innerText(), /up to 8\.6′ either side/);
      let outside = 0;
      for (let n = 0; n < count; n++) { await page.getByTestId("sky-scrub").fill(String(n)); if (/outside this picture/.test(await words())) outside++; }
      assert.ok(outside > 0, "at 400 AU the body leaves a 6 arcminute picture on some dates, and the page says so");
      await page.getByTestId("sky-sim").uncheck();
      assert.equal(await page.getByTestId("sky-sim-badge").count(), 0);
      assert.equal(await page.getByTestId("sky-sim-body").count(), 0);
      await page.close();
    });
  }

  test("the day view is fetched only when chosen, and then has more pictures than the visit view", async () => {
    const page = await open();
    const asked = [];
    page.on("request", (r) => asked.push(r.url()));
    await page.reload();
    await pictures(page);
    await page.getByTestId("sky-frame").waitFor();
    assert.ok(!asked.some((u) => u.includes(".days.json")));
    const count = async () => Number((await page.getByTestId("sky-caption").innerText()).match(/of (\d+)/)[1]);
    const visits = await count();
    await more(page);
    await page.getByTestId("sky-step").selectOption("days");
    await page.waitForFunction((n) => Number(document.querySelector('[data-testid="sky-caption"]').textContent.match(/of (\d+)/)?.[1]) > n, visits);
    assert.ok(asked.some((u) => u.includes("barnard.days.json")));
    await page.close();
  });

  test("known asteroids: an offline server says unavailable; a prediction is circled, listed, labelled as not a detection and gone on another day", async () => {
    const page = await open();
    await page.getByTestId("sky-frame").waitFor();
    assert.equal(await page.getByTestId("sky-known").count(), 0);                      // day view only
    await more(page);
    await page.getByTestId("sky-step").selectOption("days");
    await page.getByTestId("sky-known").click();
    await page.waitForFunction(() => /unavailable/.test(document.querySelector('[data-testid="sky-known-status"]')?.textContent ?? ""));
    assert.equal(await page.getByTestId("sky-known-object").count(), 0);
    await page.route("**/api/sky/known*", (route) => {
      const q = new URL(route.request().url()).searchParams;                            // a made-up answer: one object at the centre
      return route.fulfill({ json: { status: "ok", limit_mag: 19, source: "test",
        objects: [{ name: "Test object", ra: Number(q.get("ra")), dec: Number(q.get("dec")), v: 12.8, rate_arcsec_h: 17 }] } });
    });
    await page.getByTestId("sky-known").click();
    await page.getByTestId("sky-known-object").waitFor();
    assert.match(await page.getByTestId("sky-known-status").innerText(), /not a detection/);
    assert.match(await page.getByTestId("sky-known-list").innerText(), /Test object, V 12\.8, moving 17 arcsec an hour/);
    await page.getByRole("button", { name: "Next picture" }).click();
    assert.equal(await page.getByTestId("sky-known-object").count(), 0);
    await page.close();
  });

  for (const theme of ["light", "dark"]) {
    test(`the known-asteroid list on a phone: axe finds no violation and nothing scrolls sideways (${theme})`, async () => {
      const page = await open("/?autorun=0", { width: 390, height: 900 });
      await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
      await page.route("**/api/sky/known*", (route) => {
        const q = new URL(route.request().url()).searchParams;                          // a made-up answer with a long name
        return route.fulfill({ json: { status: "ok", limit_mag: 19, source: "test",
          objects: [{ name: "216 Kleopatra (A880 GB) test object with a long name", ra: Number(q.get("ra")), dec: Number(q.get("dec")), v: 12.8, rate_arcsec_h: 17 }] } });
      });
      await page.getByTestId("sky-frame").waitFor();
      await more(page);
      await page.getByTestId("sky-step").selectOption("days");
      await page.getByTestId("sky-known").click();
      await page.getByTestId("sky-known-object").waitFor();
      await page.addScriptTag({ content: axeSource });
      const bad = await page.evaluate(async () => (await window.axe.run(document.querySelector('[data-testid="sky-player"]'))).violations
        .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`));
      assert.deepEqual(bad, []);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, "sideways scroll");
      const box = await page.getByTestId("sky-known").boundingBox();
      assert.ok(box.height >= 24, `the button is ${box.height} px tall`);
      await page.screenshot({ path: `${process.env.SKY_SHOTS ?? "/tmp"}/known_390_${theme}.png`, fullPage: false, clip: await page.getByTestId("sky-player").boundingBox() });
      await page.close();
    });
  }

  test("a slow download shows how far it is, and Stop cancels it on the server", async () => {
    const page = await open("/?autorun=0");
    await page.getByTestId("sky-frame").waitFor();
    const cancelled = [];
    await page.route("**/api/sky/frames*", () => { /* never answered: the download is still running */ });
    await page.route("**/api/progress/*", (route) => route.fulfill({ json: { stage: "download", n: 12, downloaded: 3, checked: 3 } }));
    await page.route("**/api/cancel/*", (route) => { cancelled.push(route.request().method()); return route.fulfill({ json: {} }); });
    await page.goto(`${suite.base}/?autorun=0&sky=10.5,20.25,D3,6`);
    await page.getByRole("button", { name: /Load its pictures/ }).click();             // a shared link with autorun off waits for the person
    await page.waitForFunction(() => /downloading cutouts, 3 of 12/.test(document.querySelector('[data-testid="sky-busy"]')?.textContent ?? ""));
    await page.getByTestId("sky-busy").getByRole("button", { name: "Stop" }).click();
    await page.getByTestId("sky-busy").waitFor({ state: "detached" });
    assert.deepEqual(cancelled, ["POST"]);
    await page.close();
  });

  test("with reduced motion the film waits for the person", async () => {
    const page = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(`${suite.base}/?autorun=0`);
    await pictures(page);
    await page.getByTestId("sky-frame").waitFor();
    assert.equal(await page.getByTestId("sky-play").innerText(), "Play");
    await page.close();
  });

  test("each of the five challenge targets plays, and the link to it can be shared", async () => {
    const page = await open();
    for (const id of ["barnard", "eps_indi_b", "wise0855", "rw_aur", "r_dra"]) {
      await more(page);
      await page.getByTestId(`sky-target-${id}`).click();
      await page.waitForFunction((i) => document.querySelector(`[data-testid="sky-target-${i}"]`).getAttribute("aria-pressed") === "true", id);
      assert.match(await page.getByTestId("sky-caption").innerText(), /1 of \d/);
    }
    assert.match(page.url(), /sky=248\.167233,66\.755024,D3,6/);
    const again = await open(new URL(page.url()).search);
    await again.getByTestId("sky-frame").waitFor();
    assert.match(await again.getByTestId("sky-caption").innerText(), /R Draconis/);
    await page.close();
    await again.close();
  });

  test("the challenge's own WISE 0855 position: the page says the object has moved and shows where it is now", async () => {
    const page = await open("/?autorun=0&sky=133.795129,-7.245147,D6,6");
    // RULE CHANGE (owner, part B): the challenge's own coordinates open the stored film of WISE 0855 at once, with no click and no archive.
    await page.getByTestId("sky-note").waitFor();
    assert.match(await page.getByTestId("sky-caption").innerText(), /WISE 0855/);
    await page.close();
  });

  test("a position this offline server cannot fetch is refused in words, with no picture standing in for it", async () => {
    const page = await open();
    await page.getByTestId("sky-frame").waitFor();
    await page.getByTestId("sky-input").fill("10.0 20.0");
    await page.getByTestId("sky-go").click();
    await page.getByTestId("sky-error").waitFor({ timeout: 30000 });
    assert.equal(await page.getByTestId("sky-frame").count(), 0);
    await page.close();
  });

  for (const [theme, width] of [["light", 1300], ["dark", 1300], ["light", 390], ["dark", 390]]) {
    test(`axe finds no violation in the film block; no sideways scroll (${theme}, ${width} px)`, async () => {
      const page = await open("/?autorun=0", { width, height: 900 });
      await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
      await page.getByTestId("sky-frame").waitFor();
      await page.getByTestId("sky-play").click();
      await page.locator(".sky-more summary").click();
      await page.addScriptTag({ content: axeSource });
      const bad = await page.evaluate(async () => (await window.axe.run(document.querySelector('[data-testid="sky-player"]'))).violations
        .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`));
      assert.deepEqual(bad, []);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, "sideways scroll");
      await page.close();
    });
  }
});

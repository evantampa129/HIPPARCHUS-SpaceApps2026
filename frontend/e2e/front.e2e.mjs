// Written by an AI coding assistant (Anthropic Claude).
// The first screen: the five challenge stars with no network service, no star left behind by a failed search, and the long films of things that move.
import { after, before, describe, test } from "node:test";
import assert from "node:assert/strict";
import { startSuite } from "./harness.mjs";

describe("first screen: five stars and their films (offline)", () => {
  let suite;
  before(async () => { suite = await startSuite({ probePath: "/api/targets" }); });
  after(async () => { await suite?.stop(); });

  const open = async (opts = {}) => {
    const page = await suite.newPage({ width: 1280, height: 800, ...opts }, { mode: "explore" });
    await page.goto(suite.base + "/?autorun=0");
    await page.getByTestId("motion-frame").waitFor();
    return page;
  };
  const shows = (page, name) => page.waitForFunction((n) => {
    const t = document.querySelector('[data-testid="sky-caption"]')?.textContent ?? document.querySelector('[data-testid="motion-switch"]')?.parentElement.textContent ?? "";
    return t.includes(n);
  }, name, { timeout: 30000 });
  const type = async (page, text) => { await page.getByTestId("sky-input").fill(text); await page.getByTestId("sky-go").click(); };
  const STARS = [["barnard", "Barnard's Star", "269.4463 4.7667"], ["eps_indi_b", "Epsilon Indi B", "331.096644 -56.80066"], ["wise0855", "WISE 0855", "08h55m10.831s, -7d14m42.53s"],
    ["rw_aur", "RW Aurigae", "76.956 30.401"], ["r_dra", "R Draconis", "248.167233 66.755024"]];

  test("each of the five opens by button, by name and by coordinates, with no name service and no live archive", async () => {
    const page = await open();
    const asked = [];
    page.on("request", (r) => { if (/\/explore\/resolve|\/sky\/frames/.test(r.url())) asked.push(r.url()); });
    for (const [id, name, coords] of STARS) {
      await page.getByTestId(`sky-target-${id}`).click();
      await shows(page, name);
      await type(page, name);
      await shows(page, name);
      await page.getByTestId(id === "rw_aur" ? "sky-target-r_dra" : "sky-target-rw_aur").click();
      await type(page, coords);
      await shows(page, name);
      assert.equal(await page.getByTestId("sky-error").count(), 0, `${name}: ${coords}`);
    }
    assert.deepEqual(asked, []);
    await page.close();
  });

  test("while another star is loading, no answer of the last one is offered", async () => {
    const page = await open();
    await page.getByTestId("sky-target-barnard").click();
    await page.locator('[data-testid="sky-open-answer"][href="?star=barnard"]').first().waitFor();
    let release;
    const held = new Promise((r) => { release = r; });
    await page.route((u) => /rw_aur[^/]*\.json/.test(u.pathname), async (r) => { await held; await r.continue(); });
    await page.getByTestId("sky-target-rw_aur").click();
    await page.waitForTimeout(800);
    assert.equal(await page.getByTestId("sky-open-answer").count(), 0);
    release();
    await page.locator('[data-testid="sky-open-answer"][href="?star=rw_aur"]').first().waitFor();
    await page.close();
  });

  test("a search that fails leaves no other star on the screen", async () => {
    const page = await open();
    for (const text of ["Nosuchstar 9", "10.0 20.0"]) {
      await page.getByTestId("sky-target-barnard").click();
      await page.getByTestId("motion-frame").waitFor();
      await type(page, text);
      await page.getByTestId("sky-error").waitFor();
      assert.equal(await page.locator('[data-testid="motion-frame"], [data-testid="sky-frame"]').count(), 0, text);
      assert.doesNotMatch(await page.getByTestId("front-film").innerText(), /Barnard/);
    }
    await page.close();
  });

  test("the long film: real dates and telescopes, a mark, a path that hides, pause, First / Last, and the warning about colours", async () => {
    const page = await open();
    const badge = () => page.getByTestId("motion-badge").innerText();
    await page.getByTestId("motion-play").click();
    assert.equal(await page.getByTestId("motion-play").innerText(), "Play");
    await page.getByTestId("motion-first-last").click();
    const a = await badge();
    await page.getByTestId("motion-first-last").click();
    const b = await badge();
    assert.deepEqual([a, b].map((t) => t.slice(0, 4)).sort(), ["1950", a.startsWith("1950") ? b.slice(0, 4) : a.slice(0, 4)].sort());
    assert.match(a + b, /Palomar plate/);
    assert.match(a + b, /SPHEREx/);
    assert.match(await page.getByTestId("motion-note").innerText(), /Different telescopes and colours: compare position, not brightness/);
    assert.equal(await page.getByTestId("motion-path").count(), 1);
    await page.getByTestId("motion-show-path").uncheck();
    assert.equal(await page.getByTestId("motion-path").count(), 0);
    await page.close();
  });

  test("the WISE 0855 film says it is not SPHEREx and shows the real SPHEREx picture beside it", async () => {
    const page = await open();
    await page.getByTestId("sky-target-wise0855").click();
    await page.getByTestId("motion-beside").waitFor();
    assert.match(await page.getByTestId("motion-banner").innerText(), /WISE images, not SPHEREx/);
    assert.match(await page.getByTestId("motion-beside").innerText(), /SPHEREx.*there, but faint/s);
    await page.close();
  });

  test("with reduced motion the film does not start by itself", async () => {
    const page = await suite.newPage({ width: 390, height: 844 }, { mode: "explore" });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(suite.base + "/?autorun=0");
    await page.getByTestId("motion-frame").waitFor();
    assert.equal(await page.getByTestId("motion-play").innerText(), "Play");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth) <= 390);
    await page.close();
  });

  test("More controls reaches Add, Subtract, Field of view, Gaia, WISE, Flags, Spectrum and Copy link", async () => {
    const page = await open();
    await page.locator('[data-testid="sky-controls-more"] > summary').click();
    for (const id of ["tool-add", "tool-wise", "tool-flags", "tool-spectrum", "tool-link", "sky-change", "sky-fov", "sky-gaia"]) assert.equal(await page.getByTestId(id).count(), 1, id);
    await page.getByTestId("sky-change").check();
    await page.getByTestId("sky-frame").waitFor();           // subtracting works on the SPHEREx pictures, so they are shown
    await page.getByTestId("tool-spectrum").click();
    await page.waitForFunction(() => location.hash === "#spectral", null, { timeout: 60000 });
    await page.close();
  });

  test("Go back to 2010: WISE years stand before the SPHEREx pictures, the choice stays in the link, and a refusal is said plainly", async () => {
    const page = await open();
    const pixel = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
    let fail = false;
    await page.route("**/api/sky/wise**", (r) => r.fulfill(fail
      ? { status: 503, contentType: "application/json", body: JSON.stringify({ detail: "The IRSA archive could not be reached.", code: "archive_down" }) }
      : { contentType: "application/json", body: JSON.stringify({ frames: [2010, 2024].map((y) => ({ date: `${y}-05-01`, date_last: `${y}-05-02`, telescope: "WISE", image: pixel })), partial: false, n_years: 2, credit: "WISE and NEOWISE" }) }));
    await page.getByTestId("sky-target-rw_aur").click();
    await shows(page, "RW Aurigae");
    await page.getByTestId("since-2010").click();
    await page.getByTestId("motion-first-last").waitFor();
    await page.getByTestId("motion-play").click();
    await page.getByRole("button", { name: /^2010 · WISE$/ }).click();
    assert.equal(await page.getByTestId("motion-badge").innerText(), "2010 · WISE");
    assert.ok(await page.getByRole("button", { name: /· SPHEREx$/ }).count() > 0);
    assert.equal(await page.getByTestId("motion-path").count(), 0);
    assert.match(page.url(), /sky=.*&since=2010/);
    await page.reload();
    await page.getByTestId("motion-first-last").waitFor();          // the link alone opens it again
    await page.getByTestId("since-2010").click();
    await page.getByTestId("sky-frame").waitFor();
    assert.doesNotMatch(page.url(), /since=/);
    fail = true;
    await page.getByTestId("since-2010").click();
    assert.match(await page.getByTestId("since-error").innerText(), /could not be reached/);
    await page.close();
  });

  test("Go back to 2010 shows the first years as they arrive and keeps the picture on screen when more come", async () => {
    const page = await open();
    const pixel = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
    const old = (y) => ({ date: `${y}-05-01`, date_last: `${y}-05-02`, telescope: "WISE", image: pixel });
    let finish;
    const finished = new Promise((ok) => { finish = ok; });
    await page.route("**/api/progress/**", (r) => {
      const after = new URL(r.request().url()).searchParams.get("pictures_after");
      return r.fulfill({ contentType: "application/json", body: JSON.stringify({ stage: "wise", n: 12, checked: 8, pictures: after === "0" ? [old(2010), old(2024)] : [] }) });
    });
    await page.route("**/api/sky/wise**", async (r) => {
      await finished;
      await r.fulfill({ contentType: "application/json", body: JSON.stringify({ frames: [2010, 2015, 2024].map(old), partial: false, n_years: 3, credit: "WISE and NEOWISE" }) });
    });
    await page.getByTestId("sky-target-rw_aur").click();
    await shows(page, "RW Aurigae");
    await page.getByTestId("since-2010").click();
    await page.getByTestId("motion-first-last").waitFor();
    assert.match(await page.getByTestId("since-more").innerText(), /More years are on their way\. This can take about a minute/);
    await page.getByTestId("motion-play").click();
    await page.getByRole("button", { name: /^2024 · WISE$/ }).click();
    finish();
    await page.getByRole("button", { name: /^2015 · WISE$/ }).waitFor();
    assert.equal(await page.getByTestId("motion-badge").innerText(), "2024 · WISE");
    assert.equal(await page.getByTestId("since-more").count(), 0);
    await page.close();
  });

  test("the other fast stars open from stored pictures, and the changing stars show their years", async () => {
    const page = await open();
    const asked = [];
    page.on("request", (r) => { if (/\/explore\/resolve|\/sky\/frames/.test(r.url())) asked.push(r.url()); });
    for (const [id, name] of [["kapteyn", "Kapteyn"], ["wolf359", "Wolf 359"], ["luhman16", "Luhman 16"]]) {
      await page.getByTestId(`fast-${id}`).click();
      await page.waitForFunction((n) => document.querySelector('[data-testid="motion-frame"]')?.alt.startsWith(n), name, { timeout: 30000 });
      assert.match(await page.getByTestId("fast-note").innerText(), /not one of the challenge's five targets/);
      assert.equal(await page.getByTestId("sky-words").count(), 0);
    }
    assert.deepEqual(asked, []);
    await page.getByTestId("sky-target-rw_aur").click();
    await page.getByTestId("brightness").waitFor();
    assert.equal(await page.locator("#sky-h").innerText(), "See what changed.");
    assert.ok(await page.getByTestId("brightness-spherex").count() > 0);
    assert.equal(await page.getByTestId("fast-note").count(), 0);
    await page.getByTestId("sky-target-barnard").click();
    await page.getByTestId("motion-frame").waitFor();
    assert.equal(await page.getByTestId("brightness").count(), 0);
    await page.close();
  });

  test("the places still to be filled are named on a preview copy only", async () => {
    const page = await open();
    await page.goto(suite.base + "/#about");
    await page.getByTestId("tagline").waitFor();
    assert.equal(await page.getByTestId("to-be-added").count(), 0);
    await page.route((u) => u.pathname === "/", async (r) => {
      const res = await r.fetch();
      await r.fulfill({ response: res, body: (await res.text()).replace("</body>", '<div data-testid="preview-banner">Preview</div></body>') });
    });
    await page.reload();
    assert.equal(await page.getByTestId("to-be-added").locator("li").count(), 4);
    await page.close();
  });
});

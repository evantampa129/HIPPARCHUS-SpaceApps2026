// Real-browser test of the sky-map wheel rule (the wheel over the map swallowed the page scroll).
// Aladin Lite is loaded from a CDN at run time and the offline suites refuse every outside request, so this test is NOT part of test:e2e:offline.
// Give it the pinned file (the page checks its SHA-384, so any other file is refused):
//   curl -o /tmp/aladin.js https://cdn.jsdelivr.net/npm/aladin-lite@3.8.2/dist/aladin.js
//   npm run build && HIPPARCHUS_ALADIN_JS=/tmp/aladin.js npm run test:e2e:aladin
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, startSuite } from "./harness.mjs";

describe("the sky map and the mouse wheel", () => {
  let suite, aladin;
  // Start the guarded offline backend and browser.
  before(async () => {
    if (!process.env.HIPPARCHUS_ALADIN_JS) throw new Error("set HIPPARCHUS_ALADIN_JS to a copy of aladin-lite@3.8.2/dist/aladin.js (see the header of this file)");
    aladin = readFileSync(process.env.HIPPARCHUS_ALADIN_JS);
    const demoDir = makeSyntheticDataset();
    suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic: true,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); });

  test("page scroll over the map scrolls the page and does not zoom; a click makes the wheel zoom", async () => {
    const page = await suite.newPage({ width: 1100, height: 700 }, { mode: "science" });
    await page.route("https://cdn.jsdelivr.net/**", (r) => r.fulfill({ status: 200, contentType: "text/javascript", headers: { "access-control-allow-origin": "*" }, body: aladin }));
    await page.goto(`${suite.base}/?autorun=0&view=sky`);
    await page.getByTestId("map-wheel-hint").waitFor({ timeout: 60000 });
    const field = () => page.evaluate(() => [...document.querySelectorAll(".readout div")].map((d) => d.innerText.replace(/\n/g, " ")).find((t) => /FIELD/i.test(t)));
    const scrollY = () => page.evaluate(() => window.scrollY);
    const toMap = async () => { await page.locator(".aladin").scrollIntoViewIfNeeded(); await page.evaluate(() => window.scrollBy(0, 150)); await page.waitForTimeout(300); return page.locator(".aladin").boundingBox(); };
    let box = await toMap();
    const f0 = await field(), y0 = await scrollY();
    await page.mouse.move(box.x + box.width / 2, box.y + 200);
    await page.mouse.wheel(0, 300); await page.waitForTimeout(700);
    assert.ok((await scrollY()) > y0 + 100, `the page must scroll when the wheel turns over the map (scrollY ${y0} -> ${await scrollY()})`);
    assert.equal(await field(), f0, "the map must not zoom before a click");
    box = await toMap();
    await page.mouse.move(box.x + box.width / 2, box.y + 200); await page.mouse.down(); await page.mouse.up();
    await page.mouse.wheel(0, -300); await page.waitForTimeout(700);
    assert.notEqual(await field(), f0, "after a click the wheel zooms the map");
    await page.close();
  });

  test("with Ctrl held (also a trackpad pinch) the wheel zooms the map at once, with no click", async () => {
    const page = await suite.newPage({ width: 1100, height: 700 }, { mode: "science" });
    await page.route("https://cdn.jsdelivr.net/**", (r) => r.fulfill({ status: 200, contentType: "text/javascript", headers: { "access-control-allow-origin": "*" }, body: aladin }));
    await page.goto(`${suite.base}/?autorun=0&view=sky`);
    await page.getByTestId("map-wheel-hint").waitFor({ timeout: 60000 });
    await page.locator(".aladin").scrollIntoViewIfNeeded(); await page.evaluate(() => window.scrollBy(0, 150)); await page.waitForTimeout(300);
    const box = await page.locator(".aladin").boundingBox();
    const field = () => page.evaluate(() => [...document.querySelectorAll(".readout div")].map((d) => d.innerText.replace(/\n/g, " ")).find((t) => /FIELD/i.test(t)));
    const f0 = await field();
    await page.mouse.move(box.x + box.width / 2, box.y + 200);
    await page.keyboard.down("Control"); await page.mouse.wheel(0, -300); await page.keyboard.up("Control"); await page.waitForTimeout(900);
    assert.notEqual(await field(), f0, "Ctrl+wheel zooms the map without a click");
    await page.close();
  });
});

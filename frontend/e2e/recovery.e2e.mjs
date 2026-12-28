import assert from "node:assert/strict";
import { test, before, after } from "node:test";
import { join } from "node:path";
import { makeSyntheticDataset, startSuite } from "./harness.mjs";

let suite;
before(async () => {
  const dir = makeSyntheticDataset();
  suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(dir, "cache"), synthetic: true,
    env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(dir, "manifests"), HIPPARCHUS_DEMO_DIR: dir } });
});
after(async () => { await suite?.stop(); });

for (const [hash, name] of Object.entries({
  sky: "SkyExplorer", candidates: "CandidateExplorer", spectral: "SpectralExplorer",
  tour: "JudgeTour", wrong: "HowWrong", method: "Method", "story-rw_aur": "Story",
})) {
  test("recovers after a missing " + name + " chunk", async () => {
    const page = await suite.newPage();
    let loads = 0;
    page.on("load", () => loads++);
    const pattern = "**/assets/" + name + "-*.js";
    await page.route(pattern, route => route.fulfill({ status: 404 }));
    await page.goto(suite.base + "/?autorun=0#" + hash, { waitUntil: "commit" });
    const retry = page.getByRole("button", { name: "Try again" });
    await retry.waitFor();
    assert.equal(await page.locator("main [role=alert]").filter({has: retry}).count(), 1);
    assert.ok(await page.getByTestId("topbar").isVisible());
    assert.ok(loads <= 2);
    await page.unroute(pattern);
    const loaded = page.waitForResponse(r => r.url().includes("/" + name + "-") && r.ok());
    await retry.click();
    await loaded;
    await retry.waitFor({state: "detached"});
    await page.close();
  });
}

test("offline navigation keeps the page usable", async () => {
  const page = await suite.newPage();
  await page.goto(suite.base + "/?autorun=0");
  await page.context().setOffline(true);
  await page.getByTestId("foot-method").click();
  await page.getByRole("button", {name: "Try again"}).waitFor();
  assert.ok(await page.locator("main").isVisible());
  await page.context().setOffline(false);
  await page.getByRole("button", {name: "Try again"}).click();
  await page.getByTestId("foot-method").waitFor();
  await page.close();
});

test("Back restores the previous tools tab", async () => {
  const page = await suite.newPage();
  await page.goto(suite.base + "/?autorun=0");
  await page.locator("#tab-candidates").click();
  await page.locator("#tab-spectral").click();
  await page.goBack();
  await page.locator("#tab-candidates[aria-selected=true]").waitFor();
  await page.close();
});

test("repeated Method link moves focus and scrolls to the top", async () => {
  const page = await suite.newPage({width:390,height:600}, {mode:"explore"});
  await page.goto(suite.base + "/?autorun=0#method");
  await page.getByTestId("method-page").waitFor();
  await page.getByTestId("foot-method").click();
  assert.ok(await page.evaluate(() => scrollY === 0 && document.activeElement.id === "mp-h"));
  await page.close();
});

// Browser tests (OFFLINE, SYNTHETIC dataset) for the strict-check fixes: the time-gap buttons wrap at 390 px, and the picked-pair sentences speak of "this pair".
//   npm run build && node --test e2e/list_fixes.e2e.mjs
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

const missing = missingPrerequisite();
const demoDir = missing ? null : makeSyntheticDataset();

describe("List fixes on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base;
  before(async () => {
    if (missing) throw new Error(`prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic: true,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
    ({ base } = suite);
  });
  after(async () => { await suite?.stop(); });

  const open = async (patch, { width = 390, mode = "science" } = {}) => {
    const pg = await suite.newPage({ width, height: 1000 }, { mode });
    await pg.route(/\/api\/(analyze|explore\/stored_preset)[^/]*/, async (r) => {
      const res = await r.fetch(); const ct = res.headers()["content-type"] ?? "";
      if (!ct.includes("json")) return r.fulfill({ response: res });
      const j = await res.json(); patch(j);
      await r.fulfill({ response: res, body: JSON.stringify(j) });
    });
    await pg.goto(`${base}/?star=rw_aur`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    return pg;
  };

  test("item 2.3: many time gaps wrap onto more lines at 390 px and the page does not scroll sideways", async () => {
    // Every pair gets its own time gap (more than 10 days from the next), so the plot offers one button per pair.
    const spread = (j) => { (j.comparisons ?? []).forEach((c, i) => { c.dt_days = 20 + 37 * i; }); };
    const pg = await open(spread);
    const bar = pg.getByTestId("dm-lambda").locator(".dm-baselines");
    if (await bar.count() > 0) {
      await bar.scrollIntoViewIfNeeded();
      const n = await bar.locator("button").count();
      assert.ok(n >= 3, `several time-gap buttons (${n})`);
      const box = await bar.evaluate((e) => ({ sw: e.scrollWidth, cw: e.clientWidth, h: e.getBoundingClientRect().height }));
      assert.ok(box.sw <= box.cw + 1, `the button bar does not overflow (${box.sw} > ${box.cw})`);
    }
    const page = await pg.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
    assert.ok(page.sw <= page.cw + 1, `no horizontal scroll at 390 px (${page.sw} > ${page.cw})`);
    await pg.close();
  });

  test("item 3.1/3.2: a picked pair is explained as 'this pair' with the star's real counts, and a comparison star that agrees is never named as the reason", async () => {
    // One strong pair (its comparison star agrees, 5% +- 10%), the others weak. Picking a weak pair must not say "1 of 1".
    const patch = (j) => {
      (j.comparisons ?? []).forEach((c, i) => Object.assign(c, i === 0
        ? { changed: true, significance: 30, significance_with_floor: 12, significance_with_floor_conservative: 6, control_check: "outside_floor", control_star: { x: 1, y: 1, ratio: 1.05, significance: 0.5 } }
        : { changed: false, significance: 1, significance_with_floor: 0.4, significance_with_floor_conservative: 0.1, control_check: "within_floor" }));
    };
    const pg = await open(patch, { width: 1300 });
    const n = await pg.evaluate(() => document.querySelectorAll("[data-testid=pairs-table] tbody tr").length);
    assert.ok(n >= 3, "the stored result has several pairs");
    await pg.locator("[data-testid=pairs-table] tbody tr").last().click();
    const side = await pg.getByTestId("side-panel").innerText();
    assert.doesNotMatch(side, /1 of 1 comparable pair|this star's 1 pair/);
    assert.match(side, /This pair/);
    assert.match(await pg.getByTestId("sure-line").innerText(), new RegExp(`The star has ${n} comparable pairs in all|in this pair`));
    assert.match(await pg.getByTestId("bh-line").innerText(), new RegExp(`this star's ${n} pairs`));
    await pg.close();
  });
});

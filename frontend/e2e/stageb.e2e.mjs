// Browser tests (OFFLINE, SYNTHETIC dataset): "How to read this result", "Reproduce this result".
//   npm run build && node --test e2e/stageb.e2e.mjs
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();

describe("Stage B on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Open a stored result at the given width.
  const openStored = async (width) => {
    const pg = await suite.newPage({ width, height: 1000 }, { mode: "explore" });
    await pg.route("**/api/analyze*", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_result = { id: "rw_aur", name: "RW Aurigae" }; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
    await pg.goto(`${base}/?star=rw_aur`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    return pg;
  };

  test("B1: every card has two lines (what it is, what it does not mean) and a visible link to the known limits, fitting 390 px", async () => {
    for (const width of [1300, 390]) {
      const pg = await openStored(width);
      const box = pg.getByTestId("how-to-read");
      await box.scrollIntoViewIfNeeded();
      await box.locator("summary").click();
      const cards = await box.locator("[data-testid^=read-]").count();
      assert.ok(cards >= 5, "at least five cards are explained");
      assert.equal(await box.locator("dd").count(), cards * 2, "two lines per card");
      const link = pg.getByTestId("limitations-link").getByRole("link");
      assert.match(await link.getAttribute("href"), /docs\/DETAILS\.md#known-limits$/);
      assert.ok(await link.isVisible(), "the link is visible without opening anything");
      const h = (await link.boundingBox()).height; assert.ok(h >= 44, `touch target ${h}`);
      assert.equal(await pg.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, `no sideways scroll at ${width}`);
      await pg.close();
    }
  });

  test("B2: Reproduce this result asks only when opened, shows method, commit, hashes and commands, and Copy puts them on the clipboard", async () => {
    const pg = await openStored(1300);
    await pg.context().grantPermissions(["clipboard-read", "clipboard-write"]).catch(() => {});
    let asked = 0;
    const card = { id: "rw_aur", name: "RW Aurigae", method_version: "the frozen pair check", repo_commit: null, commands: ["./reproduce.sh", "cd backend", "python scripts/reproduce_evidence.py"], inputs: [{ file: "a.fits", sha256: "ab".repeat(32), bytes: 10 }, { file: "b.fits", sha256: "cd".repeat(32), bytes: 12 }] };
    await pg.route("**/api/explore/stored_preset/rw_aur/reproduce", (r) => { asked++; return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(card) }); });
    assert.equal(asked, 0, "nothing is asked before the card is opened");
    const box = pg.getByTestId("reproduce-result");
    await box.scrollIntoViewIfNeeded();
    await box.locator("summary").click();
    await pg.getByTestId("repro-commands").waitFor();
    assert.equal(asked, 1);
    assert.equal(await pg.getByTestId("repro-method").innerText(), "the frozen pair check");
    assert.match(await pg.getByTestId("repro-commit").innerText(), /not recorded by this server/);
    assert.match(await pg.getByTestId("repro-hashes").innerText(), new RegExp(`${"ab".repeat(32)}  a\\.fits`));
    await pg.getByTestId("repro-copy").click();
    await pg.getByTestId("repro-note").waitFor();
    assert.match(await pg.getByTestId("repro-note").innerText(), /Copied|Copy is not available/);
    await pg.close();
  });

  test("B1: an embedded page carries no link to the repository", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    await pg.route("**/api/analyze*", async (r) => { const res = await r.fetch(); const j = await res.json(); j.stored_result = { id: "rw_aur", name: "RW Aurigae" }; await r.fulfill({ response: res, body: JSON.stringify(j) }); });
    await pg.goto(`${base}/?star=rw_aur&embed=1`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 });
    assert.equal(await pg.getByTestId("limitations-link").count(), 0);
    assert.equal(await pg.locator('a[href*="HIPPARCHUS-SpaceApps2026"]').count(), 0);
    await pg.close();
  });

  test("B2: a live (not stored) result has no Reproduce card", async () => {
    const pg = await suite.newPage({ width: 1300, height: 1000 }, { mode: "explore" });
    await pg.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1`);
    await pg.getByTestId("result-view").waitFor({ timeout: 60000 }).catch(() => {});
    assert.equal(await pg.getByTestId("reproduce-result").count(), 0);
    await pg.close();
  });
});

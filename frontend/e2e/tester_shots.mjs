// Screenshots for the tester documents (docs/img/tester/*.png): the REAL local build, stored listings only, offline and guarded like the e2e suites.
// Not a test. It writes only to docs/img/tester/ (never to the README images).
//   npm run build && HIPPARCHUS_SHOTS_CACHE=<directory of stored cutouts> node e2e/tester_shots.mjs
// RULE CHANGE (owner, home redesign): a case card opens its answer through a link (it was a button). What each test asserts is unchanged.
import { startSuite } from "./harness.mjs";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
// Folder of stored cutouts the screenshots are taken from.
const cache = process.env.HIPPARCHUS_SHOTS_CACHE ?? join("..", "data", "cache");
// Where the screenshots are written.
const out = "../docs/img/tester/";
mkdirSync(out, { recursive: true });
const suite = await startSuite({ probePath: "/api/health", cacheDir: cache, env: { HIPPARCHUS_PUBLIC: "1" } });
const base = suite.base;
// Browser window size used for the shots.
const V = { width: 1300, height: 900 };
try {
  let page = await suite.newPage(V, { mode: "explore" });
  await page.goto(`${base}/?autorun=0`);
  await page.getByTestId("home-cases").waitFor();
  await page.screenshot({ path: out + "01_home.png" });
  await page.getByTestId("case-rw_aur").getByRole("link").click();
  await page.getByTestId("result-view").waitFor({ timeout: 120000 });
  await page.getByTestId("stage").waitFor();
  await page.waitForTimeout(800);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(400);
  await page.screenshot({ path: out + "02_rw_aur_result.png" });
  await page.close();

  page = await suite.newPage(V, { mode: "explore" });
  await page.goto(`${base}/?autorun=0`);
  await page.getByTestId("case-barnard").getByRole("link").click();
  await page.getByTestId("result-view").waitFor({ timeout: 120000 });
  await page.waitForTimeout(1500);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(400);
  await page.screenshot({ path: out + "03_barnard_refusal.png" });
  await page.close();

  page = await suite.newPage({ width: 1300, height: 1100 }, { mode: "science" });
  await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
  await page.getByRole("button", { name: "2. Analyze epochs" }).click();
  await page.getByTestId("trust-map-svg").waitFor({ timeout: 120000 });
  await page.getByTestId("trust-map").screenshot({ path: out + "04_trust_map.png" });
  await page.close();

} finally { await suite.stop(); }
console.log("tester shots ok");

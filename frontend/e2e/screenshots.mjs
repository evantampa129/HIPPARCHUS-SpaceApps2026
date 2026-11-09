// Regenerates the five interface screenshots of the README (docs/img/ui_*.png) from the REAL stored data, offline and guarded like the e2e suites:
// stored listings only (HIPPARCHUS_PUBLIC=1), every non-local request refused, nothing downloaded. Not a test (it does not end in .e2e.mjs).
//   npm run build && HIPPARCHUS_SHOTS_CACHE=<directory of stored cutouts> node e2e/screenshots.mjs
import { startSuite } from "./harness.mjs";
import { homedir } from "node:os";
import { join } from "node:path";
// Folder of stored cutouts the screenshots are taken from.
const cache = process.env.HIPPARCHUS_SHOTS_CACHE ?? join(homedir(), "projects/HIPPARCHUS/data/cache");
const suite = await startSuite({ probePath: "/api/health", cacheDir: cache, env: { HIPPARCHUS_PUBLIC: "1" } });
// Where the screenshots are written.
const out = "../docs/img/";
try {
  let page = await suite.newPage({ width: 1100, height: 760 });
  await page.goto(`${suite.base}/?autorun=0`);
  await page.getByTestId("home-more").locator("summary").click();   // "How it works?" sits behind More since the easy front door
  await page.getByTestId("how-it-works").click();
  await page.getByTestId("first-run").waitFor();
  await page.screenshot({ path: out + "ui_first_run.png" });
  await page.close();
  page = await suite.newPage({ width: 1100, height: 900 });
  await page.goto(`${suite.base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
  await page.getByRole("button", { name: "2. Analyze epochs" }).click();
  await page.getByTestId("trust-map-svg").waitFor({ timeout: 120000 });
  await page.getByTestId("trust-map").screenshot({ path: out + "ui_trust_map.png" });
  await page.close();
  page = await suite.newPage({ width: 1100, height: 900 });
  await page.goto(`${suite.base}/?ra=133.76&dec=-7.2424&detector=SPHEREx-D6&autorun=0`);
  await page.getByRole("button", { name: "2. Analyze epochs" }).click();
  await page.getByTestId("motion-track-svg").waitFor({ timeout: 120000 });
  await page.getByTestId("motion-slider").fill("12");
  await page.getByTestId("motion-track").screenshot({ path: out + "ui_motion_track.png" });
  await page.close();
  // The timeline with the wavelength and flux charts (RW Aur, real stored cutouts), and the first-run tour in the light theme.
  page = await suite.newPage({ width: 1100, height: 1000 });
  await page.goto(`${suite.base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
  await page.getByRole("button", { name: "2. Analyze epochs" }).click();
  await page.getByTestId("chart-flux").waitFor({ timeout: 120000 });
  await page.locator("section.card", { has: page.getByTestId("chart-flux") }).screenshot({ path: out + "ui_charts.png" });
  await page.close();
  page = await suite.newPage({ width: 1100, height: 760 });
  await page.goto(`${suite.base}/?autorun=0`);
  await page.getByTestId("home-more").locator("summary").click();   // "How it works?" sits behind More since the easy front door
  await page.getByTestId("how-it-works").click();
  await page.getByTestId("first-run").waitFor();
  await page.getByTestId("theme-toggle").click();
  await page.getByTestId("tour-next").click();
  await page.locator("button.tour-focus").waitFor();
  await page.waitForTimeout(600);   // the colour transition of the theme change (0.2 s) must be over
  await page.screenshot({ path: out + "ui_light_tour.png" });
  await page.close();
} finally { await suite.stop(); }
console.log("shots ok");

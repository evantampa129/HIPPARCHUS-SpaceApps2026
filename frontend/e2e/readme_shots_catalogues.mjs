// Two README screenshots that need a real catalogue answer: Gaia DR3 and CatWISE2020 marks on a stored Barnard frame.
// The page and the stored cutouts are local; only the backend's small catalogue cone queries (Gaia TAP, IRSA TAP) leave the machine, as in the live app.
// No cutout or image is downloaded (the Barnard analysis is the stored one). Not a test.
//   npm run build && node e2e/readme_shots_catalogues.mjs
import { spawn } from "node:child_process";
import { join } from "node:path";
import { freePort, findBrowser, pythonPath, root } from "./harness.mjs";
// A free local port to serve the app on.
const port = await freePort(), base = `http://127.0.0.1:${port}`;
const env = { ...process.env, HIPPARCHUS_CACHE_DIR: join(root, "data", "cache") };
const srv = spawn(pythonPath(), ["-m", "uvicorn", "hipparchus.serve:app", "--host", "127.0.0.1", "--port", String(port)], { cwd: join(root, "backend"), env, stdio: "ignore" });
const { chromium } = await import("playwright-core");
let browser;
try {
  // Wait until the backend answers.
  for (let i = 0; i < 150; i++) { try { if ((await fetch(base + "/api/health")).ok) break; } catch { /* not up */ } await new Promise((r) => setTimeout(r, 200)); }
  browser = await chromium.launch({ executablePath: findBrowser(), args: ["--no-sandbox"] });
  const ctx = await browser.newContext({ viewport: { width: 1300, height: 1000 } });
  await ctx.addInitScript(() => localStorage.setItem("hipparchus.mode", "explore"));
  await ctx.route("**/*", (r) => (r.request().url().startsWith(base) ? r.continue() : r.abort()));
  const page = await ctx.newPage();
  await page.goto(`${base}/?ra=269.4463&dec=4.7667&detector=SPHEREx-D6&autorun=1`);
  await page.getByTestId("open-series").waitFor({ timeout: 120000 });
  await page.getByTestId("open-series").click();
  await page.getByTestId("epoch-section").waitFor();
  // Switch on each catalogue overlay and save its screenshot.
  for (const [id, mark, file] of [["show-gaia", "gaia-overlay", "ui_gaia_overlay.png"], ["show-catwise", "wise-overlay", "ui_catwise_overlay.png"]]) {
    await page.getByTestId(id).check(); await page.waitForTimeout(15000);
    console.log(id, "marks:", await page.locator(".gaia-mark, .wise-mark").count());
    await page.getByTestId("epoch-section").screenshot({ path: "../docs/img/" + file });
    await page.getByTestId(id).uncheck();
  }
} finally { await browser?.close(); srv.kill("SIGTERM"); }

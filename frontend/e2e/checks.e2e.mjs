// Browser test of the "Why not? Every check for this target" picture, OFFLINE on the SYNTHETIC dataset (generated pixels, never data).
// The rows are served by the real backend (GET /analysis/{id}/checks); here we check what the page shows, its layout at 390 px and its colour contrast.
//   npm run build && node --test e2e/checks.e2e.mjs
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, overflowMessage, overflowProbe, required, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();
// The query of the stored preset star, as it appears in the page address.
const PRESET = "ra=76.956&dec=30.401&detector=SPHEREx-D1";
// The ids of the eight checks listed for a target.
const IDS = ["quality", "wavelength", "pairs", "null", "significance", "floors", "control", "stability"];

describe("The per-target checklist on the SYNTHETIC offline dataset", { skip: required ? false : (missing ?? false) }, () => {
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

  // Open the preset result at the given size and theme.
  const analyse = async (viewport, theme = "dark") => {
    const page = await suite.newPage(viewport);
    await page.addInitScript(() => localStorage.setItem("hipparchus.mode", "science")  /* the checklist is open in the science view (open={science} in App.tsx); the test asserts exactly that */);
    await page.emulateMedia({ colorScheme: theme });
    await page.goto(`${base}/?${PRESET}&autorun=0`);
    await page.evaluate((th) => { document.documentElement.dataset.theme = th; }, theme);
    await page.getByRole("button", { name: "2. Analyze epochs" }).click();
    await page.getByTestId("target-checks").waitFor({ timeout: 60000 });
    return page;
  };

  test("every check is a row with a state word, an evidence value and a reason, and the summary line counts them", async () => {
    const page = await analyse({ width: 1300, height: 1000 });
    const panel = page.getByTestId("target-checks");
    assert.equal(await panel.evaluate((d) => d.open), true, "open in the science view");
    for (const id of IDS) {
      const row = page.getByTestId(`check-${id}`);
      assert.equal(await row.count(), 1, id);
      const t = await row.innerText();
      assert.match(t, /PASSED|REFUSED|PARTLY|NOT AVAILABLE/, id);
      assert.ok((await row.locator(".check-value").innerText()).trim().length > 3, `${id}: an evidence value`);
      assert.ok((await row.locator(".check-why").innerText()).trim().length > 10, `${id}: a reason`);
      assert.match(await row.getAttribute("aria-label"), /^(PASSED|REFUSED|PARTLY|NOT AVAILABLE): /);
    }
    assert.match(await panel.locator("summary").innerText(), /\d+ passed · \d+ partly · \d+ refused · \d+ not available/);
    assert.match(await page.getByTestId("checks-headline").innerText(), /\S{5,}/);
    assert.match(await panel.innerText(), /EXPERIMENTAL/);
    await page.close();
  });

  test("at 390 px the picture does not overflow, and every text in it has contrast of at least 4.5 in both themes", async () => {
    for (const theme of ["dark", "light"]) {
      const page = await analyse({ width: 390, height: 900 }, theme);
      const o = await page.evaluate(overflowProbe);
      assert.ok(o.over <= 1, overflowMessage(o, `the checklist at 390 px (${theme})`));
      const rows = await page.evaluate(() => {
        const parse = (c) => c.match(/[\d.]+/g).map(Number);
        const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
        const lum = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
        // The first opaque background above the element decides what the text sits on.
        const bgOf = (el) => { for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > 0.99) return c.slice(0, 3); } return [255, 255, 255]; };
        const out = [];
        for (const el of document.querySelectorAll("[data-testid=target-checks] summary, [data-testid=target-checks] .hint, [data-testid=target-checks] .check-head b, [data-testid=target-checks] .check-value, [data-testid=target-checks] .check-why, [data-testid=target-checks] .chip, [data-testid=target-checks] .check-mark")) {
          if (!el.textContent.trim()) continue;
          const fg = parse(getComputedStyle(el).color), bg = bgOf(el);
          const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x);
          out.push({ text: el.textContent.trim().slice(0, 28), ratio: (a + 0.05) / (b + 0.05) });
        }
        return out;
      });
      assert.ok(rows.length >= 20, `texts measured: ${rows.length}`);
      for (const r of rows) assert.ok(r.ratio >= 4.5, `${theme} theme: "${r.text}" has contrast ${r.ratio.toFixed(2)}, AA needs 4.5`);
      await page.close();
    }
  });

  test("the summary is a native disclosure that works from the keyboard", async () => {
    const page = await analyse({ width: 390, height: 900 });
    const panel = page.getByTestId("target-checks");
    await panel.locator("summary").focus();
    await page.keyboard.press("Enter");
    assert.equal(await panel.evaluate((d) => d.open), false);
    await page.keyboard.press("Enter");
    assert.equal(await panel.evaluate((d) => d.open), true);
    await page.close();
  });
});

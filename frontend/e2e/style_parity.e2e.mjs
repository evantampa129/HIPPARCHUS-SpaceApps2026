// Visual parity of the app and Judge Mode: screenshots at 1300 px and 390 px, dark and light, saved to a temporary directory, with two checks on each:
// nothing overflows sideways, and every piece of visible text reaches WCAG AA (4.5:1, 3:1 for large text) against its resolved background.
// OFFLINE: the app runs on the SYNTHETIC dataset under the e2e guard; Judge Mode (docs/index.html) is served by a local static server.
// Backgrounds that are images or gradients cannot be resolved by a DOM audit; such elements are reported in the run output and not counted as passes.
//   npm run build && node --test e2e/style_parity.e2e.mjs      (HIPPARCHUS_SHOTS=0 skips writing the screenshots)
import { createRequire } from "node:module";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { readFileSync, existsSync, mkdtempSync } from "node:fs";
import { extname, join } from "node:path";
import { after, before, describe, test } from "node:test";
import { makeSyntheticDataset, missingPrerequisite, required, root, startSuite } from "./harness.mjs";

// The reason the suite cannot run here (null when it can).
const missing = missingPrerequisite();
// The generated offline dataset this suite serves (no real data, no network).
const demoDir = missing ? null : makeSyntheticDataset();
// Where the screenshots are written.
const out = mkdtempSync(join(tmpdir(), "hipparchus-style-"));
// Set HIPPARCHUS_SHOTS=0 to skip writing screenshots.
const shots = process.env.HIPPARCHUS_SHOTS !== "0";
// The two window sizes checked.
const SIZES = { "320": { width: 320, height: 568 }, "1366": { width: 1366, height: 768 }, "1300": { width: 1300, height: 900 }, "390": { width: 390, height: 844 } };
// Content types for the local static server that serves Judge Mode.
const MIME = { ".html": "text/html", ".png": "image/png", ".woff": "font/woff", ".css": "text/css", ".json": "application/json", ".vtt": "text/vtt" };

// Runs in the page: horizontal overflow and the contrast of every visible text element.
const auditInPage = () => {
  // Read a CSS colour as red, green, blue and alpha.
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p[3] ?? 1 }; };
  // Linear value of one colour channel.
  const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  // Relative luminance of a colour.
  const lum = (c) => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  // Blend a colour with alpha over a background.
  const over = (top, bot) => ({ r: top.r * top.a + bot.r * (1 - top.a), g: top.g * top.a + bot.g * (1 - top.a), b: top.b * top.a + bot.b * (1 - top.a), a: 1 });
  // The background colour behind an element, resolved through its parents.
  const bgOf = (el) => {
    const stack = [];
    for (let e = el; e; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.backgroundImage !== "none") return null;                                   // gradient or image: cannot be resolved here
      const c = parse(s.backgroundColor);
      if (c && c.a > 0) { stack.push(c); if (c.a === 1) break; }
    }
    let base = { r: 255, g: 255, b: 255, a: 1 };
    const root = parse(getComputedStyle(document.documentElement).backgroundColor);
    if (root && root.a > 0) base = root;
    const bodyBg = parse(getComputedStyle(document.body).backgroundColor);
    if (bodyBg && bodyBg.a > 0) base = over(bodyBg, base);
    for (const c of stack.reverse()) base = over(c, base);
    return base;
  };
  const failures = [], unresolved = [];
  let checked = 0;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!el || seen.has(el) || !n.textContent.trim()) continue;
    if (["SCRIPT", "STYLE", "NOSCRIPT", "OPTION"].includes(el.tagName)) continue;
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (r.width === 0 || r.height === 0 || s.visibility === "hidden" || s.display === "none" || Number(s.opacity) === 0) continue;
    seen.add(el);
    const bg = bgOf(el);
    if (!bg) { unresolved.push(el.tagName.toLowerCase() + ":" + n.textContent.trim().slice(0, 24)); continue; }
    const fg = parse(s.color); if (!fg) continue;
    const f = over(fg, bg);
    const [a, b] = [lum(f), lum(bg)].sort((x, y) => y - x);
    const ratio = (a + 0.05) / (b + 0.05);
    const px = parseFloat(s.fontSize), bold = Number(s.fontWeight) >= 700;
    const need = px >= 24 || (px >= 18.66 && bold) ? 3 : 4.5;
    checked++;
    if (ratio < need) failures.push(`${el.tagName.toLowerCase()} "${n.textContent.trim().slice(0, 30)}" ${ratio.toFixed(2)} < ${need}`);
  }
  const de = document.documentElement;
  return { overflow: de.scrollWidth - de.clientWidth, failures, unresolved, checked };
};

describe("Style parity of the app and Judge Mode", { skip: required ? false : (missing ?? false) }, () => {
  let suite, base, site, siteBase;
  // Start the guarded offline backend and browser.
  before(async () => {
    if (missing) throw new Error(`prerequisites are missing: ${missing}`);
    suite = await startSuite({ probePath: "/api/evidence/demo", cacheDir: join(demoDir, "cache"), synthetic: true,
      env: { HIPPARCHUS_RUNTIME_MANIFEST_DIR: join(demoDir, "manifests"), HIPPARCHUS_DEMO_DIR: demoDir } });
    ({ base } = suite);
    site = createServer((req, res) => {
      const p = join(root, "docs", decodeURIComponent(new URL(req.url, "http://x").pathname === "/" ? "/index.html" : new URL(req.url, "http://x").pathname));
      if (!p.startsWith(join(root, "docs")) || !existsSync(p)) { res.writeHead(404).end(); return; }
      res.writeHead(200, { "content-type": MIME[extname(p)] ?? "application/octet-stream" }).end(readFileSync(p));
    });
    await new Promise((r) => site.listen(0, "127.0.0.1", r));
    siteBase = `http://127.0.0.1:${site.address().port}`;
  });
  // Stop them; stop() fails the suite on any outbound attempt or cache change.
  after(async () => { await suite?.stop(); site?.close(); });

  // The app starts in the dark default and React applies the stored theme after the first paint; body, cards, inputs and buttons then fade over .2 s
  // (src/styles.css). A snapshot taken inside that fade measures colours between the two themes (it gave 2.88:1 on header text in light). So the audit
  // waits for the FINAL state: the theme attribute is set, and no transition or animation is still running. The CSS is not changed: the page is
  // measured as a visitor sees it once it has settled.
  const settle = async (page, scheme) => {
    if (scheme) await page.waitForFunction((t) => document.documentElement.dataset.theme === t, scheme);
    await page.evaluate(async () => {
      for (let i = 0; i < 20; i++) {
        await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
        const running = document.getAnimations().filter((a) => a.playState === "running" && Number.isFinite(a.effect?.getComputedTiming().endTime ?? Infinity));
        if (!running.length) return;
        await Promise.all(running.map((a) => a.finished.catch(() => undefined)));
      }
    });
  };

  // Open the app or Judge Mode at a size and colour scheme.
  const open = async (which, size, scheme) => {
    const ctx = await suite.browser.newContext({ viewport: SIZES[size], colorScheme: scheme, serviceWorkers: "block" });
    await ctx.addInitScript((s) => { try { localStorage.setItem("hipparchus.theme", s); localStorage.setItem("hipparchus.firstRun", "seen"); } catch { /* none */ } }, scheme);
    await ctx.route("**/*", (route) => {
      const u = route.request().url();
      if (u.startsWith(base) || u.startsWith(siteBase) || u.startsWith("data:") || u.startsWith("blob:")) return route.continue();
      suite.external.push(u); return route.abort();
    });
    const page = await ctx.newPage();
    if (which === "app") {
      await page.goto(`${base}/?ra=76.956&dec=30.401&detector=SPHEREx-D1&autorun=0`);
      await page.getByTestId("topbar").waitFor();   // RULE CHANGE (owner): the explorer tabs are in Tools only, so "ready" is the top bar
      await page.getByTestId("motion-frame").waitFor();   // RULE CHANGE (first screen): the long film is the first picture; it loads after the page, so measure after it
    } else {
      await page.goto(`${siteBase}/index.html`);
      await page.waitForLoadState("load");
    }
    await page.evaluate(() => document.fonts.ready);
    await settle(page, which === "app" ? scheme : null);
    return { page, ctx };
  };

  for (const which of ["app", "judge"]) for (const size of ["390", "1366"]) for (const scheme of ["dark", "light"]) {
    test(`axe: ${which} ${size} ${scheme}`, async () => {
      const { page, ctx } = await open(which, size, scheme);
      await page.addScriptTag({path: createRequire(import.meta.url).resolve("axe-core/axe.min.js")});
      const issues = await page.evaluate(async () => (await window.axe.run()).violations
        .filter(v => ["serious", "critical"].includes(v.impact))
        .map(v => [v.id, v.nodes.map(n => n.target)]));
      await ctx.close();
      assert.deepEqual(issues, []);
    });
  }
  test("Judge Mode keeps the mark and readable text at 320px", async () => {
    const { page, ctx } = await open("judge", "320", "light");
    assert.ok((await page.locator(".brand .mk img").boundingBox()).width >= 40);
    assert.deepEqual(await page.evaluate(() => Array.from(document.querySelectorAll("body *"))
      .filter(el => el.offsetWidth && [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())
        && parseFloat(getComputedStyle(el).fontSize) < 12).map(el => el.outerHTML.slice(0,70))), []);
    await ctx.close();
  });

  // One check per page, size and colour scheme.
  for (const which of ["app", "judge"]) for (const size of ["1300", "390"]) for (const scheme of ["dark", "light"]) {
    test(`${which} at ${size} px, ${scheme}: no sideways overflow, text reaches AA, screenshot saved`, async () => {
      const { page, ctx } = await open(which, size, scheme);
      const a = await page.evaluate(auditInPage);
      if (shots) await page.screenshot({ path: join(out, `style_${which}_${size}_${scheme}.png`), fullPage: false });
      console.log(`  ${which} ${size} ${scheme}: ${a.checked} text elements checked, ${a.unresolved.length} on image/gradient backgrounds not resolved`);
      await ctx.close();
      assert.ok(a.overflow <= 1, `horizontal overflow of ${a.overflow}px`);
      assert.deepEqual(a.failures.slice(0, 8), [], "below WCAG AA");
      assert.ok(a.checked > 20, "the audit saw almost no text");
    });
  }

  // The hero's text sits over gradients and an SVG, which the DOM audit cannot resolve. So it is measured on PIXELS: the text is made transparent, the page is
  // screenshotted, and under every text box the BRIGHTEST background pixel is taken (the worst case for light text) against the text colour.
  for (const which of ["app", "judge"]) for (const size of ["1300", "390"]) for (const scheme of ["dark", "light"]) {
    test(`hero text on pixels: ${which} at ${size} px, ${scheme}: every text box reaches AA at its brightest background pixel`, async () => {
      const { page, ctx } = await open(which, size, scheme);
      // RULE CHANGE (first screen): the picture's size follows the window's height, so a full-page shot, which stretches the window, moved the text away from
      // the boxes measured before it. The window is made as tall as the page FIRST; then boxes and picture come from one layout. The limits are the same.
      const viewport = page.viewportSize();
      await page.setViewportSize({ width: viewport.width, height: await page.evaluate(() => document.documentElement.scrollHeight) });
      await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
      // One box per LINE of text (the rectangles of the text itself, not of its block, which can be wider than the words).
      // RULE CHANGE (owner, home redesign): the app's home has no hero artwork any more, so its own front text (the film's heading and words, the question above the cards) is measured.
      const front = which === "app" ? ".sky-player h1, .sky-words p, .answers-head h2, .answers-head p" : ".hero h1, .hero h2, .hero p, .hero button";
      if (which === "app") await page.getByTestId("sky-words").waitFor();
      const boxes = await page.evaluate((front) => [...document.querySelectorAll(front)].filter((e) => !e.closest(".brand") && e.getBoundingClientRect().width > 0).flatMap((e) => {
        const cs = getComputedStyle(e), rg = document.createRange(); rg.selectNodeContents(e);
        return [...rg.getClientRects()].filter((r) => r.width > 2 && r.height > 2).map((r) => ({ name: `${e.tagName.toLowerCase()}.${e.className || "-"}: ${e.textContent.trim().slice(0, 24)}`, x: r.x, y: r.y, w: r.width, h: r.height,
          color: cs.color, px: parseFloat(cs.fontSize), bold: Number(cs.fontWeight) >= 700 }));
      }), front);
      assert.ok(boxes.length >= 5, "the hero has no text");
      await page.addStyleTag({ content: ".hero, .hero *, .sky-player h1, .sky-words, .sky-words *, .answers-head, .answers-head * { color: transparent !important; text-shadow: none !important; transition: none !important; animation: none !important; }" });
      await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
      const png = (await page.screenshot()).toString("base64");
      const res = await page.evaluate(async ({ png, boxes }) => {
        const img = new Image(); img.src = "data:image/png;base64," + png; await img.decode();
        const cv = document.createElement("canvas"); cv.width = img.width; cv.height = img.height;
        const g = cv.getContext("2d"); g.drawImage(img, 0, 0);
        const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
        const L = (r, gg, b) => 0.2126 * lin(r) + 0.7152 * lin(gg) + 0.0722 * lin(b);
        return boxes.map((b) => {
          const x = Math.max(0, Math.floor(b.x)), y = Math.max(0, Math.floor(b.y)), w = Math.min(img.width - x, Math.ceil(b.w)), h = Math.min(img.height - y, Math.ceil(b.h));
          const d = g.getImageData(x, y, w, h).data; let max = 0;
          for (let i = 0; i < d.length; i += 4) max = Math.max(max, L(d[i], d[i + 1], d[i + 2]));
          const c = b.color.match(/[\d.]+/g).map(Number), f = L(c[0], c[1], c[2]);
          const ratio = (Math.max(f, max) + 0.05) / (Math.min(f, max) + 0.05);
          return { name: `${b.name} [text L=${f.toFixed(2)} bg max L=${max.toFixed(2)} box ${Math.round(b.x)},${Math.round(b.y)} ${Math.round(b.w)}x${Math.round(b.h)} rgb=${b.color}]`, ratio, need: b.px >= 24 || (b.px >= 18.66 && b.bold) ? 3 : 4.5 };
        });
      }, { png, boxes });
      await ctx.close();
      const bad = res.filter((r) => r.ratio < r.need).map((r) => `${r.name} ${r.ratio.toFixed(2)} < ${r.need}`);
      console.log(`  hero ${which} ${size} ${scheme}: ${res.length} text boxes, lowest ${Math.min(...res.map((r) => r.ratio)).toFixed(2)}:1`);
      assert.deepEqual(bad, [], "hero text below WCAG AA over the artwork");
    });
  }

  // The theme must be right at the FIRST paint: with the app's scripts blocked, only index.html's inline script has run, and the page already has the chosen theme
  // and its colours (no dark page that fades to light once React starts).
  for (const [label, stored, scheme, want] of [["saved light", "light", "dark", "light"], ["saved dark", "dark", "light", "dark"], ["no choice, system light", null, "light", "light"], ["no choice, system dark", null, "dark", "dark"]]) {
    test(`first paint already has the chosen theme: ${label}`, async () => {
      const ctx = await suite.browser.newContext({ viewport: SIZES["1300"], colorScheme: scheme, serviceWorkers: "block" });
      if (stored) await ctx.addInitScript((s) => localStorage.setItem("hipparchus.theme", s), stored);
      await ctx.route("**/*", (route) => {
        const r = route.request(), u = r.url();
        if (!u.startsWith(base)) return route.abort();
        if (r.resourceType() === "script" && !u.endsWith("/")) return route.abort();   // the app bundle never runs
        return route.continue();
      });
      const page = await ctx.newPage();
      await page.goto(`${base}/`, { waitUntil: "load" });
      const got = await page.evaluate(() => ({ theme: document.documentElement.dataset.theme, bg: getComputedStyle(document.body).backgroundColor, mounted: !!document.querySelector("#root > *"),
        transitions: document.getAnimations().length }));
      await ctx.close();
      assert.equal(got.mounted, false, "the app ran; this check needs the page before React");
      assert.equal(got.theme, want);
      assert.equal(got.transitions, 0, "something is still fading at first paint");
      const rgb = got.bg.match(/\d+/g).map(Number);
      const light = rgb[0] > 128;
      assert.equal(light, want === "light", `body background ${got.bg} does not match the ${want} theme`);
    });
  }

  test("both pages set the title in the bundled geometric sans (Jost) and load nothing from outside", async () => {
    const { page: a, ctx: c1 } = await open("app", "1300", "dark");
    const { page: j, ctx: c2 } = await open("judge", "1300", "dark");
    const fam = async (p) => p.evaluate(() => getComputedStyle(document.querySelector("h1")).fontFamily);
    assert.match(await fam(a), /Jost/);
    assert.match(await fam(j), /Jost/);
    for (const p of [a, j]) assert.ok(await p.evaluate(() => [...document.fonts].some((f) => f.family.replace(/"/g, "") === "Jost" && f.status === "loaded")), "Jost did not load");
    await c1.close(); await c2.close();
    assert.deepEqual(suite.external, [], "an external request was attempted");
  });
});

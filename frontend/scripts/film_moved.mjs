// Written by an AI coding assistant (Anthropic Claude).
// The screens of the running app used by the 30-second film and its seven slides. The film itself is video/remotion (./scripts/build.sh moved).
//   start the app (python -m uvicorn hipparchus.serve:app --port 8137), then: node scripts/film_moved.mjs http://127.0.0.1:8137
import { mkdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { chromium } from "playwright-core";

const base = process.argv[2] ?? "http://127.0.0.1:8137";
const root = resolve(import.meta.dirname, "../..");
const shots = join(root, "presentation/screens");
const filmDir = join(root, "video/remotion/public/moved");
mkdirSync(shots, { recursive: true });
mkdirSync(filmDir, { recursive: true });

const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "/usr/bin/google-chrome", args: ["--no-sandbox"] });
const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5, colorScheme: "dark", reducedMotion: "reduce" });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const id = (t) => page.getByTestId(t);
const loaded = () => page.waitForFunction(() => [...document.images].every((i) => i.complete || i.loading === "lazy" || i.getBoundingClientRect().top > innerHeight));
// A part of the page for a slide, from the top of `from` to the bottom of `to`.
const slideShot = async (file, from, to = from) => {
  await loaded();
  await page.waitForTimeout(300);
  const a = await id(from).boundingBox(), b = await id(to).boundingBox(), scroll = await page.evaluate(() => window.scrollY);
  await page.screenshot({ path: join(shots, `${file}.png`), fullPage: true, clip: { x: a.x - 12, y: a.y + scroll - 2, width: a.width + 24, height: b.y + b.height - a.y + 14 } });
};

// the first screen, for the film
await page.goto(base + "/?autorun=0");
await id("motion-frame").waitFor();
if ((await id("motion-play").innerText()) === "Pause") await id("motion-play").click();
await loaded();
await page.waitForTimeout(500);
await id("sky-player").screenshot({ path: join(filmDir, "app.png") });

const journey = async (i) => {
  await page.goto(base + "/?autorun=0");
  await page.evaluate((n) => localStorage.setItem("hipparchus.journey", JSON.stringify({ screen: "guess", i: n, answers: [] })), i);
  await page.goto("about:blank");
  await page.goto(base + "/?autorun=0#false-discovery");
  await id("answer-changed").waitFor();
};
await journey(0);
await slideShot("moved_2_guess", "fooled");
await id("answer-changed").click();
await id("badge-distrust").waitFor();
await slideShot("moved_3_why", "fooled");

await page.goto(base + "/?autorun=0#found");
await id("found-failed").waitFor();
await id("found-failed").scrollIntoViewIfNeeded();
await slideShot("moved_6_failed", "found-pairs", "found-failed");

await journey(0);
for (let i = 0; i < 4; i++) { await id("answer-no_change").click(); await id("journey-verdict").waitFor(); await id("fooled-next").click(); }
for (let i = 0; i < 3 && !(await id("journey-class").count()); i++) await id("fooled-next").click();
await id("journey-class").waitFor();
await slideShot("moved_5_help", "fooled");
await browser.close();
if (errors.length) throw new Error(errors.join("; "));
console.log("slide screens written to", shots);

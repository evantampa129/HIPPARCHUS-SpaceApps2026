// Written by an AI coding assistant (Anthropic Claude).
// The 30-second film "something moved" and the pictures for its slides, taken from the running app: every frame is a real screen, with one caption line under it.
//   start the app (python -m uvicorn hipparchus.serve:app --port 8137), then: node scripts/film_moved.mjs http://127.0.0.1:8137
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { chromium } from "playwright-core";

const base = process.argv[2] ?? "http://127.0.0.1:8137";
const root = resolve(import.meta.dirname, "../..");
const shots = join(root, "presentation/screens");
const out = join(root, "video/hipparchus_moved_30s.mp4");
const tmp = mkdtempSync(join(tmpdir(), "moved-"));
mkdirSync(shots, { recursive: true });

const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "/usr/bin/google-chrome", args: ["--no-sandbox"] });
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, colorScheme: "dark" });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const id = (name) => page.getByTestId(name);
const loaded = () => page.waitForFunction(() => [...document.images].every((i) => i.complete || i.loading === "lazy" || i.getBoundingClientRect().top > innerHeight));
// The film gets the whole screen; the slide gets the same screen, or the part of it between `from` and `to`, so that it can be read.
const still = async (name, from, to = from) => {
  await loaded();
  await page.waitForTimeout(400);
  const slide = join(shots, `${name}.png`), whole = join(tmp, `${name}.png`);
  await page.screenshot({ path: whole });
  if (!from) { writeFileSync(slide, await page.screenshot()); return whole; }
  const a = await id(from).boundingBox(), b = await id(to).boundingBox(), scroll = await page.evaluate(() => window.scrollY);
  await page.screenshot({ path: slide, fullPage: true, clip: { x: a.x - 12, y: a.y + scroll - 2, width: a.width + 24, height: b.y + b.height - a.y + 14 } });
  return whole;
};

const segments = [];                                             // [caption, [[picture, seconds], ...]]
await page.goto(base + "/?autorun=0");
await id("motion-frame").waitFor();
await loaded();
const moving = [];
for (let i = 0; i < 40; i++) {                                   // 8 seconds of the film as it plays
  const file = join(tmp, `m${i}.png`);
  const t = Date.now();
  await page.screenshot({ path: file });
  await page.waitForTimeout(Math.max(0, 200 - (Date.now() - t)));
  moving.push([file, 0.2]);
}
segments.push(["This dot moved: Barnard's Star, 1950 to 2026.", moving]);
await id("motion-play").click();
await id("motion-first-last").click();
await page.evaluate(() => window.scrollTo(0, 0));
await still("moved_1_first_screen");

await id("fooled-open").click();
await id("fooled-next").waitFor();
await id("fooled-next").click();
await id("answer-changed").waitFor();
segments.push(["Is it real? You decide first.", [[await still("moved_2_guess", "fooled"), 5]]]);
let refused = null;
for (let i = 0; i < 4 && !refused; i++) {
  await id("answer-changed").click();
  await id("journey-verdict").waitFor();
  if (await id("badge-distrust").count()) refused = await still("moved_3_why", "fooled");
  else { await id("fooled-next").click(); await id("answer-changed").waitFor(); }
}
if (!refused) throw new Error("no refused pair found in the journey");
segments.push(["We first check whether two pictures can be compared at all.", [[refused, 7]]]);

await page.goto(base + "/?autorun=0#found");
await id("found-motion").waitFor();
segments.push(["One result: our speed for Barnard's Star agrees with ESA's Gaia.", [[await still("moved_4_found", "found-motion"), 6]]]);
await id("found-failed").scrollIntoViewIfNeeded();
await still("moved_6_failed", "found-pairs", "found-failed");

await page.evaluate(() => localStorage.removeItem("hipparchus.journey"));                // the journey starts again from its first screen
await page.goto("about:blank");
await page.goto(base + "/?autorun=0#false-discovery");
await id("fooled-next").waitFor();
await id("fooled-next").click();
for (let i = 0; i < 4; i++) {
  await id("answer-no_change").click();
  await id("journey-verdict").waitFor();
  await id("fooled-next").click();
}
for (let i = 0; i < 3 && !(await id("journey-class").count()); i++) await id("fooled-next").click();
await id("journey-class").waitFor();
segments.push(["For students aged 15 to 18, teachers and amateur astronomers.", [[await still("moved_5_help", "fooled"), 4]]]);
await browser.close();
if (errors.length) throw new Error(errors.join("; "));

const fontfile = execFileSync("fc-match", ["-f", "%{file}", "DejaVu Sans:bold"]).toString();
const parts = segments.map(([caption, frames], n) => {
  const list = join(tmp, `s${n}.txt`), words = join(tmp, `c${n}.txt`), part = join(tmp, `p${n}.mp4`);
  writeFileSync(list, frames.map(([f, s]) => `file '${f}'\nduration ${s}`).join("\n") + `\nfile '${frames.at(-1)[0]}'\n`);
  writeFileSync(words, caption);
  const seconds = frames.reduce((a, [, s]) => a + s, 0);
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", list, "-vf",
    `fps=25,scale=1280:800,pad=1280:880:0:0:0x000000,drawtext=fontfile=${fontfile}:textfile=${words}:expansion=none:fontcolor=white:fontsize=34:x=(w-text_w)/2:y=822,format=yuv420p`,
    "-t", String(seconds), "-c:v", "libx264", "-crf", "23", part]);
  return part;
});
const all = join(tmp, "all.txt");
writeFileSync(all, parts.map((p) => `file '${p}'`).join("\n"));
execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", all, "-c", "copy", "-movflags", "+faststart", out]);
rmSync(tmp, { recursive: true, force: true });
console.log(out, segments.reduce((a, [, f]) => a + f.reduce((b, [, s]) => b + s, 0), 0), "seconds");

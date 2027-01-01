// Records the REAL HIPPARCHUS app (the local build of the deployed commit) in headless Chromium and writes the time of every step,
// so the composition can cut the waiting out. Stored presets only: real cutouts from the local cache, no archive access.
//
//   (in frontend/)  npm run build
//   (in video/remotion/)  HIPPARCHUS_SHOTS_CACHE=../../data/cache node scripts/record_app.mjs
//
// The backend runs through the same guarded harness as the e2e suites (HIPPARCHUS_PUBLIC=1, every outbound connection refused, nothing downloaded).
// Output: public/rec/app.mp4 (1920x1080, 30 fps) + public/rec/marks.json (seconds from the first frame).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const root = path.resolve(import.meta.dirname, "..", "..", "..");
const { startSuite } = await import(pathToFileURL(path.join(root, "frontend", "e2e", "harness.mjs")).href);
const cache = path.resolve(process.env.HIPPARCHUS_SHOTS_CACHE ?? path.join(root, "data", "cache"));   // absolute: the backend runs from backend/
const out = path.resolve(import.meta.dirname, "..", "public", "rec");
const raw = path.join(out, "raw");
fs.rmSync(raw, { recursive: true, force: true });
fs.mkdirSync(raw, { recursive: true });

const suite = await startSuite({ probePath: "/api/health", cacheDir: cache, env: { HIPPARCHUS_PUBLIC: "1" } });
const ctx = await suite.browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5, serviceWorkers: "block", colorScheme: "dark" });
await ctx.addInitScript(() => { try { localStorage.setItem("hipparchus.mode", "explore"); localStorage.setItem("hipparchus.firstrun.closed", "1"); localStorage.setItem("hipparchus.hints.seen", "1"); localStorage.setItem("hipparchus.theme", "dark"); } catch { /* blocked */ } });
await ctx.route("**/*", (route) => { const u = route.request().url(); if (u.startsWith(suite.base) || u.startsWith("data:") || u.startsWith("blob:")) return route.continue(); return route.abort(); });
const pg = await ctx.newPage();
const cdp = await ctx.newCDPSession(pg);
const frames = [];
cdp.on("Page.screencastFrame", async (f) => {
  const name = `f${String(frames.length).padStart(5, "0")}.jpg`;
  fs.writeFileSync(path.join(raw, name), Buffer.from(f.data, "base64"));
  frames.push({ name, ts: f.metadata.timestamp });
  await cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
});
await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
const t0 = Date.now();
const marks = {};
const mark = (k) => { marks[k] = (Date.now() - t0) / 1000; console.log(k, marks[k]); };
const wait = (s) => pg.waitForTimeout(s * 1000);

try {
  await pg.goto(`${suite.base}/?autorun=0`);
  await pg.getByTestId("home-cases").waitFor({ timeout: 60000 });
  await wait(1.5);
  mark("home");
  await wait(3);
  mark("home_hold");
  await pg.getByTestId("case-rw_aur").getByRole("button").hover();
  await wait(0.8);
  await pg.getByTestId("case-rw_aur").getByRole("button").click();
  mark("rw_click");
  await pg.getByTestId("result-view").waitFor({ timeout: 120000 });
  await pg.getByTestId("stage").waitFor({ timeout: 90000 }).catch(async (e) => { console.log("no stage; ids:", await pg.evaluate(() => [...document.querySelectorAll("[data-testid]")].map((x) => x.dataset.testid).join(" "))); throw e; });
  await pg.evaluate(() => window.scrollTo(0, 0));   // the card click leaves the page scrolled: show the result from its headline
  await wait(1.5);
  mark("rw_result");
  await wait(2);
  await pg.getByTestId("stage-mode-opacity").click();
  await wait(2);
  await pg.getByTestId("stage-mode-difference").click();
  await wait(2.5);
  mark("rw_modes");
  // Current UI: the trust map is under Tools (top right), not behind Show details (checked in a real browser, 2026-12-16).
  await pg.getByTestId("mode-science").click();
  await pg.getByTestId("trust-map-svg").waitFor({ timeout: 120000 });
  await pg.getByTestId("trust-map").evaluate((e) => e.scrollIntoView({ behavior: "smooth", block: "start" }));
  await wait(2);
  mark("trust_map");
  await wait(3.5);
  mark("trust_map_end");
  await pg.getByTestId("mode-explore").click();
  await pg.goto(`${suite.base}/?autorun=0`);
  await pg.getByTestId("home-cases").waitFor({ timeout: 60000 });
  await wait(1);
  await pg.getByTestId("case-barnard").getByRole("button").click();
  mark("barnard_click");
  await pg.getByTestId("stage-empty").waitFor({ timeout: 120000 });
  await pg.evaluate(() => window.scrollTo(0, 0));
  await wait(1.5);
  mark("barnard_refusal");
  await wait(3.5);
  mark("end");
} finally {
  await cdp.send("Page.stopScreencast").catch(() => {});
  await ctx.close();
  await suite.stop();
}
const rawEnd = marks.end;   // seconds since t0, before the shift below
const first = frames[0].ts;
const shift = first * 1000 - t0;
for (const k of Object.keys(marks)) marks[k] = +(marks[k] - shift / 1000).toFixed(3);
let list = "";   // the last frame is held until the end mark (the page is static at the end)
frames.forEach((f, i) => { const next = i + 1 < frames.length ? frames[i + 1].ts : f.ts + Math.max(0.5, rawEnd - (f.ts * 1000 - t0) / 1000); list += `file '${f.name}'\nduration ${(next - f.ts).toFixed(4)}\n`; });
list += `file '${frames[frames.length - 1].name}'\n`;
fs.writeFileSync(path.join(raw, "list.txt"), list);
execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", path.join(raw, "list.txt"),
  "-vf", "fps=30,scale=1920:1080:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-movflags", "+faststart", path.join(out, "app.mp4")]);
fs.writeFileSync(path.join(out, "marks.json"), JSON.stringify(marks, null, 2) + "\n");
fs.rmSync(raw, { recursive: true, force: true });
console.log(frames.length, "frames ->", path.join(out, "app.mp4"));

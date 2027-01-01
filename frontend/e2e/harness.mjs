// Shared harness of the browser (E2E) suites. Fail closed: a suite cannot start its backend without HIPPARCHUS_OFFLINE=1 and a Python-level
// outbound guard (backend/tests/e2e_guard/sitecustomize.py), and its browser aborts every request that is not to its own local server.
// Nothing here downloads anything. stop() fails the suite if the backend attempted any outbound connection or data/cache changed.
//   HIPPARCHUS_PYTHON   interpreter for the backend (default backend/.venv/bin/python)
//   HIPPARCHUS_CHROME   a Chrome/Chromium executable (default: the system, then the Playwright cache)
//   HIPPARCHUS_E2E_REQUIRED=1   a missing prerequisite is a failure, never a skip
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { homedir, tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const SYNTHETIC_SCRIPT = join(root, "backend", "scripts", "synthetic_cutouts.py");
export const required = process.env.HIPPARCHUS_E2E_REQUIRED === "1";
// Folder holding the Python outbound-connection guard.
const GUARD_DIR = join(root, "backend", "tests", "e2e_guard");

// The first Chrome or Chromium executable found, or null.
export function findBrowser() {
  const cands = [process.env.HIPPARCHUS_CHROME, "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser"];
  const cache = join(homedir(), ".cache", "ms-playwright");
  if (existsSync(cache)) for (const d of readdirSync(cache).filter((n) => n.startsWith("chromium-")).sort().reverse()) cands.push(join(cache, d, "chrome-linux64", "chrome"), join(cache, d, "chrome-linux", "chrome"));
  return cands.find((p) => p && existsSync(p)) ?? null;
}

// Ask the system for a free local TCP port.
export const freePort = () => new Promise((res, rej) => {
  const s = createServer();
  s.listen(0, "127.0.0.1", () => { const { port } = s.address(); s.close(() => res(port)); });
  s.on("error", rej);
});

// The Python interpreter used for the backend.
export const pythonPath = () => process.env.HIPPARCHUS_PYTHON || join(root, "backend", ".venv", "bin", "python");

/** The reason a suite cannot run (null when it can). `needs` lists further paths that must exist. */
export function missingPrerequisite(needs = []) {
  if (!existsSync(SYNTHETIC_SCRIPT)) return "backend/scripts/synthetic_cutouts.py is missing";
  if (!findBrowser()) return "no Chrome/Chromium found (set HIPPARCHUS_CHROME; nothing is downloaded)";
  if (!existsSync(join(root, "frontend", "dist", "index.html"))) return "frontend/dist is missing: run `npm run build` first";
  if (!existsSync(pythonPath())) return "backend/.venv is missing (or set HIPPARCHUS_PYTHON)";
  for (const [p, why] of needs) if (!existsSync(p)) return why;
  return null;
}

/**
 * The SYNTHETIC cutout dataset (generated pixels, never real data), built by backend/scripts/synthetic_cutouts.py into a fresh temporary directory.
 * The generator is deterministic (seeded; backend/tests/test_synthetic_cutouts.py compares the output with the committed digests), so every run serves
 * identical files. It reads only stored metadata of the repository and runs under the same guard as the backend. Removed when the process exits.
 */
export function makeSyntheticDataset() {
  const dir = join(mkdtempSync(join(tmpdir(), "hip-synthetic-")), "synthetic_offline");
  process.on("exit", () => rmSync(dirname(dir), { recursive: true, force: true }));
  const env = guardedEnv({ guardLog: join(dirname(dir), "generator-outbound.log") });
  const r = spawnSync(pythonPath(), [SYNTHETIC_SCRIPT, "--out", dir], { env, encoding: "utf8", timeout: 120000, cwd: join(root, "backend") });
  if (r.status !== 0 || !existsSync(join(dir, "DEMO_MANIFEST.json"))) throw new Error(`the synthetic dataset could not be generated: ${(r.stderr || r.stdout || "").slice(-600)}`);
  return dir;
}

/** The environment of a guarded backend: nothing HIPPARCHUS_* is inherited, offline is forced, the outbound guard is on. */
export function guardedEnv({ guardLog, extra = {} }) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith("HIPPARCHUS_") && k !== "NETWORK_GUARD_LOG"));
  env.PYTHONPATH = [GUARD_DIR, process.env.PYTHONPATH].filter(Boolean).join(":");
  return { ...env, ...extra, HIPPARCHUS_OFFLINE: "1", HIPPARCHUS_E2E_NET_GUARD: "1", NETWORK_GUARD_LOG: guardLog };
}

/** Run, with the same environment as the backend, a probe that deliberately connects outside: it must be refused and logged. Throws otherwise. */
export function assertGuardRefuses(env, python = pythonPath()) {
  const probe = [
    "import socket, sys",
    "if 'network_guard' not in sys.modules: print('NO_GUARD'); sys.exit(0)           # never connect without the guard",
    "print('GUARD_MODULE')",
    "for fn in (lambda: socket.create_connection(('192.0.2.1', 80), 1), lambda: socket.getaddrinfo('example.org', 80), lambda: socket.socket().connect(('198.51.100.7', 443))):",
    "    try: fn()",
    "    except OSError as e: print('REFUSED' if type(e).__name__ == 'NetworkBlocked' else 'OTHER:' + type(e).__name__)",
    "    else: print('CONNECTED')",
    "try: socket.create_connection(('127.0.0.1', 9), 1)",
    "except ConnectionRefusedError: print('LOOPBACK_ALLOWED')",
    "except OSError as e: print('LOOPBACK_BLOCKED:' + type(e).__name__)"].join("\n");
  const log = mkdtempSync(join(tmpdir(), "hip-guard-probe-")) + "/probe.log";
  const r = spawnSync(python, ["-c", probe], { env: { ...env, NETWORK_GUARD_LOG: log }, encoding: "utf8", timeout: 30000, cwd: join(root, "backend") });
  const out = (r.stdout || "").trim().split("\n");
  const logged = existsSync(log) ? readFileSync(log, "utf8").trim().split("\n").length : 0;
  rmSync(dirname(log), { recursive: true, force: true });
  if (out.join(",") !== "GUARD_MODULE,REFUSED,REFUSED,REFUSED,LOOPBACK_ALLOWED" || logged !== 3) {
    throw new Error(`the Python outbound guard is not active in the backend interpreter (probe: ${out.join(",")}; logged ${logged}; stderr: ${(r.stderr || "").slice(-300)}); refusing to run the suite`);
  }
}

// A one-line fingerprint of data/cache, to detect any change during a suite.
const cacheState = () => { const d = join(root, "data", "cache"); return existsSync(d) ? readdirSync(d).sort().join("|") : "(absent)"; };

/**
 * Start the guarded backend and an offline browser.
 *   probePath    a path that answers 200 when the backend is up
 *   cacheDir     HIPPARCHUS_CACHE_DIR (the synthetic dataset needs `synthetic: true`, which also sets HIPPARCHUS_SYNTHETIC_CUTOUTS=1)
 *   env          further backend variables (HIPPARCHUS_RUNTIME_MANIFEST_DIR, HIPPARCHUS_DEMO_DIR, ...)
 *   appModule    the ASGI app to serve (default hipparchus.serve:app); appDir is added to the import path (a test host that wraps it)
 * Returns { base, browser, newPage(viewport), external, attempts(), stop() }. `external` lists the URLs the browser refused (not local).
 */
export async function startSuite({ probePath, cacheDir, synthetic = false, env = {}, startTries = 150, appModule = "hipparchus.serve:app", appDir = null }) {
  const { chromium } = await import("playwright-core");
  const python = pythonPath();
  const logDir = mkdtempSync(join(tmpdir(), "hip-e2e-"));
  const guardLog = join(logDir, "outbound.log");
  writeFileSync(guardLog, "");
  const extra = { ...env };
  if (cacheDir) extra.HIPPARCHUS_CACHE_DIR = cacheDir;
  if (synthetic) extra.HIPPARCHUS_SYNTHETIC_CUTOUTS = "1";
  const benv = guardedEnv({ guardLog, extra });
  assertGuardRefuses(benv, python);
  const cacheBefore = cacheState();
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  let stderr = "";
  const server = spawn(python, ["-m", "uvicorn", appModule, ...(appDir ? ["--app-dir", appDir] : []), "--host", "127.0.0.1", "--port", String(port)], { cwd: join(root, "backend"), env: benv, stdio: ["ignore", "ignore", "pipe"] });
  server.stderr.on("data", (d) => { stderr = (stderr + d).slice(-4000); });
  let up = false;
  for (let i = 0; i < startTries && !up; i++) {
    try { up = (await fetch(base + probePath)).ok; } catch { /* not up yet */ }
    if (!up) await new Promise((r) => setTimeout(r, 200));
  }
  if (!up) { server.kill("SIGTERM"); throw new Error(`backend did not start: ${stderr.slice(-800)}`); }
  const browser = await chromium.launch({ executablePath: findBrowser(), args: ["--no-sandbox"] });
  const external = [];
  const contexts = [];
  const isLocal = (u) => u.startsWith(base + "/") || u === base || u.startsWith("data:") || u.startsWith("blob:") || u.startsWith("about:");
  // mode: the Explore/Science choice a new visitor has. The suites written before the redesign test the Science layout (nothing was removed from it), so "science" is
  // their default; a suite of the Explore layout asks for { mode: "explore" }. A choice the page itself stored (a click, then a reload) is never overwritten.
  // folds: "open" opens the two folds of the front door (the star cards, the footer links) as a visitor would, for a suite about what is inside them.
  // RULE CHANGE (owner, one first screen): that content used to be in sight on arrival; design.e2e.mjs holds the first screen itself, with the folds closed.
  const newPage = async (viewport = { width: 1300, height: 1000 }, { mode = "science", folds = "" } = {}) => {
    const ctx = await browser.newContext({ viewport, serviceWorkers: "block" });
    contexts.push(ctx);
    await ctx.addInitScript((m) => { try { if (!window.localStorage.getItem("hipparchus.mode")) window.localStorage.setItem("hipparchus.mode", m); } catch { /* storage blocked */ } }, mode);
    if (folds === "open") await ctx.addInitScript(() => {
      const open = () => document.querySelectorAll('[data-testid="home-stars"]:not([data-was]), [data-testid="foot-fold"]:not([data-was])').forEach((d) => { d.open = true; d.dataset.was = "1"; });
      new MutationObserver(open).observe(document, { childList: true, subtree: true });
    });
    await ctx.route("**/*", (route) => { const u = route.request().url(); if (isLocal(u)) return route.continue(); external.push(u); return route.abort(); });
    return ctx.newPage();
  };
  const attempts = () => readFileSync(guardLog, "utf8").split("\n").filter(Boolean);
  const stop = async () => {
    await browser.close().catch(() => {});
    server.kill("SIGTERM");
    await new Promise((r) => { server.once("exit", r); setTimeout(r, 3000); });
    const seen = attempts();
    const cacheAfter = cacheState();
    rmSync(logDir, { recursive: true, force: true });
    if (seen.length) throw new Error(`the backend attempted ${seen.length} outbound connection(s), all refused: ${seen.slice(0, 5).join(", ")}`);
    if (cacheAfter !== cacheBefore) throw new Error(`data/cache changed during the suite: before "${cacheBefore}", after "${cacheAfter}"`);
  };
  return { base, browser, newPage, external, attempts, stop, python };
}

/** Run in the page (page.evaluate(overflowProbe)): how far the page is wider than the window, and WHICH elements stick out (so a failure names the element, not only the pixels).
 *  Elements inside a scroll container (overflow auto/scroll/hidden) are not counted: they scroll on purpose. */
export const overflowProbe = () => {
  const W = window.innerWidth;
  const over = document.documentElement.scrollWidth - W;
  const scrolls = (el) => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o === "auto" || o === "scroll" || o === "hidden" || o === "clip") return true; } return false; };
  const out = [];
  for (const el of document.body.querySelectorAll("*")) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.right <= W + 1 || scrolls(el)) continue;
    const name = el.tagName.toLowerCase() + (el.dataset.testid ? `[data-testid=${el.dataset.testid}]` : "") + (typeof el.className === "string" && el.className ? "." + el.className.trim().split(/\s+/).join(".") : "");
    out.push({ name, right: Math.round(r.right), width: Math.round(r.width), text: (el.textContent || "").trim().slice(0, 40) });
  }
  out.sort((a, b) => b.right - a.right);
  return { over, W, culprits: out.slice(0, 6) };
};
export const overflowMessage = (r, where) => `${where} overflows by ${r.over}px at ${r.W}px; widest elements: ${r.culprits.map((c) => `${c.name} (right edge ${c.right}px, width ${c.width}px, "${c.text}")`).join("; ") || "none outside a scroll container"}`;

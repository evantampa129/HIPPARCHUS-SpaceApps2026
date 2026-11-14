// P3: Lighthouse, mobile preset, on the built Home page (static, no API). Thresholds: accessibility >= 95, best practices >= 95, performance >= 80.
//   npm run build && npx --yes lighthouse@12 ... (run by this script)   CI: .github/workflows/verify.yml, job lighthouse
import { spawn, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const MIN = { accessibility: 95, "best-practices": 95, performance: 80 };
const port = 4173;
const server = spawn("npx", ["vite", "preview", "--port", String(port), "--strictPort"], { stdio: "ignore" });
const out = join(tmpdir(), "hipparchus-lighthouse.json");
try {
  for (let i = 0; i < 60; i++) { try { if ((await fetch(`http://localhost:${port}/`)).ok) break; } catch { /* not up yet */ } await new Promise((r) => setTimeout(r, 500)); }
  const r = spawnSync("npx", ["--yes", "lighthouse@12", `http://localhost:${port}/`, "--preset=perf", "--form-factor=mobile", "--screenEmulation.mobile=true",
    "--only-categories=accessibility,best-practices,performance", "--output=json", `--output-path=${out}`, "--chrome-flags=--headless=new --no-sandbox", "--quiet"], { stdio: "inherit" });
  if (r.status !== 0) throw new Error(`lighthouse exited with ${r.status}`);
  const cats = JSON.parse(readFileSync(out, "utf8")).categories;
  let bad = 0;
  for (const [k, min] of Object.entries(MIN)) {
    const score = Math.round(cats[k].score * 100);
    console.log(`${k}: ${score} (min ${min})`);
    if (score < min) bad++;
  }
  process.exitCode = bad ? 1 : 0;
} finally { server.kill(); }

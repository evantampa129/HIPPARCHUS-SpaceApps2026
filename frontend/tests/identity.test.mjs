import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import { test } from "node:test";

// The AETHENOVA identity of Judge Mode (docs/index.html) in the web app: logos, readable AI label, flow and team lines, footer.
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const judge = await readFile(new URL("../../docs/index.html", import.meta.url), "utf8");

test("both logos are files in frontend/src/assets (the full PNGs and the 192 px copies the page shows), imported by the app and shown with alt text", async () => {
  for (const f of ["hipparchus-logo_ai.png", "aethenova-logo_ai.png", "hipparchus-logo_ai_192.webp", "aethenova-logo_ai_192.webp"]) await access(new URL(`../src/assets/${f}`, import.meta.url));
  assert.match(app, /import hipparchusLogo from "\.\/assets\/hipparchus-logo_ai_192\.webp"/);
  assert.match(app, /import aethenovaLogo from "\.\/assets\/aethenova-logo_ai_192\.webp"/);
  assert.match(app, /<img src=\{hipparchusLogo\} alt="HIPPARCHUS logo \(AI-generated\)"/);
  assert.match(app, /<img src=\{aethenovaLogo\} alt="Team AETHENOVA logo \(AI-generated\)"/);
});

test("the header carries the same visible lines as Judge Mode, in the same order", () => {
  const header = app.slice(app.indexOf('<header className="hero">'), app.indexOf("</header>"));
  const order = ["Logos are AI-generated.", "<h1>HIPPARCHUS</h1>", "Ancient curiosity. Infinite discovery.", 'className="sub"', "OBSERVE → VERIFY → CHALLENGE → EXPLAIN"];
  let at = -1;
  for (const t of order) { const i = header.indexOf(t); assert.ok(i > at, `${t} missing or out of order`); at = i; }
  assert.ok(!header.includes("The universe is never still") && !header.includes("Team AETHENOVA ·"), "U2: the team line is in the footer only");
  assert.ok(judge.includes("OBSERVE → VERIFY → CHALLENGE → EXPLAIN"), "Judge Mode lacks the flow line");
});

test("the embed layout stays text-only", () => {
  const embed = app.slice(app.indexOf("{embed ? ("), app.indexOf('<header className="hero">'));
  assert.ok(embed.includes('<h1 className="embed-title">'));
  assert.ok(!/<img|logo/i.test(embed.replace(/\/\/.*$/gm, "")), "the embed branch must not show images");
});

test("the footer names the team; the credits line of Judge Mode stays there, and the app keeps its AI-use text in the README", async () => {
  for (const t of ["Team AETHENOVA, NASA Space Apps Challenge 2026 (Planet X and SPHEREx).", "Independent project, not endorsed by NASA.", "AI tools helped with the logos, the video edit, code, method review and writing; they produced no measurement and did not validate the science"]) {
    assert.ok(judge.replace(/\s+/g, " ").includes(t), `Judge Mode footer lacks: ${t}`);
  }
  assert.ok(app.includes("Team AETHENOVA · NASA Space Apps Challenge 2026. Independent student project, not endorsed by NASA."));
  const readme = await readFile(new URL("../../README.md", import.meta.url), "utf8");
  assert.ok(readme.includes("AI tools helped with the logos, the video edit, code, method review and writing."));
});

test("the page title and the favicon come from index.html", async () => {
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /<title>HIPPARCHUS · AETHENOVA<\/title>/);
  assert.match(html, /<link rel="icon" type="image\/png" href="\/src\/assets\/favicon\.png" \/>/);
  await access(new URL("../src/assets/favicon.png", import.meta.url));
});

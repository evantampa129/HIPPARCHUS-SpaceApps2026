import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import { test } from "node:test";
import { NO_DETAILS, readmeAndDetails } from "./publicDocs.mjs";

// The AETHENOVA identity of Judge Mode (docs/index.html) in the web app: logos, readable AI label, flow and team lines, footer.
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const judge = await readFile(new URL("../../docs/index.html", import.meta.url), "utf8");

test("the symbol is the cut-out file of docs/design with a visible AI-generated watermark; the wordmarks are SVG text; one component, alt text", async () => {
  // RULE CHANGE (owner): the earlier rule "one footer line, no per-image label" is replaced by a visible watermark on the AI symbol.
  const logos = await readFile(new URL("../src/Logos.tsx", import.meta.url), "utf8");
  for (const v of ["light", "dark"]) {
    await access(new URL(`../src/assets/logos/hipparchus_mark_${v}.webp`, import.meta.url));
    assert.ok(logos.includes(`./assets/logos/hipparchus_mark_${v}.webp`), `mark_${v}`);
  }
  assert.match(app, /import Logo from "\.\/Logos"/);
  assert.ok(logos.includes('data-testid="ai-watermark"') && logos.includes('AI_WATERMARK = "AI-generated"'), "the AI symbol carries the watermark");
  assert.match(logos, /<text [^>]*fontFamily="Jost/);
});

test("the header carries the same visible lines as Judge Mode, in the same order", () => {
  const header = app.slice(app.indexOf('<header className="hero"'), app.indexOf("</header>", app.indexOf('<header className="hero"')));
  // RULE CHANGE (owner): the app header is the question, one plain sentence and ONE button (the brand is the lockup in the top bar; the tour is a footer link);
  // the four-word flow line stays in Judge Mode only.
  // RULE CHANGE (owner, home redesign): the film opens the Explore page, so the large header stays in Tools only, where the
  // question is the <h1> again; Explore keeps the question and the sentence as a short heading over the three answers.
  const order = ["<h1>Has this star really changed?</h1>", 'className="sub"', "Pick a star"];
  // RULE CHANGE (owner, one first screen): the introduction stands above the film again, with the question as its <h1>, one sentence, one button and one real
  // picture; the film follows. Before, the film came first and the question was an <h2> over the three answers.
  const intro = app.indexOf('<header className="spot-head"');
  const film = app.indexOf("{isHome && !science && <SkyPlayer ");   // Explore home only
  assert.ok(intro >= 0 && intro < film, "the introduction comes first");
  const short = app.slice(intro, app.indexOf("</header>", intro));
  const parts = ["<h1>Has this star really changed?</h1>", 'data-testid="hero-sentence"', 'data-testid="fooled-open"', 'data-testid="hero-picture"'];
  assert.deepEqual(parts.map((t) => short.indexOf(t)), parts.map((t) => short.indexOf(t)).filter((i) => i >= 0).sort((x, y) => x - y), "Explore heading");
  let at = -1;
  for (const t of order) { const i = header.indexOf(t); assert.ok(i > at, `${t} missing or out of order`); at = i; }
  assert.ok(!header.includes("The universe is never still") && !header.includes("Team AETHENOVA ·"), "U2: the team line is in the footer only");
  // RULE CHANGE (owner): the watermark is drawn by the Logo component on the symbol; the footer still credits it once.
  assert.ok(app.includes("Logos are AI-generated."), "the footer credits say it once");
  assert.ok(judge.includes("OBSERVE → VERIFY → CHALLENGE → EXPLAIN"), "Judge Mode lacks the flow line");
});

test("the embed layout stays text-only", () => {
  const embed = app.slice(app.indexOf("{embed ? ("), app.indexOf('<header className="hero"'));
  assert.ok(embed.includes('<h1 className="embed-title">'));
  assert.ok(!/<img|logo/i.test(embed.replace(/\/\/.*$/gm, "")), "the embed branch must not show images");
});

test("the footer names the team; the credits line of Judge Mode stays there, and the app keeps its AI-use text in the README", async () => {
  for (const t of ["Team AETHENOVA, NASA Space Apps Challenge 2026 (Planet X and SPHEREx).", "Independent project, not endorsed by NASA.", "AI tools helped with the logos, the video edit, code, method review and writing; they produced no measurement and did not validate the science"]) {
    assert.ok(judge.replace(/\s+/g, " ").includes(t), `Judge Mode footer lacks: ${t}`);
  }
  assert.ok(app.includes("Team AETHENOVA · NASA Space Apps Challenge 2026. Independent student project, not endorsed by NASA."));
  const readme = await readmeAndDetails();
  // That sentence is in docs/DETAILS.md; it is checked only when that file is there.
  if (!NO_DETAILS) assert.ok(readme.includes("AI tools helped with the logos, the video edit, code, method review and writing."));
});

test("the page title and the favicon come from index.html", async () => {
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /<title>HIPPARCHUS · AETHENOVA<\/title>/);
  assert.match(html, /<link rel="icon" type="image\/png" href="\/src\/assets\/favicon\.png" \/>/);
  await access(new URL("../src/assets/favicon.png", import.meta.url));
});

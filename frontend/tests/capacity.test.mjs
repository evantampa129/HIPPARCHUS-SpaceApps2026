// Guards the capacity-refusal messages for server limits (429 and 503) and their reset times.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/capacity.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
const NOW = Date.UTC(2026, 11, 7, 12, 0, 0);

test("only 429 and 503 are capacity refusals", () => {
  for (const s of [200, 404, 405, 422, 500]) assert.equal(m.describeCapacity(s, "anything", 60, NOW), null);
});

test("each server message maps to its own limit, with a reset time and the note that the presets work", () => {
  const cases = [
    [429, "You have reached the limit of live analyses for your address; results already on screen are kept, and stored targets and results already computed do not count. Try again in 700 s.", 700, "visitor-rate", /11 min 40 s/],
    [429, "Too many requests from your address. Try again in 20 s.", 20, "visitor-rate", /in 20 s/],
    [429, "You already have a request running; wait for it to finish.", 30, "running", /in 30 s/],
    [503, "The server is busy with other analyses; please try again in a minute.", 60, "busy", /1 min 00 s/],
    [503, "The daily live analyses budget of this public server is used up. Live access resumes at 00:00 UTC; stored targets remain available.", 12600, "daily-budget", /3 h 30 min \(about 15:30 UTC\)/],
    [503, "Live analysis is paused: the server's daily budget state is unavailable. Stored targets remain available.", 3600, "budget-unavailable", /about 1 h 00 min/],
  ];
  for (const [status, msg, retry, kind, resets] of cases) {
    const c = m.describeCapacity(status, msg, retry, NOW);
    assert.equal(c.kind, kind, msg);
    assert.match(c.resets, resets, msg);
    assert.match(c.works, /RW Aurigae, Barnard's Star, WISE 0855/);
    assert.ok(c.limit.length > 20);
  }
});

test("without a Retry-After the line still says something true and never invents a time", () => {
  const c = m.describeCapacity(429, "Too many requests from your address.", null, NOW);
  assert.match(c.resets, /within the hour/);
  assert.doesNotMatch(c.resets, /UTC/);
});

// Guards the run label shown with run numbers: stored, live and cached.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/runTag.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("a stored run is labelled stored with its id and epoch count (RULE CHANGE: owner-approved, item 0.5: no date)", () => {
  const i = m.runInfo({ analysis_id: "0123456789abcdef", target_evidence: { name: "x" }, generated_at: "2026-12-07T10:00:00+00:00", n_epochs: 56 });
  assert.equal(m.describeRun(i), "Run 01234567 (stored, 56 epochs)");
});

test("a live run is labelled live, and one epoch is singular", () => {
  const i = m.runInfo({ analysis_id: "abcdef0123456789", generated_at: "2026-12-08T01:02:03+00:00", n_epochs: 1, archive_status: "live" });
  assert.equal(m.describeRun(i), "Run abcdef01 (live, 1 epoch)");
});

test("every section that shows run numbers renders the run label", () => {
  const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
  for (const name of ["Summary", "Timeline", "Playback", "Pairs", "PairView", "Stability"]) {
    const start = app.search(new RegExp(`function ${name}\\b`));
    assert.ok(start >= 0, `${name} not found in App.tsx`);
    const rest = app.slice(start + 10);
    const end = rest.search(/\nfunction [A-Z]/);
    const body = end < 0 ? rest : rest.slice(0, end);
    assert.match(body, /<RunTag /, `${name} shows numbers from a run without its run label`);
  }
});

test("a stored robustness run is named by its evidence file and has no invented date", () => {
  const i = { id: "rw_aur_spherex-d1.json", source: "stored", date: "", epochs: 56 };
  assert.equal(m.describeRun(i), "Run rw_aur_spherex-d1.json (stored, 56 epochs)");
});

test("a run read from a saved listing is called cached, never live", () => {
  const i = m.runInfo({ analysis_id: "abcdef0123456789", generated_at: "2026-12-08T01:02:03+00:00", n_epochs: 5, archive_status: "cached" });
  assert.equal(i.source, "cached");
  assert.match(m.describeRun(i), /\(cached result, 5 epochs\)/);
});

test("the run label wraps: it never forces the page wider than a 320 px screen", () => {
  const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  const rule = css.split("\n").find((l) => l.startsWith(".runtag"));
  assert.ok(rule, ".runtag has a rule");
  assert.doesNotMatch(rule, /white-space:\s*nowrap/);
  assert.match(rule, /max-width:\s*100%/);
  assert.match(rule, /overflow-wrap:\s*anywhere/);
});

test("round A4 item 9: a stored result says stored result with no date, never cached with today's date", () => {
  for (const extra of [{ stored_result: { id: "rw_aur" } }, { stored_example: { name: "Kleopatra" } }]) {
    const i = m.runInfo({ analysis_id: "abcdef0123456789", generated_at: "2026-12-20T01:02:03+00:00", n_epochs: 7, archive_status: "cached", ...extra });
    assert.equal(m.describeRun(i), "Run abcdef01 (stored result, 7 epochs)");
  }
});

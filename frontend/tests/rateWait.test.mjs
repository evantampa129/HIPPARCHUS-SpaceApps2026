// Guards the rate-limit wait: Retry-After parsing and the countdown text.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/rateWait.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const W = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("Retry-After is read as whole seconds and nothing else", () => {
  assert.equal(W.retrySeconds("698"), 698);
  assert.equal(W.retrySeconds(" 30 "), 30);
  for (const bad of [null, undefined, "", "0", "-5", "1.5", "soon", "Wed, 21 Oct 2026 07:28:00 GMT"]) assert.equal(W.retrySeconds(bad), null, String(bad));
});

test("the seconds left fall as the clock moves and never go below zero", () => {
  assert.equal(W.secondsLeft(10_000, 0), 10);
  assert.equal(W.secondsLeft(10_000, 1_000), 9);
  assert.equal(W.secondsLeft(10_000, 9_001), 1);
  assert.equal(W.secondsLeft(10_000, 10_000), 0);
  assert.equal(W.secondsLeft(10_000, 99_000), 0);
});

test("the wait is written in minutes and seconds", () => {
  assert.equal(W.waitText(698), "11 min 38 s");
  assert.equal(W.waitText(60), "1 min 00 s");
  assert.equal(W.waitText(42), "42 s");
  assert.equal(W.waitText(0), "0 s");
});

test("the server's own 'Try again in N s.' is replaced by the countdown", () => {
  assert.equal(W.withoutWait("You have reached the limit of live analyses for your address. Try again in 698 s."), "You have reached the limit of live analyses for your address.");
  assert.equal(W.withoutWait("Something else."), "Something else.");
});

test("the page keeps the previous result on a 429 and shows the countdown", async () => {
  const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
  assert.match(app, /e\.status === 429/);
  assert.match(app, /setRes\(previous\.res\)/);
  assert.match(app, /data-testid="rate-wait"/);
  assert.match(app, /setInterval\(\(\) => setNow\(Date\.now\(\)\), 1000\)/);
});

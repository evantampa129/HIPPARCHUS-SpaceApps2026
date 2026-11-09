// Guards the helper that waits for a promise for a limited time.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/raceTimeout.ts", import.meta.url), "utf8");
const m = await import("data:text/javascript;base64," + Buffer.from(ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText).toString("base64"));

test("the wait is five seconds", () => { assert.equal(m.STORED_LIST_WAIT_MS, 5000); });
test("a promise that settles in time gives true", async () => { assert.equal(await m.settledWithin(Promise.resolve(1), 200), true); });
test("a promise that rejects in time also gives true (the page carries on without the list)", async () => { assert.equal(await m.settledWithin(Promise.reject(new Error("x")), 200), true); });
test("a promise that never settles gives false after the time", async () => {
  const t0 = Date.now();
  assert.equal(await m.settledWithin(new Promise(() => {}), 80), false);
  assert.ok(Date.now() - t0 >= 70);
});

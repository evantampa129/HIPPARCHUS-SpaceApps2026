// Guards api.ts: a late pixel result or error from an earlier selection is ignored.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 },
});
const { observe } = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

test("switching selections ignores late pixel results and errors", async (t) => {
  const pending = [];
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });
  globalThis.fetch = (_url, { signal }) => new Promise((resolve, reject) => {
    pending.push({ signal, resolve, reject });
  });

  const values = [];
  const errors = [];
  const request = (path) => observe(path, (value) => values.push(value), (error) => errors.push(error));
  request("/old-epoch")();
  request("/old-pair")();
  request("/selected-pair");

  assert.equal(pending[0].signal.aborted, true);
  assert.equal(pending[1].signal.aborted, true);
  pending[2].resolve(new Response(JSON.stringify("selected")));
  pending[1].reject(new Error("outdated failure"));
  pending[0].resolve(new Response(JSON.stringify("outdated pixels")));
  await setImmediate();

  assert.deepEqual(values, ["selected"]);
  assert.deepEqual(errors, []);
});

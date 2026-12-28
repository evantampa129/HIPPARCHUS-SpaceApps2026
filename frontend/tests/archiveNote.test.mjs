// A stored result, offline mode and a real archive failure each get their own sentence under "Archive answer".
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const src = await readFile(new URL("../src/archiveNote.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const { archiveNote } = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const cached = (errors, more = {}) => archiveNote({ archive_status: "cached", archive_errors: errors, ...more });

test("a stored result says it is stored and never that IRSA was unreachable or failed", () => {
  for (const n of [
    cached(["stored result: the listing is read from the stored manifest, IRSA is not queried"], { stored_result: { id: "rw_aur" } }),
    cached(["stored example: the listing is read from the tracked manifest, IRSA is not queried"], { stored_example: {} }),
    cached([], { target_evidence: { name: "RW Aur" } }),
    cached(["DR2: 502 Bad Gateway"], { target_evidence: { name: "RW Aur" } }),
  ]) { assert.match(n, /^Stored result:/); assert.doesNotMatch(n, /unreachable|failed/i); }
});
test("offline mode says offline", () => {
  const n = cached(["offline mode: IRSA is not queried"]);
  assert.match(n, /^Offline mode:/); assert.doesNotMatch(n, /unreachable|failed/i);
});
test("a real archive failure says the query failed", () => {
  assert.match(cached(["DR2: 502 Bad Gateway"]), /^The IRSA query failed/);
  assert.match(archiveNote({ archive_status: "partial", archive_errors: ["DR2: timeout"] }), /could not be queried/);
});
test("a live answer has no note; a pause and an unexplained cached listing claim no failure", () => {
  assert.equal(archiveNote({ archive_status: "live" }), null);
  assert.match(cached(["live archive queries are paused for this position (daily budget used up): stored listing only"]), /paused/);
  assert.doesNotMatch(cached(undefined), /unreachable|failed/i);
});

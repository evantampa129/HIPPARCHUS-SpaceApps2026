// Guards the reproduce block: commands, version and hashes, and an unknown commit.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = await readFile(new URL("../src/reproCard.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(src, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const R = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const card = { id: "rw_aur", name: "RW Aurigae", method_version: "the frozen pair check", repo_commit: null, commands: ["./reproduce.sh"], inputs: [{ file: "a.fits", sha256: "ab".repeat(32), bytes: 1 }] };
test("the copied block has the commands, the version and every hash", () => {
  const t = R.reproText(card);
  assert.match(t, /\.\/reproduce\.sh/); assert.match(t, /the frozen pair check/); assert.match(t, new RegExp(`${"ab".repeat(32)}  a\\.fits`));
});
test("an unknown commit is said, never invented", () => assert.match(R.reproText(card), /not recorded by this server/));

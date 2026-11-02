// Round A7: an e2e file that no script runs is a test that never fails. This fails when one exists.
import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import { test } from "node:test";
const pkg = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8")).scripts;
const files = (await readdir(new URL("../e2e/", import.meta.url))).filter((f) => f.endsWith(".e2e.mjs")).sort();
// These need something the offline suites refuse (a CDN file, or the real stored targets in data/cache). Each has its OWN script; the rule below still requires that.
const OWN_SCRIPT_ONLY = new Set(["aladin_wheel.e2e.mjs", "monkey.e2e.mjs", "personas.e2e.mjs"]);
const ci = await readFile(new URL("../../.github/workflows/verify.yml", import.meta.url), "utf8").catch(() => "");
test("every e2e file is run by a script (the glob script test:e2e does not count)", () => {
  const scripts = Object.entries(pkg).filter(([k]) => k !== "test:e2e").map(([, v]) => v).join(" ");
  const none = files.filter((f) => !scripts.includes(`e2e/${f}`));
  assert.deepEqual(none, [], `no script runs: ${none.join(", ")}`);
});
test("every e2e file that works offline is in test:e2e:offline", () => {
  const off = pkg["test:e2e:offline"];
  const missing = files.filter((f) => !OWN_SCRIPT_ONLY.has(f) && !off.includes(`e2e/${f}`));
  assert.deepEqual(missing, [], `not in test:e2e:offline: ${missing.join(", ")}`);
});
test("the CI workflow runs test:e2e:offline and does not list e2e files by name that the script lacks", () => {
  if (!ci) return;
  assert.match(ci, /npm run test:e2e:offline/);
  for (const m of ci.matchAll(/e2e\/([\w.]+\.e2e\.mjs)/g)) assert.ok(files.includes(m[1]), `CI names a missing file ${m[1]}`);
});

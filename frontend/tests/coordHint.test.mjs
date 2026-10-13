import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// Audit 2026-12-16: the hint under RA/Dec showed the coordinates of WISE 0855 while the fields held RW Aur. The hint is now a neutral format example.
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");

test("the RA and Dec format hints are neutral examples, not the position of a particular star", () => {
  const hints = [...app.matchAll(/<span className="lab-sub">([^<]+)<\/span>/g)].map((m) => m[1]);
  assert.deepEqual(hints, ["or e.g. 12h30m00s", "or e.g. -20d30m00s"]);
  assert.ok(!hints.join(" ").includes("08h55m"), "the WISE 0855 position is not an example");
});

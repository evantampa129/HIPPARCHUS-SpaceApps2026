import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { NO_DETAILS, readmeAndDetails } from "./publicDocs.mjs";

// R1: the challenge panel. Its rows are in challenge.ts; the README table must carry the same rows and the numbers must match the stored evidence.
const ts = await readFile(new URL("../src/challenge.ts", import.meta.url), "utf8");
const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const readme = await readmeAndDetails();
// Read one stored evidence JSON file.
const ev = async (f) => JSON.parse(await readFile(new URL(`../../submission/evidence/${f}`, import.meta.url), "utf8"));
// The challenge rows exactly as written in challenge.ts.
const rows = [...ts.matchAll(/objective: "([^"]+)",\s*feature: "([^"]+)",\s*evidence: \{ label: "([^"]+)", href: EV \+ "([^"]+)"/g)].map((m) => ({ objective: m[1], feature: m[2], label: m[3], file: m[4] }));

test("six rows, each with an objective, a plain feature sentence and an evidence file that exists", async () => {
  assert.equal(rows.length, 6);
  for (const r of rows) { assert.equal(r.label, r.file); await readFile(new URL(`../../submission/evidence/${r.file}`, import.meta.url)); }
});

test("the README carries the same objective, feature and evidence for every row", { skip: NO_DETAILS }, () => {
  const sec = readme.slice(readme.indexOf("## How HIPPARCHUS answers the Planet X and SPHEREx challenge"));
  assert.ok(sec.length > 0 && sec.includes("has not found Planet X"));
  for (const r of rows) { assert.ok(sec.includes(r.objective), r.objective); assert.ok(sec.includes(r.feature), r.feature); assert.ok(sec.includes(`submission/evidence/${r.file}`), r.file); }
});

test("the numbers in the rows come from the stored evidence", async () => {
  const run = await ev("rw_aur_spherex-d1.json");
  const all = run.n_epochs * (run.n_epochs - 1) / 2;
  assert.ok(ts.includes(`${run.comparisons.length} of ${all.toLocaleString("en-US")} pairs pass`));
  const inj = (await ev("injection_recovery_real_cutouts.json")).data.injection_real;
  assert.ok(Math.abs(inj["3"].completeness_snr3 - 1 / 3) < 0.02 && inj["10"].completeness_snr3 === 1);
  assert.equal((await ev("floor_pair_table.json")).n_control_ratios, 6);
  assert.equal((await ev("external_check_rw_aur.json")).verdict, "consistent");
});

test("the app shows the panel with the not-found statement, and claims no discovery", () => {
  assert.ok(app.includes("ChallengePanel") && app.includes("CHALLENGE_NOT_FOUND") && app.includes("CHALLENGE_TITLE"));
  assert.match(ts, /has not found Planet X and does not claim to/);
});

// Counts of one are singular and a compass direction is "toward the west".
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

const src = (f) => readFile(new URL(`../src/${f}`, import.meta.url), "utf8");

test("no '1 photos were', '1 days' or 'toward west' can be built", async () => {
  assert.match(await src("MagLightCurve.tsx"), /"1 photo was not used and is"/);
  assert.match(await src("dmLambda.ts"), /lo === 1 \? "day" : "days"/);
  assert.match(await src("motionFirst.ts"), /per year toward the \$\{/);
  assert.doesNotMatch(await src("ResultView.tsx"), /\$\{d\} days apart/);
});

// No file names, raw status codes or raw JSON reach a visitor.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

const src = (f) => readFile(new URL(`../src/${f}`, import.meta.url), "utf8");

test("no file name, status code or raw JSON is shown to a visitor", async () => {
  const all = (await Promise.all(["App.tsx", "JudgeTour.tsx", "api.ts", "combine.ts", "SkyExplorer.tsx", "aladin.ts"].map(src))).join("\n");
  assert.doesNotMatch(all, /\{r\.evidence\.label\}|Open SUBMISSION\.md|HTTP \$\{|\$\{r\.statusText\}|JSON\.stringify\(j\.detail\)/);
});

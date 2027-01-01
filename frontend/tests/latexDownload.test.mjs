// Guards the LaTeX source download offered next to the JSON evidence.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");

test("the results page offers the LaTeX source of the analysis next to the JSON evidence", () => {
  const i = app.indexOf("Download evidence (JSON)");
  const j = app.indexOf("Download LaTeX source");
  assert.ok(i > 0 && j > i, "button missing or before the JSON link");
  assert.match(app, /href=\{`\$\{API\}\/analysis\/\$\{r\.analysis_id\}\/report\.tex\.zip`\}/);
});

test("the page points to Download PDF and calls the zip the source (no 'compile it yourself')", () => {
  assert.doesNotMatch(app, /does not run TeX|compile it yourself/);
  assert.match(app, /The source of the report: a zip with report\.tex and its figures\. For the finished document use Download PDF\./);
});

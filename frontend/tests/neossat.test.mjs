// Guards the NEOSSat listing: request URL, counts wording, error handling and previews.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const source = await readFile(new URL("../src/neossat.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const N = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const base = { archive: "CADC", credit: "c", note: "n", radius_deg: 0.1, reason: null };
test("path", () => assert.equal(N.neossatPath(269.4463, 4.7667), "/explore/neossat?ra=269.446300&dec=4.766700"));
test("valid", () => { assert.ok(N.validNeossat({ ...base, status: "ok", observations: [] })); assert.ok(!N.validNeossat({ status: "x", observations: [] })); });
test("none found is said only for a real empty answer", () => {
  assert.match(N.neossatSummary({ ...base, status: "ok", observations: [], reason: "CADC lists no NEOSSat observation that covers this position." }), /no NEOSSat observation/);
  assert.match(N.neossatSummary({ ...base, status: "unavailable", reason: "could not be reached", observations: [] }), /could not be listed/);
});
test("count wording", () => {
  const o = { observation_id: "a", date: "2023-01-01 00:00", exposure_s: 1, url: "u" };
  assert.match(N.neossatSummary({ ...base, status: "ok", observations: [o] }), /1 NEOSSat observation that covers/);
  assert.match(N.neossatSummary({ ...base, status: "ok", observations: [o, o] }), /2 NEOSSat observations that cover /);
});
test("an error body is never shown raw", () => {
  const raw = '[{"type":"float_parsing","loc":["query","dec"],"msg":"Input should be a valid number"}]';
  assert.doesNotMatch(N.neossatErrorText(raw), /float_parsing|loc|\[/);
  assert.match(N.neossatErrorText("503 Service Unavailable"), /unavailable/);
});
test("the request URL has exactly one query string and no trailing question mark", async () => {
  const api = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
  assert.match(api, /path\.includes\("\?"\) \? "&" : "\?"/);
});

test("only CADC addresses are used as previews, and only the three newest entries are shown", () => {
  assert.equal(N.safePreview("https://ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/data/pub/NEOSSAT/a.jpg"), "https://ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/data/pub/NEOSSAT/a.jpg");
  for (const u of ["http://evil.example/a.jpg", "https://ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca.evil.example/a.jpg", "", null, undefined]) assert.equal(N.safePreview(u), null);
  const o = (i) => ({ observation_id: "O" + i, date: "2023-01-01 00:00", exposure_s: 1, url: "u" });
  const a = { status: "ok", reason: null, archive: "", credit: "", note: "", radius_deg: 0.1, observations: [1, 2, 3, 4, 5].map(o) };
  const r = N.shownObservations(a);
  assert.equal(r.shown.length, 3); assert.match(r.more, /2 more are listed at CADC; the 3 newest are shown/);
  assert.equal(N.shownObservations({ ...a, observations: [o(1)] }).more, null);
});

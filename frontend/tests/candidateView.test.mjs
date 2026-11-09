// Guards the candidate table view: filtering, sorting and the URL query round trip.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/candidateView.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 },
});
const V = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const row = (id, over = {}) => ({ candidate_id: id, field: "f1", status: { scientific_status: "INCONCLUSIVE" },
  n_measurements: 4, max_abs_nominal_significance: 5, ...over });
const A = row("hc-aaaaaaaaaaaa", { n_measurements: 84, max_abs_nominal_significance: 3.5 });
const B = row("hc-bbbbbbbbbbbb", { n_measurements: 4, max_abs_nominal_significance: 9.8, field: "f2", status: { scientific_status: "REJECTED" } });
const C = row("hc-cccccccccccc", { max_abs_nominal_significance: null });
const rows = [B, C, A];

test("filters by status, field, minimum measurements and id text", () => {
  const f = (o) => V.filterRows(rows, { ...V.DEFAULT_VIEW, ...o }).map((r) => r.candidate_id);
  assert.equal(f({}).length, 3);
  assert.deepEqual(f({ status: "REJECTED" }), [B.candidate_id]);
  assert.deepEqual(f({ field: "f2" }), [B.candidate_id]);
  assert.deepEqual(f({ minMeasurements: 10 }), [A.candidate_id]);
  assert.deepEqual(f({ q: " BBBB " }), [B.candidate_id]);
  assert.deepEqual(f({ q: "zzz" }), []);
  assert.deepEqual(f({ status: "REJECTED", minMeasurements: 10 }), []);
});

test("sorts by id, significance and measurements; missing values stay last", () => {
  const ids = (k, d) => V.sortRows(rows, k, d).map((r) => r.candidate_id.slice(3, 4));
  assert.deepEqual(ids("id", "asc"), ["a", "b", "c"]);
  assert.deepEqual(ids("id", "desc"), ["c", "b", "a"]);
  assert.deepEqual(ids("significance", "desc"), ["b", "a", "c"]);
  assert.deepEqual(ids("significance", "asc"), ["a", "b", "c"]);
  assert.deepEqual(ids("measurements", "desc"), ["a", "b", "c"]); // b and c tie on 4: id decides
  assert.deepEqual(ids("measurements", "asc"), ["b", "c", "a"]);
});

test("sorting does not mutate its input", () => {
  const copy = [...rows];
  V.sortRows(rows, "id", "asc");
  assert.deepEqual(rows, copy);
});

test("query round trip and clean default URL", () => {
  assert.equal(V.toQuery(V.DEFAULT_VIEW), "");
  const v = { status: "REJECTED", field: "f2", minMeasurements: 3, q: "bb", sort: "significance", dir: "desc", sel: "hc-0123456789ab" };
  assert.deepEqual(V.fromQuery(V.toQuery(v)), v);
  assert.equal(V.withQuery("http://x/app/?old=1#candidates", v).endsWith("#candidates"), true);
  assert.equal(V.withQuery("http://x/app/#candidates", V.DEFAULT_VIEW), "/app/#candidates");
});

test("malformed query values fall back to defaults", () => {
  const v = V.fromQuery("?cm=-3&cso=evil&cd=sideways&cc=../../etc");
  assert.deepEqual(v, V.DEFAULT_VIEW);
  assert.equal(V.fromQuery("?cm=2.5").minMeasurements, 0);
});

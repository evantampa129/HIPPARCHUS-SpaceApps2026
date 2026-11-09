// Guards parsing and wording of the stored evidence responses (sweeps, completeness, reproduction cases, exposures).
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/evidence.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const E = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const bayes = JSON.parse(await readFile(new URL("../../submission/benchmark/bayes_baseline_benchmark.json", import.meta.url), "utf8")).demonstration;

const mod = (over = {}) => ({ module: "M4", scientific_status: "EXPERIMENTAL", ...over });
const good = (over = {}) => ({
  notice: "n", schema_version: "evidence/1", candidate_id: "hc-6f2e8ca680bf", scientific_status: "INCONCLUSIVE", statistical_validity: "NOT_CALIBRATED",
  status_reasons: [], is_discovery: false, validated: false, model_comparison: null, detectability: null, unavailable: [], limitations: [],
  modules: [mod()], provenance: [], ...over,
});

test("a well-formed response parses and keeps the exact values", () => {
  const r = E.parseCandidateEvidence(good({ model_comparison: { scores_are_probabilities: false, log_bf_vs_H0: { H2: 46.6280869396796 }, sensitivity: [] } }));
  assert.equal(r.model_comparison.log_bf_vs_H0.H2, 46.6280869396796);
});

test("dishonest or incomplete responses are refused", () => {
  assert.throws(() => E.parseCandidateEvidence(good({ is_discovery: true })), /is_discovery=false/);
  assert.throws(() => E.parseCandidateEvidence(good({ validated: true })), /validated=false/);
  assert.throws(() => E.parseCandidateEvidence(good({ validated: undefined })), /validated=false/);
  assert.throws(() => E.parseCandidateEvidence(good({ scientific_status: "CONFIRMED" })), /unknown scientific status/);
  assert.throws(() => E.parseCandidateEvidence(good({ modules: [mod({ scientific_status: "VALIDATED" })] })), /module has an unknown/);
  assert.throws(() => E.parseCandidateEvidence(good({ model_comparison: { scores_are_probabilities: true, log_bf_vs_H0: {}, sensitivity: [] } })), /scores_are_probabilities=false/);
  assert.throws(() => E.parseCandidateEvidence(good({ model_comparison: { scores_are_probabilities: false } })), /incomplete/);
  assert.throws(() => E.parseCandidateEvidence(good({ limitations: undefined })), /lacks limitations/);
  assert.throws(() => E.parseCandidateEvidence(null), /not an object/);
  assert.throws(() => E.parseEvidenceIndex({ is_discovery: false, validated: false, modules: [mod({ scientific_status: "OK" })] }), /unknown scientific status/);
  assert.throws(() => E.parseEvidenceIndex({ is_discovery: true, validated: false, modules: [] }), /malformed/);
});

test("an absent value is 'unavailable', never zero; a real zero stays zero", () => {
  assert.equal(E.show(null), "unavailable");
  assert.equal(E.show(undefined), "unavailable");
  assert.equal(E.show(NaN), "unavailable");
  assert.equal(E.show(Infinity), "unavailable");
  assert.equal(E.show(0), "0.00");
  assert.equal(E.show(46.6280869396796, 3), "46.628");
});

test("every evidence state has a plain sentence and the stale one says so", () => {
  for (const s of ["current", "stale", "partial", "unavailable", "modified", "unreadable"]) assert.ok(E.STATE_TEXT[s].length > 10);
  assert.match(E.STATE_TEXT.stale, /stale/);
  assert.match(E.STATE_TEXT.modified, /withheld/);
});

test("the stored prior sweep: rows sorted, range equals the stored minimum and maximum", () => {
  const pts = bayes.details["hc-6f2e8ca680bf"].sensitivity;
  const shuffled = [...pts].reverse();
  const rows = E.sensitivityRows(shuffled, "event_scale");
  assert.deepEqual(rows.map((r) => r.value), [...rows.map((r) => r.value)].sort((a, b) => a - b));
  assert.ok(rows.every((r) => r.varied === "event_scale") && rows.length === 8);
  const [lo, hi] = E.scoreRange(rows, "log_bf_H2");
  const stored = pts.filter((p) => p.varied === "event_scale").map((p) => p.log_bf_H2);
  assert.equal(lo, Math.min(...stored));
  assert.equal(hi, Math.max(...stored));
  assert.equal(hi, 46.6280869396796);
  assert.equal(E.scoreRange([], "log_bf_H2"), null);
});

test("chart points: nothing to draw with fewer than two rows, finite coordinates otherwise", () => {
  const rows = E.sensitivityRows(bayes.details["hc-8df9b490a668"].sensitivity, "event_scale");
  assert.deepEqual(E.logXPoints(rows.slice(0, 1), "log_bf_H2", 520, 190), []);
  const pts = E.logXPoints(rows, "log_bf_H2", 520, 190);
  assert.equal(pts.length, rows.length);
  for (const p of pts) { const [x, y] = p.split(",").map(Number); assert.ok(isFinite(x) && isFinite(y) && x >= 0 && x <= 520 && y >= 0 && y <= 190); }
});

// ---- M1 completeness and reproduction helpers ----
const m1 = JSON.parse(await readFile(new URL("../../submission/benchmark/m1_completeness_summary.json", import.meta.url), "utf8"));
// Build one completeness fraction row.
const frac = (k, n, f) => ({ k, n, fraction: f, cp95_independent: [0.1, 0.3], bootstrap95_host_epochs: null, design_effect_host: null, cp95_design_effect_corrected: null });
const m1good = (over = {}) => ({ is_discovery: false, validated: false, synthetic_only: true, scientific_status: "EXPERIMENTAL", data: { not_performance_on_real_unknown_sources: true, curves: [] }, unavailable: null, ...over });

test("a completeness response must declare synthetic_only, is_discovery=false and validated=false", () => {
  assert.ok(E.parseM1Completeness(m1good()));
  assert.throws(() => E.parseM1Completeness(m1good({ synthetic_only: false })), /synthetic_only/);
  assert.throws(() => E.parseM1Completeness(m1good({ validated: true })), /validated=false/);
  assert.throws(() => E.parseM1Completeness(m1good({ is_discovery: true })), /is_discovery=false/);
  assert.throws(() => E.parseM1Completeness(m1good({ scientific_status: "VALIDATED" })), /unknown scientific status/);
  assert.throws(() => E.parseM1Completeness(m1good({ data: { curves: [] } })), /incomplete/);
  assert.throws(() => E.parseM1Completeness(m1good({ data: null })), /neither data nor a reason/);
  assert.ok(E.parseM1Completeness(m1good({ data: null, unavailable: { kind: "completeness", module: "M1", reason: "r" } })));
});

test("completeness text shows the stored counts, and an absent value is unavailable, never 0%", () => {
  assert.equal(E.fracText(frac(40, 200, 0.2)), "20.0% (40/200)");
  assert.equal(E.fracText(frac(0, 138, 0)), "0.0% (0/138)");          // a real zero stays a zero
  assert.equal(E.fracText(null), "unavailable");
  assert.equal(E.fracText(frac(1, 2, NaN)), "unavailable");
  assert.equal(E.intervalText([0.14689, 0.26223]), "[14.7, 26.2]%");
  assert.equal(E.intervalText(null), "unavailable");
  assert.equal(E.intervalText([0.1]), "unavailable");
});

test("the stored summary: curves split by axis, each level text equals the stored fraction", () => {
  const curves = Object.entries(m1.completeness_by_label).map(([kind, lv]) => ({ kind, axis: "label_expected_aperture_snr", rows: Object.entries(lv).map(([level, v]) => ({ level, n_injected: v.n_injected, with_variance_map: { ...v.completeness_var, cp95_independent: v.completeness_var.clopper_pearson95_assuming_independence } })) }));
  const d = { curves: [...curves, { kind: "psf_epsf", axis: "matched_filter_snr_bin", rows: [] }] };
  assert.equal(E.curvesOf(d, "label_expected_aperture_snr").length, 6);
  assert.equal(E.curvesOf(d, "matched_filter_snr_bin").length, 1);
  const row = curves.find((c) => c.kind === "psf_epsf").rows.find((r) => r.level === "5");
  assert.equal(E.fracText(row.with_variance_map), "20.0% (40/200)");
});

test("reproduction cases: only well-formed ids are kept and links are built from the id", () => {
  const cases = E.parseReproCases([{ case: "rw_aur", title: "RW Aur", bundle: "https://evil.example/x" }, { case: "../etc", title: "x" }, { case: "A B", title: "x" }, { case: "ok", title: 1 }, null, 5]);
  assert.deepEqual(cases, [{ case: "rw_aur", title: "RW Aur" }]);
  assert.deepEqual(E.reproLinks("rw_aur"), { bundle: "/api/reproduce/rw_aur.zip", report: "/api/report/rw_aur.html" });
  assert.throws(() => E.parseReproCases({}), /not an array/);
});

// ---- exposure relationships ----
const rel = (over = {}) => ({ notice: "n", schema_version: "evidence/1", obs_id: "2026W38_1A_0673_1", is_discovery: false, validated: false, basis: "Identifier match only", in_development_field_manifest: true,
  candidates: [{ candidate_id: "hc-6f2e8ca680bf", scientific_status: "INCONCLUSIVE", roles: ["measurement 1, epoch a"], cutout_available: true }], unavailable: null, provenance: [], ...over });

test("exposure relationships: honest responses parse, dishonest or empty-without-reason ones are refused", () => {
  assert.equal(E.parseExposureRelations(rel()).candidates.length, 1);
  assert.ok(E.parseExposureRelations(rel({ candidates: [], unavailable: { kind: "candidate_relationship", module: "M4", reason: "No verified relationship" } })));
  assert.throws(() => E.parseExposureRelations(rel({ candidates: [] })), /neither candidates nor a reason/);
  assert.throws(() => E.parseExposureRelations(rel({ is_discovery: true })), /is_discovery=false/);
  assert.throws(() => E.parseExposureRelations(rel({ validated: undefined })), /validated=false/);
  assert.throws(() => E.parseExposureRelations(rel({ basis: undefined })), /malformed/);
  assert.throws(() => E.parseExposureRelations(rel({ candidates: [{ candidate_id: "hc-x", scientific_status: "CONFIRMED" }] })), /malformed/);
});

test("exposure identifiers and candidate links are safe", () => {
  for (const ok of ["2026W38_1A_0673_1", "2025W36_1A_0233_2", "2026W10_2B_0591_3"]) assert.ok(E.isObsId(ok), ok);
  for (const bad of ["", "x", "../etc", "2026W38_1A_0673_1/x", "2026w38_1a_0673_1", "2026W38_1A_0673_1 ", "2026W38_1A_0673_1\n"]) assert.ok(!E.isObsId(bad), JSON.stringify(bad));
  assert.equal(E.candidateLink("hc-6f2e8ca680bf"), "/?cc=hc-6f2e8ca680bf#candidates");
  assert.equal(E.candidateLink("a b&c"), "/?cc=a%20b%26c#candidates");
});

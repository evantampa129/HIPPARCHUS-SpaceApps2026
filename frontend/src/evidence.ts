// Types and pure helpers for the read-only scientific evidence endpoints (/api/evidence). Nothing here computes science:
// the page only parses and shows what the stored artifacts say. A response without the status flags is refused, so a
// malformed or tampered answer can never be drawn as if it were evidence.

// Status vocabularies used by the stored evidence files.
export type ModuleStatus = "BLOCKED" | "EXPERIMENTAL" | "NOT_CALIBRATED";
export type EvidenceState = "current" | "stale" | "partial" | "unavailable" | "modified" | "unreadable";
export type ArtifactCheck = "verified" | "missing" | "hash_mismatch" | "unreadable";
export type CandidateStatus = "UNCALIBRATED" | "INCONCLUSIVE" | "REQUIRES_REVIEW" | "SUPPORTED_CANDIDATE" | "REJECTED";

// Where a stored file lives and whether its recorded hash still matches.
export interface ArtifactProvenance {
  id: string; path: string; sha256: string | null; expected_sha256: string; size_bytes: number | null;
  check: ArtifactCheck; artifact_status: "current" | "stale" | "partial"; stale_reason: string | null;
}
// A module's review state, and the summary of one module with its stored files.
export interface ReviewInfo { state: string; verdict: string | null; note: string }
export interface ModuleSummary {
  module: string; name: string; scientific_status: ModuleStatus; evidence_state: EvidenceState;
  review: ReviewInfo; limitations: string[]; artifacts: ArtifactProvenance[];
}
// The index of all modules, as served.
export interface EvidenceIndex {
  notice: string; schema_version: string; is_discovery: false; validated: false;
  modules: ModuleSummary[]; registry: ArtifactProvenance | null;
}
// One detection in a benchmark image, and one row of the prior-sensitivity table.
export interface Detection { x: number; y: number; peak_snr: number; sharpness: number; n_pix: number }
export interface SensitivityPoint {
  varied: string; value: number; log_bf_H1: number; log_bf_H2: number; log_bf_H3: number; log_bf_HT: number; top_scoring: string;
}
// Single-exposure reading and the project's own flag counts for a candidate.
export interface SingleExposureReading {
  exposure: string; event_z_in_own_error: number; chi2_H0: number; chi2_after_one_free_delta: number;
  max_log_likelihood_ratio: number; delta_mle_over_own_formal_error: number;
}
export interface ProjectRecord {
  n_flagged: number; n_independent_flagged: number; reliability_category: string;
  empirical_p_numeric: number | null; empirical_p_bonferroni_adjusted: number | null;
}
// The stored model comparison of a candidate; its scores are not probabilities.
export interface ModelComparison {
  module: "M4"; scientific_status: ModuleStatus; scores_are_probabilities: false; reading: string; field_label: string;
  development_field_only: true; caveat: string; n_pairs: number; n_exposures: number; snr: number; max_abs_nominal_z: number;
  priors: Record<string, number>; log_bf_vs_H0: Record<string, number>; log_bf_pairwise: Record<string, number>;
  ranking_column: string; rank_among_stored_candidates: number | null; top_scoring_hypothesis: string; h1_h3_distinguishable: boolean;
  top_exposure: string | null; top_exposure_event_z: number | null; h1_flux_scale_choices: Record<string, number>;
  trend_z_fitted_extra_variance: number | null; sensitivity: SensitivityPoint[];
  single_exposure_reading: SingleExposureReading | null; single_exposure_note: string; project_record: ProjectRecord | null; m2_note: string;
}
// The stored benchmark of what a detector finds at the candidate's position.
export interface Detectability {
  module: "M1"; scientific_status: ModuleStatus; kind: "candidate_reproduction"; benchmark_label: string; obs_id: string;
  pixel_xy: number[]; image_value: number; variance_pixel: number; variance_5x5_median: number; variance_factor: number;
  detections: Record<string, Detection | null>; reading: string[]; benchmark_limitations: string[]; not_a_completeness_claim: true;
}
// A reason a piece of evidence is not available, and the full response for one candidate.
export interface UnavailableEvidence { kind: string; module: string; reason: string }
export interface CandidateEvidence {
  notice: string; schema_version: string; candidate_id: string; scientific_status: CandidateStatus; statistical_validity: string;
  status_reasons: string[]; is_discovery: false; validated: false; model_comparison: ModelComparison | null;
  detectability: Detectability | null; unavailable: UnavailableEvidence[]; limitations: string[];
  modules: ModuleSummary[]; provenance: ArtifactProvenance[];
}

// Values accepted when checking a response.
const MODULE_STATUSES: ModuleStatus[] = ["BLOCKED", "EXPERIMENTAL", "NOT_CALIBRATED"];
const CANDIDATE_STATUSES: CandidateStatus[] = ["UNCALIBRATED", "INCONCLUSIVE", "REQUIRES_REVIEW", "SUPPORTED_CANDIDATE", "REJECTED"];

// True for a plain object (not null, not an array).
const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);

/** Refuse anything that is not a well-formed, honest evidence response. Throws with a short reason. */
export function parseCandidateEvidence(x: unknown): CandidateEvidence {
  if (!isObj(x)) throw new Error("the evidence response is not an object");
  if (x.is_discovery !== false) throw new Error("the evidence response does not declare is_discovery=false");
  if (x.validated !== false) throw new Error("the evidence response does not declare validated=false");
  if (!CANDIDATE_STATUSES.includes(x.scientific_status as CandidateStatus)) throw new Error("the evidence response has an unknown scientific status");
  if (typeof x.candidate_id !== "string" || typeof x.statistical_validity !== "string") throw new Error("the evidence response is incomplete");
  for (const k of ["unavailable", "limitations", "modules", "provenance"]) if (!Array.isArray(x[k])) throw new Error(`the evidence response lacks ${k}`);
  const mc = x.model_comparison;
  if (mc != null) {
    if (!isObj(mc) || mc.scores_are_probabilities !== false) throw new Error("the model comparison does not declare scores_are_probabilities=false");
    if (!isObj(mc.log_bf_vs_H0) || !Array.isArray(mc.sensitivity)) throw new Error("the model comparison is incomplete");
  }
  for (const m of x.modules as unknown[]) {
    if (!isObj(m) || !MODULE_STATUSES.includes(m.scientific_status as ModuleStatus)) throw new Error("a module has an unknown scientific status");
  }
  return x as unknown as CandidateEvidence;
}

// Refuse an evidence index that is malformed or lacks the status flags.
export function parseEvidenceIndex(x: unknown): EvidenceIndex {
  if (!isObj(x) || x.is_discovery !== false || x.validated !== false || !Array.isArray(x.modules)) throw new Error("the evidence index is malformed");
  for (const m of x.modules as unknown[]) {
    if (!isObj(m) || !MODULE_STATUSES.includes(m.scientific_status as ModuleStatus)) throw new Error("a module has an unknown scientific status");
  }
  return x as unknown as EvidenceIndex;
}

/** One number for display; an absent value is "unavailable", never 0. */
export const show = (x: number | null | undefined, d = 2): string => (x == null || !isFinite(x) ? "unavailable" : x.toFixed(d));

/** Human wording of the state of a module's stored evidence. */
export const STATE_TEXT: Record<EvidenceState, string> = {
  current: "stored evidence present and verified",
  stale: "stored evidence is stale (it describes an earlier version of the code)",
  partial: "stored evidence is partial",
  unavailable: "stored evidence is not available",
  modified: "stored evidence differs from the registry hash and is withheld",
  unreadable: "stored evidence could not be read",
};

/** The prior-sensitivity rows for one varied parameter, sorted by value, with the numbers exactly as stored. */
export function sensitivityRows(points: SensitivityPoint[], varied: string): SensitivityPoint[] {
  return points.filter((p) => p.varied === varied).sort((a, b) => a.value - b.value);
}

/** Smallest and largest stored log BF of one hypothesis over the rows: the range the prior choice produces. */
export function scoreRange(rows: SensitivityPoint[], key: "log_bf_H1" | "log_bf_H2" | "log_bf_H3" | "log_bf_HT"): [number, number] | null {
  const v = rows.map((r) => r[key]).filter((x) => isFinite(x));
  return v.length ? [Math.min(...v), Math.max(...v)] : null;
}

/** Points of a polyline for an SVG chart on a log-x axis. Pure; returns [] when there is nothing to draw. */
export function logXPoints(rows: SensitivityPoint[], key: "log_bf_H1" | "log_bf_H2" | "log_bf_H3" | "log_bf_HT", w: number, h: number, pad = 28): string[] {
  const xs = rows.map((r) => Math.log10(r.value)).filter((x) => isFinite(x));
  const ys = rows.map((r) => r[key]).filter((y) => isFinite(y));
  if (rows.length < 2 || !xs.length || !ys.length) return [];
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(0, ...ys), y1 = Math.max(...ys);
  const sx = (x: number) => pad + ((x - x0) / (x1 - x0 || 1)) * (w - 2 * pad);
  const sy = (y: number) => h - pad - ((y - y0) / (y1 - y0 || 1)) * (h - 2 * pad);
  return rows.map((r) => `${sx(Math.log10(r.value)).toFixed(1)},${sy(r[key]).toFixed(1)}`);
}

// ---- M1 completeness summary (synthetic injection-recovery) ----
// A recovered fraction with its stored intervals, and one row of the completeness table.
export interface Fraction {
  k: number; n: number; fraction: number; cp95_independent: number[]; bootstrap95_host_epochs: number[] | null;
  design_effect_host: number | null; cp95_design_effect_corrected: number[] | null;
}
export interface CompletenessRow { level: string; n_injected: number; snr_achieved_median: number | null; with_variance_map: Fraction; without_variance_map: Fraction }
export interface CompletenessCurve { kind: string; axis: "label_expected_aperture_snr" | "matched_filter_snr_bin"; rows: CompletenessRow[] }
// The stored completeness data and the full response around it.
export interface M1CompletenessData {
  label: string; kind: "synthetic_injection_recovery"; not_performance_on_real_unknown_sources: true; source: { path: string; sha256: string };
  seed: number; detection_nsigma: number; match_radius_px: number; n_host_epochs: number; independent_unit: string; curves: CompletenessCurve[];
  controls_negated_image_label: string; controls_nonrecurrent_label: string; controls_independence: string; limitations: string[];
}
export interface M1Completeness {
  notice: string; schema_version: string; module: "M1"; scientific_status: ModuleStatus; is_discovery: false; validated: false; synthetic_only: true;
  reading: string; data: M1CompletenessData | null; unavailable: UnavailableEvidence | null; provenance: ArtifactProvenance[];
}

/** Refuse a completeness response that does not say it is synthetic and not a discovery. */
export function parseM1Completeness(x: unknown): M1Completeness {
  if (!isObj(x) || x.is_discovery !== false || x.validated !== false || x.synthetic_only !== true) throw new Error("the completeness response does not declare synthetic_only, is_discovery=false and validated=false");
  if (!MODULE_STATUSES.includes(x.scientific_status as ModuleStatus)) throw new Error("the completeness response has an unknown scientific status");
  if (x.data == null && !isObj(x.unavailable)) throw new Error("the completeness response has neither data nor a reason");
  if (x.data != null) {
    const d = x.data as Record<string, unknown>;
    if (d.not_performance_on_real_unknown_sources !== true || !Array.isArray(d.curves)) throw new Error("the completeness data is incomplete");
  }
  return x as unknown as M1Completeness;
}

/** Curves of one axis, in the stored order. */
export const curvesOf = (d: M1CompletenessData, axis: CompletenessCurve["axis"]): CompletenessCurve[] => d.curves.filter((c) => c.axis === axis);

/** Fraction as a percentage with its stored counts: "20.0% (40/200)". An absent fraction is never shown as 0. */
export const fracText = (f: Fraction | null | undefined): string => (f == null || !isFinite(f.fraction) ? "unavailable" : `${(100 * f.fraction).toFixed(1)}% (${f.k}/${f.n})`);

/** An interval as stored, "[a, b]" in percent, or "unavailable". */
export const intervalText = (iv: number[] | null | undefined): string => (iv && iv.length === 2 && iv.every(isFinite) ? `[${(100 * iv[0]).toFixed(1)}, ${(100 * iv[1]).toFixed(1)}]%` : "unavailable");

// ---- reproduction bundles and reports (existing /api/reproduce) ----
// A reproduction case offered for download.
export interface ReproCase { case: string; title: string }
const CASE_ID = /^[a-z0-9_]{1,40}$/;

/** Keep only well-formed case ids. The links are built here from the id, never taken from the server's text. */
export function parseReproCases(x: unknown): ReproCase[] {
  if (!Array.isArray(x)) throw new Error("the reproduction list is not an array");
  return x.filter((c): c is Record<string, unknown> => isObj(c) && typeof c.case === "string" && CASE_ID.test(c.case) && typeof c.title === "string")
    .map((c) => ({ case: c.case as string, title: c.title as string }));
}
// Download links of a case, built from its id.
export const reproLinks = (id: string): { bundle: string; report: string } => ({ bundle: `/api/reproduce/${encodeURIComponent(id)}.zip`, report: `/api/report/${encodeURIComponent(id)}.html` });

// ---- offline demonstration dataset ----
// One file of the offline demonstration dataset, and the status of the whole dataset.
export interface DemoFile { role: string; target: string; obs_id: string; detector: string | null; bytes: number; fits_sha256: string; check: "verified" | "missing" | "hash_mismatch" }
export interface DemoStatus {
  notice: string; schema_version: string; enabled: boolean; scientific_status: ModuleStatus; is_discovery: false; validated: false; reason: string | null;
  label: string | null; not_a_validation: string | null; dois: Record<string, string>; acknowledgment: string | null; redistribution_status: string | null;
  all_verified: boolean | null; total_bytes: number | null; files: DemoFile[]; unavailable_offline: string[];
}

// Refuse a demonstration status that is malformed or lacks the status flags.
export function parseDemoStatus(x: unknown): DemoStatus {
  if (!isObj(x) || x.is_discovery !== false || x.validated !== false || typeof x.enabled !== "boolean" || !Array.isArray(x.files) || !Array.isArray(x.unavailable_offline)) {
    throw new Error("the demonstration status is malformed or does not declare is_discovery=false and validated=false");
  }
  return x as unknown as DemoStatus;
}

/** One line per outcome, never a silent pass: "verified" only when every listed file matched its recorded hash. */
export function demoVerdict(d: DemoStatus): string {
  if (!d.enabled) return "not enabled";
  if (d.all_verified === true) return `all ${d.files.length} files match their recorded SHA-256`;
  const bad = d.files.filter((f) => f.check !== "verified").length;
  return d.files.length ? `${bad} of ${d.files.length} files are missing or differ from their recorded SHA-256` : "the manifest could not be read";
}

// ---- exposure -> candidate relationships (identifier match only) ----
// Shapes of the exposure-to-candidate relationship response.
export interface FileProvenance { path: string; sha256: string; size_bytes: number }
export interface ExposureCandidate { candidate_id: string; scientific_status: CandidateStatus; roles: string[]; cutout_available: boolean }
export interface ExposureRelations {
  notice: string; schema_version: string; obs_id: string; is_discovery: false; validated: false; basis: string;
  in_development_field_manifest: boolean; candidates: ExposureCandidate[]; unavailable: UnavailableEvidence | null; provenance: FileProvenance[];
}
// Pattern of an exposure identifier, and the test for it.
const OBS_ID = /^20\d\dW\d\d_\d[A-Z]_\d{4}_\d$/;
export const isObsId = (s: string): boolean => OBS_ID.test(s);

/** Refuse a relationship response that is not honest: flags, a basis, and either candidates or a reason. */
export function parseExposureRelations(x: unknown): ExposureRelations {
  if (!isObj(x) || x.is_discovery !== false || x.validated !== false || typeof x.basis !== "string" || !Array.isArray(x.candidates)) {
    throw new Error("the exposure relationship response is malformed or does not declare is_discovery=false and validated=false");
  }
  if (x.candidates.length === 0 && !isObj(x.unavailable)) throw new Error("the exposure relationship response has neither candidates nor a reason");
  for (const c of x.candidates as unknown[]) {
    if (!isObj(c) || typeof c.candidate_id !== "string" || !CANDIDATE_STATUSES.includes(c.scientific_status as CandidateStatus)) throw new Error("a related candidate is malformed");
  }
  return x as unknown as ExposureRelations;
}

/** The link to a candidate in the Candidate Explorer (its own URL state keeps the selection in `cc`). */
export const candidateLink = (id: string): string => `/?cc=${encodeURIComponent(id)}#candidates`;

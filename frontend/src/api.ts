// These types mirror the JSON our FastAPI backend returns. We only list the
// fields the page actually reads; the backend sends more (see the evidence file).

// Base path of the server routes.
export const API = "/api";

// A stored target of the gallery.
export interface Target {
  id: string; name: string; ra: number; dec: number; detector: string; why: string;
  // Present only on the presets of the stored target evidence (Epsilon Indi B, R Draconis): their cutouts come from an operator-supplied directory, all six detectors together.
  evidence?: { kind: string; n_cutouts: number; ledger_sha256: string | null };
  // False when no measured proper-motion fit is stored for this preset, so the page does not ask for it. Absent on older servers (then it asks, as before).
  has_motion_track?: boolean;
  // True for the presets that are run live from the archive at the click (nothing stored): Epsilon Indi B and R Draconis where the operator cutouts are not available.
  live?: boolean;
  // How many verified stored cutouts this server holds for the preset (absent when it does not hold them all): the stored result is then read from them, nothing is downloaded.
  stored_epochs?: number;
  // The proper motion already stored in the repository for this star, at the 2026.0 position of the preset (no lookup is made for it).
  proper_motion?: { pm_ra: number; pm_dec: number; at_year: number; main_id: string };
  // On the presets that are run live here: the verdict the frozen stored evidence gives for the target (read as it is, never recomputed).
  stored_verdict?: { verdict: string; label?: string | null };
}

export interface Issue { code: string; severity: "reject" | "warn"; message: string }

// One flag plane that touches the target aperture of an epoch, with its plain-language meaning (stored-evidence analyses only).
export interface FlagInfo { name: string; pixels_in_aperture: number; meaning: string; pipeline_definition: string }

// One exposure of the analysis.
export interface Epoch {
  obs_id: string; mjd: number; date_obs: string;
  wavelength_um: number; bandwidth_um: number; usable: boolean; issues: Issue[];
  // Stored-evidence analyses only (the epochs of one analysis then span several detectors).
  detector?: string; shape?: number[]; flags?: FlagInfo[]; nan_pixels_in_aperture?: number; irsa_obs_id?: string;
  provenance: { obs: { access_url: string; doi: string; release: string; publisher_did: string };
                cutout: { url: string; sha256: string; cached: boolean } };
}

export interface Phot { flux: number; flux_err: number; sky: number; n_pix: number }

// One comparison between two exposures, with its numbers and flags.
export interface Pair {
  pair_id: number; a: string; b: string; dt_days: number;
  lambda_a_um: number; lambda_b_um: number;
  flux_a: Phot; flux_b: Phot; delta_flux: number; delta_flux_err: number;
  significance: number | null; changed: boolean;
  centroid_shift_arcsec: { dra: number; ddec: number; total: number };
  max_abs_z: number | null;
  flux_ratio: number | null;
  control_star: { x: number; y: number; flux_a: number; flux_b: number; ratio: number; significance: number | null } | null;
  // Added by the server next to the statistical numbers (absent in stored evidence).
  significance_with_floor?: number | null; calibration_floor?: number | null;
  significance_with_floor_conservative?: number | null; calibration_floor_conservative?: number | null;
  control_check?: "within_floor" | "outside_floor" | "no_control_star" | "floor_unknown";
  snr_a?: number | null; snr_b?: number | null; barely_detected?: boolean;
  sr_per_pixel?: number | null;
}

export interface Identification {
  kind: string; n_usable_epochs: number; n_centroids: number; identity_proven: boolean; limits: string[]; statement: string;
  offset_px_min?: number; offset_px_max?: number; offset_arcsec_max?: number; baseline_days?: number; predicted_shift_arcsec?: number; static_source_offset_px?: number;
}

export interface DisabledFeature { feature: string; reason: string }

// The block a stored-evidence analysis carries (backend/hipparchus/target_evidence.py): what the series is, what is disabled and why, what the identification rests on.
export interface TargetEvidence {
  id: string; name: string; main_id: string; source: string; ledger_sha256: string | null; n_cutouts: number; all_files_sha256_verified: boolean;
  display_only: boolean; n_flagged: number;
  position: { ra: number; dec: number; epoch: number; note: string };
  policy: { text: string; disabled: DisabledFeature[]; playback_note: string };
  flag_glossary: Record<string, string>; nan_text: string;
  pairs: { n_same_detector: number; n_compatible_by_wavelength_rule: number; n_measured: number; max_motion_px_for_a_pair: number };
  identification: Identification | null; notes: string[]; licence_note: string;
}

// The full result of one analysis.
export interface Analysis {
  analysis_id: string;
  target_evidence?: TargetEvidence; stored_example?: { name: string; kind: string }; stored_result?: { id: string; name: string }; ra: number; dec: number; detector: string;
  archive_status: "live" | "partial" | "cached"; archive_errors?: string[]; generated_at: string;
  n_epochs: number; n_usable: number;
  // Present only when the server capped the analysis: `used` of the `available` exposures of this detector (first, last and an even spread), over first_date to last_date.
  epoch_cap?: { used: number; available: number; first_date?: string; last_date?: string };
  // Present only when the analysis was asked for a non-default field of view (arcmin); absent means the default 3 arcmin.
  fov_arcmin?: number;
  // The calibration floor measured from the stored control stars (EXPERIMENTAL), with its interval and method; null when none is stored.
  calibration_floor?: { floor: number; interval_68: [number, number]; upper_95: number; n_ratios: number; method: string; label: string; caveats: string[];
    control_floor?: { floor: number; interval_68: [number, number]; label: string } | null } | null;
  epochs: Epoch[]; failed_downloads: unknown[];
  refused_pairs: Record<string, number>;
  comparisons: Pair[]; null_tests: Pair[];
  null_test_status?: { possible: boolean; ran: number; same_visit_pairs: number; reason: string | null };
}

// The exposures found in the archive for one position.
export interface Observations {
  archive_status: string; queried_at?: string; errors: string[];
  sources: { release: string; url: string; sha256: string }[];
  per_detector: Record<string, number>; observations: unknown[];
  // Present only when the listing is the stored listing of a stored-evidence target.
  target_evidence?: { id: string; name: string; n_rows: number; n_exposures: number; message: string };
  // Present only for a non-default field of view: whether this server can serve cutouts of that size, and the sentence to show.
  fov?: { fov_arcmin: number; cutout_size_deg: number; cutouts_available: boolean; message: string };
}

// One helper for every GET: the backend explains failures in "detail", and we
// show that text to the user as is, instead of a generic error.
export async function get<T>(path: string, params: Record<string, string | number>, signal?: AbortSignal): Promise<T> {
  const q = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]));
  // A path that already carries a query string (observe("/x?ra=1&dec=2")) gets "&" and no trailing "?" (it used to send "dec=30.401000?", a 422 float_parsing error).
  const qs = q.toString();
  const r = await fetch(`${API}${path}${qs ? (path.includes("?") ? "&" : "?") + qs : ""}`, { signal });
  if (!r.ok) {
    let msg = "The server could not answer. It may be busy or still starting; please try again.", code: string | null = null;
    try { const j = await r.json(); if (j.detail) msg = typeof j.detail === "string" ? j.detail : "Some of the values sent were not accepted. Check them and try again."; if (typeof j.code === "string") code = j.code; } catch { /* not JSON */ }
    throw new ApiError(msg, r.status, r.headers.get("retry-after"), code);
  }
  return r.json();
}

/** An answer with an error status; `retryAfter` is the server's Retry-After header as sent (read with retrySeconds in rateWait.ts). */
export class ApiError extends Error {
  status: number;
  retryAfter: string | null;
  /** The server's machine-readable cause (backend/hipparchus/errors.py), when it sent one. */
  code: string | null;
  constructor(message: string, status: number, retryAfter: string | null = null, code: string | null = null) { super(message); this.status = status; this.retryAfter = retryAfter; this.code = code; }
}

// One cell of the robustness run.
export interface StabilityCell {
  r_ap: number; annulus: [number, number]; mask: string; calibration: string;
  n_pairs: number; complete: boolean; strongest_ratio: number | null; max_abs_sig: number | null;
  claim_holds: Record<string, boolean> | null;
}

// The stored robustness run.
export interface Robustness {
  source: string; verdict: string; floors: { central: number; conservative: number } | null; floor_note?: string | null;
  run?: { kind: "stored"; n_epochs: number; n_usable: number; detector: string; file: string } | null;
  settings: { apertures_px: number[]; annuli_px: [number, number][]; rule: string };
  claims: { claim: string; verdict: string; n_checks: number; n_holding: number; settings_grid?: [number, number]; leave_one_pair_out?: [number, number]; wavelength_rule?: [number, number]; with_current_floors?: { central: boolean; conservative: boolean } }[];
  stability: StabilityCell[];
  trials: { n_tests: number; p_any_false_alarm: number; sigma_bonferroni: number } | null;
}

// Fetches a route and reports the answer or the error; returns a function that cancels it.
export function observe<T>(path: string, onData: (value: T) => void, onError: (message: string) => void) {
  const request = new AbortController();
  get<T>(path, {}, request.signal).then(
    (value) => { if (!request.signal.aborted) onData(value); },
    (error) => { if (!request.signal.aborted) onError(String((error as Error).message)); },
  );
  return () => request.abort();
}

// ---- Explorer endpoints (backend/hipparchus/api_explore.py) ----

export interface HipsLayer {
  id: string; kind: "spherex" | "context"; label: string; url: string; credit: string;
  status: { ok: boolean; http_status: number | null; message: string };
  hips_pixel_arcsec?: number | null;
  properties?: Record<string, string | null>;
}

export interface HipsStatus {
  checked_at: string; layers: HipsLayer[]; spherex_available: boolean;
  channels_um: number[]; channels_source: string; native_pixel_arcsec: number;
  judge_mode_url: string; cached: boolean;
}

export interface ExploreMeta {
  targets: Target[]; cutout_size_deg: number; native_pixel_arcsec: number;
  aperture_radius_px: number; sky_annulus_px: [number, number];
  max_dlambda_fraction: number; judge_mode_url: string; release_dois?: Record<string, string>;
  name_lookup?: { timeout_s: number; mirrors: number };
}

export interface Resolved {
  query: string; oname: string | null; otype: string | null; resolver: string;
  ra: number; dec: number; ra_j2000: number; dec_j2000: number; epoch: number;
  pm_ra_masyr: number | null; pm_dec_masyr: number | null; note: string; cached: boolean;
}

export interface SpecPoint {
  obs_id: string; detector: string; mjd: number; date_obs: string;
  wavelength_um: number; bandwidth_um: number; usable: boolean; measured: boolean; reasons: string[];
  flux: number | null; flux_err: number | null; flux_mjy: number | null; flux_err_mjy: number | null;
  n_pix: number; release: string | null; doi: string | null;
}

export interface Spectrum {
  analysis_id: string; detector: string; ra: number; dec: number; points: SpecPoint[];
  units: { native: string; converted: string };
  aperture_radius_px: number; sky_annulus_px: [number, number]; max_dlambda_fraction: number;
  comparisons: { a: string; b: string }[]; refused_pairs: Record<string, number>; coadded: false;
  // Present only for a display-only stored target: the reason no point is measured.
  measurement_disabled?: string;
}

export type Grid = (number | null)[][];

export interface EpochMeta {
  obs_id: string; date_obs: string; mjd: number; detector: string; wavelength_um: number;
  bandwidth_um: number; usable: boolean; release: string | null; doi: string | null; cutout_sha256: string | null;
}

interface PixelGeometry {
  unit: string; shape: [number, number]; masked: number[][];
  x: number; y: number; aperture_radius_px: number; sky_annulus_px: [number, number]; pixel_arcsec: number;
}

export interface EpochPixels extends PixelGeometry { kind: "epoch"; image: Grid; meta: EpochMeta }
export interface PairPixels extends PixelGeometry {
  kind: "pair"; a: Grid; b: Grid; diff: Grid; z: Grid; meta_a: EpochMeta; meta_b: EpochMeta;
  significance: number | null; dt_days: number | null; note: string;
}

// ---- Display overlays of the pixel viewer (GET /explore/pixels/{aid}/epoch/{obs_id}/overlays; backend/hipparchus/overlays.py) ----
export interface OverlayGeometry {
  x: number | null; y: number | null; aperture_radius_px: number; sky_annulus_px: [number, number];
  n_aperture_px: number; n_annulus_px: number; aperture_runs: number[]; annulus_runs: number[];
}
export interface UncertaintyMap {
  available: boolean; unit: string; quantity: string; note: string; message: string | null; grid: (number | null)[][] | null;
  min: number | null; median: number | null; max: number | null; n_finite: number; n_nonfinite: number; n_negative: number;
}
export interface FlagPlaneOverlay {
  name: string; bit: number; named: boolean; role: "reject" | "warning" | "other"; meaning: string; pipeline_definition: string;
  n_set: number; n_in_aperture: number; n_in_annulus: number; runs: number[];
}
export interface FlagOverlays {
  available: boolean; message: string | null; note: string; n_named_in_header: number; run_format: string; planes: FlagPlaneOverlay[];
}
export interface EpochOverlays {
  analysis_id: string; obs_id: string; shape: [number, number]; origin: "lower"; display_only: true;
  geometry: OverlayGeometry; uncertainty: UncertaintyMap; flags: FlagOverlays;
}

// The backend's own answer to "can this epoch be compared with that one?" (compare.compatibility).
export interface CompatRow {
  obs_id: string; date_obs: string; mjd: number; detector: string; wavelength_um: number; bandwidth_um: number;
  usable: boolean; comparable: boolean; kind: string; reasons: string[]; codes: string[];
  dlambda_um: number; limit_um: number; pair_id: number | null;
}
// Which exposures can be compared with the reference one.
export interface Compat { analysis_id: string; ref: string; others: CompatRow[]; max_dlambda_fraction: number }

// ---- Position helper and official targets (backend/hipparchus/api_position.py) ----
// /position parses RA/Dec (decimal or sexagesimal), optionally propagates to 2026.0 with an epoch and a proper motion, and warns when a known target
// would fall outside the cutout. /official-targets lists the five official test targets and how well this tool covers each.

export interface PositionInput { ra: number; dec: number; epoch: number | null; pm_ra_masyr: number | null; pm_dec_masyr: number | null }

export interface Propagation {
  applied: boolean; from_epoch: number | null; to_epoch: number; shift_arcsec: number; east_arcsec: number; north_arcsec: number; note: string;
}

export interface CutoutGeometry { size_arcsec: number; half_width_arcsec: number }

export interface NearestTarget {
  id: string; name: string; separation_arcsec: number; east_arcsec: number; north_arcsec: number; fraction_of_half_width: number; ra: number; dec: number;
}

export interface PresetSuggestion { id: string; name: string; ra: number; dec: number; separation_arcsec: number }

export interface PositionWarning { code: string; severity: "warning" | "caution" | "info"; message: string; target_id: string | null }

// The server's reading of a typed position, with warnings and nearby presets.
export interface PositionResult {
  ra: number; dec: number; ra_sexagesimal: string; dec_sexagesimal: string; ra_read_as: string; dec_read_as: string;
  input: PositionInput; propagation: Propagation; cutout: CutoutGeometry;
  nearest_target: NearestTarget | null; preset_suggestion: PresetSuggestion | null; warnings: PositionWarning[]; stored_only: boolean;
}

export interface OfficialCoordinates { ra_text: string; dec_text: string; ra: number; dec: number; source: string; epoch: number | null; epoch_note: string }

export interface DerivedConsistency {
  label: string; epoch_used: number; ra: number; dec: number; separation_from_preset_arcsec: number; unpropagated_separation_arcsec: number;
  pm_ra_masyr: number; pm_dec_masyr: number; pm_source: string;
}

export interface UseOfficialCoordinates {
  ra_text: string; dec_text: string; epoch: number; pm_ra_masyr: number; pm_dec_masyr: number; epoch_label: string; derived_consistency: DerivedConsistency;
}

export type CoverageStatus = "PRESET_WITH_STORED_EVIDENCE" | "PRESET_REFUSED_BY_DESIGN" | "LIVE_RESOLVE_ONLY_NOT_TESTED" | "NOT_COVERED" | "SEE_LEVELS";

// One support level of a target that has no single status word: true / false / null (not established) and the sentence that says why.
export interface LevelFact { value: boolean | null; evidence: string }

// A target from the official list and how well this server covers it.
export interface OfficialTarget {
  id: string; name: string; status: CoverageStatus; preset_id: string | null; official_coordinates: OfficialCoordinates | null;
  evidence: string[]; note: string; use_official_coordinates: UseOfficialCoordinates | null;
  levels: Record<string, LevelFact> | null;
}

export interface FlagGlossary { glossary: Record<string, string>; nan_text: string }

export interface OfficialTargets { targets: OfficialTarget[]; statuses: string[]; stored_only: boolean; official_source: string; disclaimer: string }

// ---- Field of view of the image series (backend/hipparchus/fov.py, api_position.py /fov) ----
export interface FovLimits {
  default_arcmin: number; min_arcmin: number; max_arcmin: number; step_arcmin: number;
  stored_arcmin: number[]; stored_only: boolean; non_default_needs_live: boolean; classroom: boolean;
}

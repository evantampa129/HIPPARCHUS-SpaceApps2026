// Types, URL builders and pure helpers of the EXPLORATORY combination views (image combination, co-added spectrum, predicted-motion overlay).
// The interfaces mirror the Pydantic models of backend/hipparchus/api_combine.py; backend/tests/test_api_combine_contract.py compares them.
//
// PUBLIC SURFACE (for the integrator; nothing here needs App.tsx beyond what is already mounted):
//   CombinePanel.tsx    default export CombinePanel({ r: Analysis })       mounted by EpochCompare.tsx, below the two-epoch comparison
//   CoaddSpectrum.tsx   default export CoaddSpectrum({ res: Analysis })    mounted by SpectralExplorer.tsx, below the per-exposure plots
//   MotionOverlay.tsx   default export MotionOverlay({ motion, shape }), named export MotionNotice({ motion })   used by CombinePanel
// Both panels call the router of api_combine.py under /api/combine/...; until the integrator mounts that router in api.py they show the backend's
// 404 as a message and nothing else changes. Nothing in these views is a measurement: the page says so wherever they draw.

export const COMBINE_BASE = "/api/combine";   // same /api prefix as api.ts (kept as a literal so this file has no runtime import)

// The ways epochs can be combined.
export type CombineOp = "sum" | "mean" | "difference" | "significance";
// How epochs are weighted in a combination.
export type CombineWeights = "auto" | "ivar" | "none";
// Whether a background is removed before combining.
export type CombineBackground = "median" | "none";

// Facts about one epoch used by the combine controls.
export interface EpochFact { obs_id: string; detector: string; mjd: number; date_obs: string; wavelength_um: number; bandwidth_um: number; usable: boolean }

// Whether two epochs can be compared and why.
export interface PairFact { a: string; b: string; comparable: boolean; kind: string; codes: string[]; reasons: string[]; dlambda_um: number | null; limit_um: number | null; dt_days: number }

// Epoch and pair facts for one analysis.
export interface CompatFacts {
  detectors: string[]; mixes_detectors: boolean; mixes_wavelengths: boolean; wavelength_span_um: number | null; half_channel_limit_um: number | null;
  mjd_span_days: number; min_separation_days: number; n_same_visit_pairs: number; passes_measurement_rule: boolean; rejected_epochs: string[]; pairs: PairFact[];
}

export interface ExcludedPixels { obs_id: string; n_pixels: number; flagged: number; outside_footprint: number; nonfinite: number; no_variance: number }

export interface Stats { n_pixels: number; n_valid: number; valid_fraction: number; median: number | null; robust_sigma: number | null; min: number | null; max: number | null; max_abs_z?: number | null }

export interface Display { kind: "flux" | "diff" | "z"; unit: string; lo: number; hi: number; stretch: "asinh" | "linear"; scale: "own" | "common" | "fixed" }

export interface Pixels { result: (number | null)[][]; n_used: number[][] }

export interface MotionPosition { obs_id: string; date_obs: string; mjd: number; year: number; ra: number; dec: number; x: number | null; y: number | null; in_image: boolean }
export interface MotionShift { years: number; east_arcsec: number; north_arcsec: number; total_arcsec: number }
export interface MotionObject { id: string; name: string; pm_ra_masyr: number; pm_dec_masyr: number; source: string; positions: MotionPosition[]; shift_first_to_last: MotionShift }
export interface Motion { label: string; objects: MotionObject[]; not_in_field: string[]; reason: string | null }

// The answer of the combine route.
export interface CombineResponse {
  analysis_id: string; op: string; weights_used: string; background: string; background_levels: number[]; ref: string; shape: number[];
  epochs: EpochFact[]; compat: CompatFacts; visual_only: boolean; is_measurement: false; notice: string; warnings: string[]; notes: string[];
  stats: Stats; excluded_pixels: ExcludedPixels[]; bad_planes: string[]; display: Display; measured_pair_id: number | null; motion: Motion; pixels?: Pixels | null;
}

export interface TimeWindow { mjd_min: number; mjd_max: number; n: number; date_min: string; date_max: string }

export interface SpectrumBin {
  detector: string; lambda_um: number; lambda_lo_um: number; lambda_hi_um: number; n: number;
  flux_mjy: number; flux_err_mjy: number; chi2_red_mjy: number | null; flux: number | null; flux_err: number | null; chi2_red: number | null;
  native_note: string | null; mjd_min: number | null; mjd_max: number | null; date_min: string | null; date_max: string | null; obs_ids: string[];
}

export interface Excluded { obs_id: string | null; reason: string }

export interface SpectrumCoadd {
  analysis_ids: string[]; detectors: string[]; ra: number; dec: number; bins: SpectrumBin[]; n_empty_bins: number; n_used: number; n_input: number;
  excluded: Excluded[]; mjd_min: number | null; mjd_max: number | null; date_min: string | null; date_max: string | null; weights: string;
  bin_um_requested: number | null; window_requested: (number | null)[]; windows: TimeWindow[]; releases: string[]; dois: string[];
  aperture_radius_px: number; sky_annulus_px: number[]; units: Record<string, string>; is_snapshot: false; notice: string;
}

export interface CombineRequest { epochs: string[]; op: CombineOp; weights?: CombineWeights; background?: CombineBackground; ref?: string; commonScale?: boolean }

// Builds a query string and leaves out empty values.
const q = (o: Record<string, string | number | boolean | undefined | null>) =>
  new URLSearchParams(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => [k, String(v)])).toString();

// The query values of a combine request, with defaults filled in.
function combineParams(r: CombineRequest) {
  return { epochs: r.epochs.join(","), op: r.op, weights: r.weights ?? "auto", background: r.background ?? "median", ref: r.ref, common_scale: r.commonScale ? "true" : undefined };
}

// Address of the combine route for a request.
export const combineUrl = (aid: string, r: CombineRequest) => `${COMBINE_BASE}/${aid}?${q({ ...combineParams(r), include_pixels: "false" })}`;
// Address of the picture of a combined result or its valid-pixel mask.
export const combineImageUrl = (aid: string, r: CombineRequest, kind: "result" | "valid") => `${COMBINE_BASE}/${aid}/image.png?${q({ ...combineParams(r), kind })}`;
// Address of the motion route.
export const motionUrl = (aid: string, epochs?: string[], ref?: string) => `${COMBINE_BASE}/${aid}/motion?${q({ epochs: epochs?.join(","), ref })}`;
// Address of the co-added spectrum route.
export const spectrumUrl = (aid: string, o: { binUm?: number | null; mjdMin?: number | null; mjdMax?: number | null; gapDays?: number; extra?: string[] }) =>
  `${COMBINE_BASE}/${aid}/spectrum?${q({ bin_um: o.binUm, mjd_min: o.mjdMin, mjd_max: o.mjdMax, gap_days: o.gapDays, extra: o.extra?.join(",") })}`;

/** The operations that need exactly two epochs; the others take two or more. */
export const needsExactlyTwo = (op: CombineOp) => op === "difference" || op === "significance";

/** Can this selection be sent? Returns the reason it cannot (shown to the user), or null. */
export function selectionProblem(n: number, op: CombineOp, max = 12): string | null {
  if (needsExactlyTwo(op) && n !== 2) return `${op === "difference" ? "A difference" : "A significance map"} needs exactly two epochs (A − B); ${n} chosen.`;
  if (n < 2) return "Choose at least two epochs.";
  if (n > max) return `At most ${max} epochs can be combined at once; ${n} chosen.`;
  return null;
}

/** The sentence that is always visible above a combination: what it is, and whether it passes the measurement rule. */
export function compatNotice(c: CombineResponse): string {
  const base = "Exploratory visualisation, not a measurement.";
  if (c.visual_only) return `${base} Visual only: this selection does not satisfy the measurement compatibility rule (same detector, wavelength within half a channel at the target, no rejected epoch).`;
  return `${base} The selection passes the compatibility rule; the only measurements are the valid pairs of the comparison view above.`;
}

/** Grid pixel (0-based, origin lower left, as the PNGs) -> position in an SVG whose viewBox is the pixel grid (y down). */
export const gridToSvg = (x: number, y: number, ny: number): [number, number] => [x + 0.5, ny - y - 0.5];

/** MJD of 00:00 UTC of a YYYY-MM-DD date (NaN for anything else). */
export function dateToMjd(s: string): number {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return NaN;
  const t = Date.parse(`${s}T00:00:00Z`);
  return Number.isFinite(t) ? t / 86400000 + 40587 : NaN;
}

// Converts a modified Julian date to a calendar date text.
export const mjdToDate = (m: number) => new Date((m - 40587) * 86400000).toISOString().slice(0, 10);

/** Round tick positions covering [lo, hi] (at most about n of them). */
export function ticks(lo: number, hi: number, n = 5): number[] {
  const span = hi - lo || Math.abs(hi) || 1;
  const step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => span / s <= n) ?? 10 * mag;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Number(v.toPrecision(10)));
  return out;
}

// Widens a range by a fraction so points do not sit on the edge.
export const pad = (lo: number, hi: number, f = 0.06): [number, number] => {
  const d = (hi - lo) || Math.abs(hi) * 0.1 || 1;
  return [lo - d * f, hi + d * f];
};

// Quotes one value for CSV output.
const csvCell = (v: unknown): string => {
  if (v === null || v === undefined) return "";
  const s = typeof v === "number" ? (Number.isFinite(v) ? String(v) : "") : String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

/** The displayed co-added spectrum as CSV. The header (lines starting with #) states provenance and the caveat; one row per bin. */
export function spectrumCsv(sp: SpectrumCoadd, generatedAt: string, unit: "mjy" | "native" = "mjy"): string {
  const win = sp.window_requested[0] != null || sp.window_requested[1] != null
    ? `restricted to MJD ${sp.window_requested[0] ?? "start"} .. ${sp.window_requested[1] ?? "end"}` : "all dates";
  const head = [
    "# HIPPARCHUS co-added spectrum: EXPLORATORY, not a calibrated spectrum and not a measurement of the star at one time.",
    `# CAVEAT: each row combines exposures taken at DIFFERENT TIMES (${sp.date_min ?? "n/a"} to ${sp.date_max ?? "n/a"}; time window: ${win}). A variable star's spectrum is not a snapshot.`,
    `# Method: per detector, per wavelength bin, inverse-variance weighted mean (${sp.weights}) of the aperture photometry of each exposure; flux_err is the formal 1σ error of the weighted mean and does not contain variability (see chi2_red).`,
    `# Provenance: analysis ${sp.analysis_ids.join(", ")}; RA ${sp.ra} Dec ${sp.dec}; detectors ${sp.detectors.join(", ")}; aperture ${sp.aperture_radius_px} px, sky annulus ${sp.sky_annulus_px.join("-")} px.`,
    `# Data: SPHEREx ${sp.releases.join(", ") || "release n/a"}${sp.dois.length ? ` (DOI ${sp.dois.join(", ")})` : ""}; ${sp.n_used} of ${sp.n_input} exposures used (the rest were rejected, unmeasured or outside the window).`,
    `# Unit: ${unit === "mjy" ? sp.units.converted : sp.units.native}`,
  ];
  const cols = ["detector", "lambda_um", "lambda_lo_um", "lambda_hi_um", "n_exposures", unit === "mjy" ? "flux_mJy_in_aperture" : "flux_MJy_per_sr_x_pixels",
    unit === "mjy" ? "flux_err_mJy" : "flux_err_MJy_per_sr_x_pixels", "chi2_red", "date_min", "date_max", "exposures"];
  const rows = sp.bins.map((b) => [b.detector, b.lambda_um, b.lambda_lo_um, b.lambda_hi_um, b.n, unit === "mjy" ? b.flux_mjy : b.flux,
    unit === "mjy" ? b.flux_err_mjy : b.flux_err, unit === "mjy" ? b.chi2_red_mjy : b.chi2_red, b.date_min, b.date_max, b.obs_ids.join(" ")].map(csvCell).join(","));
  return [...head, cols.join(","), ...rows].join("\n") + "\n";
}

/** GET a JSON url (one of the builders above). Stale answers are dropped, the backend's own "detail" is shown as the error, and the returned function cancels. */
/** A number for display; null, undefined and NaN are "n/a" (a failed wavelength lookup reaches the page as null). */
export const fmtNum = (x: number | null | undefined, d = 3): string => (x == null || !isFinite(x) ? "n/a" : Math.abs(x) >= 1e4 || (x !== 0 && Math.abs(x) < 1e-3) ? x.toExponential(2) : x.toFixed(d));

// Fetches an address and reports the answer or the error; returns a function that cancels it.
export function observeUrl<T>(url: string, onData: (v: T) => void, onError: (m: string) => void): () => void {
  const ctl = new AbortController();
  fetch(url, { signal: ctl.signal }).then(async (r) => {
    if (!r.ok) {
      let msg = "The server could not answer. It may be busy or still starting; please try again.";
      try { const j = await r.json(); if (j.detail) msg = typeof j.detail === "string" ? j.detail : "Some of the values sent were not accepted. Check them and try again."; } catch { /* not JSON */ }
      throw new Error(msg);
    }
    return r.json();
  }).then(
    (v) => { if (!ctl.signal.aborted) onData(v as T); },
    (e) => { if (!ctl.signal.aborted) onError(String((e as Error).message)); },
  );
  return () => ctl.abort();
}

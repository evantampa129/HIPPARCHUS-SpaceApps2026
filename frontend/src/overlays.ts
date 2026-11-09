// Pure helpers of the two optional overlays of the pixel viewer (uncertainty map, quality-flag planes). DISPLAY ONLY: every number and every word shown
// comes from GET /explore/pixels/{aid}/epoch/{obs_id}/overlays (backend/hipparchus/overlays.py); nothing here estimates, thresholds or recomputes.
// This file has only type imports, so the unit tests transpile and load it on its own.
import type { EpochOverlays, FlagPlaneOverlay, OverlayGeometry, UncertaintyMap } from "./api";

// Server path of the overlays of one epoch.
export const overlaysPath = (aid: string, obsId: string) => `/explore/pixels/${aid}/epoch/${obsId}/overlays`;

// Labels and notes shown with the uncertainty map and the flag overlay, and the colour map of the former.
export const SIGMA_LABEL = "Uncertainty (1σ) map";
export const FLAG_LABEL = "Quality-flag overlay";
export const SIGMA_DISCLAIMER = "Display of the stored variance (square root), not a measurement and not a calibrated error bar.";
export const SIGMA_CMAP = "viridis";

/** True when every [start, length] pair lies inside a grid of n pixels (a malformed answer is never drawn). */
export function runsValid(runs: number[], n: number): boolean {
  if (!Array.isArray(runs) || runs.length % 2 !== 0) return false;
  for (let k = 0; k < runs.length; k += 2) {
    const s = runs[k], len = runs[k + 1];
    if (!Number.isInteger(s) || !Number.isInteger(len) || s < 0 || len < 1 || s + len > n) return false;
  }
  return true;
}

/** The set of flat (row * nx + column) indices a run list covers; empty for an invalid list. */
export function runIndexSet(runs: number[], nx: number, ny: number): Set<number> {
  const out = new Set<number>();
  if (!runsValid(runs, nx * ny)) return out;
  for (let k = 0; k < runs.length; k += 2) for (let i = runs[k]; i < runs[k] + runs[k + 1]; i++) out.add(i);
  return out;
}

// One flagged pixel by column and row, and whether it lies in the photometry aperture.
export interface FlaggedPixel { i: number; j: number; inAperture: boolean }

/** Pixels of one plane as [column i, row j] with their membership of the photometry aperture (both from the backend's masks). */
export function planePixels(plane: FlagPlaneOverlay, geometry: OverlayGeometry, shape: [number, number]): FlaggedPixel[] {
  const [ny, nx] = shape;
  const ap = runIndexSet(geometry.aperture_runs, nx, ny);
  return [...runIndexSet(plane.runs, nx, ny)].sort((a, b) => a - b).map((k) => ({ i: k % nx, j: Math.floor(k / nx), inAperture: ap.has(k) }));
}

// A number written short: exponent form for very small or large values, else three or four decimals.
const trim = (v: number) => {
  const a = Math.abs(v);
  return a !== 0 && (a < 0.01 || a >= 1e4) ? v.toExponential(2) : v.toFixed(a < 1 ? 4 : a < 100 ? 3 : 1);
};
export const fmtSigma = (v: number | null | undefined) => (v == null || !isFinite(v) ? "no value" : trim(v));

/** The colour limits of the sigma map: the backend's finite minimum and maximum. Null when the map is unavailable. */
export function sigmaScale(u: UncertaintyMap | null | undefined): { lo: number; hi: number } | null {
  if (!u || !u.available || !u.grid || u.min == null || u.max == null) return null;
  return { lo: u.min, hi: u.max };
}

// The caption of the sigma map: colour scale, median and the pixels without a value.
export function sigmaLegend(u: UncertaintyMap): string {
  const parts = [`Colour scale: ${SIGMA_CMAP}, linear, from ${fmtSigma(u.min)} (dark) to ${fmtSigma(u.max)} (bright) ${u.unit}; median ${fmtSigma(u.median)} ${u.unit}.`];
  const missing = u.n_nonfinite + u.n_negative;
  if (missing > 0) parts.push(`${missing} pixel${missing === 1 ? "" : "s"} without a value (shown grey): ${u.n_nonfinite} missing or not finite, ${u.n_negative} with a negative variance.`);
  return parts.join(" ");
}

// How many pixels of a flag plane are set, and where they lie.
export function planeCounts(p: FlagPlaneOverlay, g: OverlayGeometry): string {
  const px = (n: number) => `${n} pixel${n === 1 ? "" : "s"}`;
  if (p.n_set === 0) return "No pixel of this cutout has this flag set.";
  return `${px(p.n_set)} set in the cutout: ${p.n_in_aperture} inside the photometry aperture (r = ${g.aperture_radius_px} px) and ${p.n_in_annulus} in the sky annulus (${g.sky_annulus_px[0]}–${g.sky_annulus_px[1]} px); the rest elsewhere.`;
}

// What the quality rules do with a flag plane, and its label in the list.
export const planeRoleText = (p: FlagPlaneOverlay) =>
  !p.named ? "Not named in the file header."
    : p.role === "reject" ? "The quality rules treat this plane as reject-level when it touches the aperture."
      : p.role === "warning" ? "The quality rules treat this plane as a warning, not a rejection."
        : "The quality rules do not use this plane.";

export const planeOptionLabel = (p: FlagPlaneOverlay) => `${p.name} (bit value ${p.bit}) · ${p.n_set} px`;

/** The plane to select first: the first one with any pixel set, else the first one. */
export function defaultPlane(planes: FlagPlaneOverlay[]): string {
  return (planes.find((p) => p.n_set > 0) ?? planes[0])?.name ?? "";
}

// What the overlay switches and the loaded data currently are.
export interface OverlayState { sigmaOn: boolean; flagOn: boolean; plane: string; data: EpochOverlays | null; loading: boolean; error: string | null }

/** The sentences of the status line (aria-live): what is being shown, or why nothing is. Empty when no overlay is on. */
export function overlayStatus(s: OverlayState): string {
  if (!s.sigmaOn && !s.flagOn) return "";
  if (s.error) return `Overlay data unavailable (${s.error}).`;
  if (s.loading || !s.data) return "Loading overlay data…";
  const out: string[] = [];
  if (s.sigmaOn) {
    const u = s.data.uncertainty;
    out.push(u.available ? `Showing the stored 1σ uncertainty, ${fmtSigma(u.min)} to ${fmtSigma(u.max)} ${u.unit}. ${SIGMA_DISCLAIMER}` : (u.message ?? "No uncertainty map is available for this epoch."));
  }
  if (s.flagOn) {
    const f = s.data.flags;
    const p = f.planes.find((q) => q.name === s.plane);
    if (!f.available) out.push(f.message ?? "Flag planes are not available for this epoch.");
    else if (f.planes.length === 0) out.push(f.message ?? "The file names no flag plane.");
    else if (!p) out.push("Choose a flag plane.");
    else out.push(p.n_set === 0 ? `${p.name}: no pixel is set; nothing is outlined.` : `${p.name}: ${p.n_set} pixel${p.n_set === 1 ? "" : "s"} outlined, ${p.n_in_aperture} of them inside the aperture.`);
  }
  return out.join(" ");
}

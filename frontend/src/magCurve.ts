// HIPPARCHUS: the light curve in AB magnitudes (y axis inverted: brighter is up). DISPLAY ONLY: every flux is the one the pairs already hold (series.ts), the
// magnitudes come from magnitude.ts, and the flagged epochs are those the analysis already marked as not usable. Nothing is measured here.
import { abMag, apertureMicroJy, floorMag, sigmaMag } from "./magnitude";
import { lightCurve, mjdDate } from "./series";

// Shapes of the epochs and pairs this module reads, and of the curve it returns.
interface E { obs_id: string; mjd: number; date_obs: string; wavelength_um: number; bandwidth_um?: number; usable: boolean; issues?: { code: string; message?: string }[] }
interface Ph { flux: number; flux_err: number }
interface Pr { a: string; b: string; flux_a: Ph; flux_b: Ph; sr_per_pixel?: number | null; calibration_floor?: number | null; flux_ratio?: number | null; significance?: number | null }
export interface MagPoint { id: string; mjd: number; date: string; m: number; err: number | null }
export interface FlaggedEpoch { id: string; mjd: number; date: string; reason: string }
export interface MagCurve { points: MagPoint[]; flagged: FlaggedEpoch[]; floor: number | null; lam: string; first: string; last: string }

// True for a finite number.
const ok = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

/** Null when the light curve has fewer than two epochs or the pixel size (needed for an AB magnitude) is missing. */
export function magCurve(epochs: E[], pairs: Pr[], shown: { a: string; b: string } | null): MagCurve | null {
  const lc = lightCurve(epochs, pairs, shown);
  if (!lc) return null;
  const sr = pairs.map((p) => p.sr_per_pixel).find((v) => ok(v) && v > 0) ?? null;
  const points: MagPoint[] = [];
  for (const q of lc.points) {
    const m = abMag(apertureMicroJy(q.y, sr));
    if (m === null) continue;
    points.push({ id: q.id, mjd: q.mjd, date: mjdDate(q.mjd), m, err: q.err !== null ? sigmaMag(q.err, q.y) : null });
  }
  if (points.length < 2) return null;
  const lo = lc.lamMin, hi = lc.lamMax;
  const flagged = epochs.filter((e) => !e.usable && e.wavelength_um >= lo - (e.bandwidth_um ?? 0) && e.wavelength_um <= hi + (e.bandwidth_um ?? 0))
    .map((e) => ({ id: e.obs_id, mjd: e.mjd, date: mjdDate(e.mjd), reason: (e.issues ?? []).map((i) => i.code.replace(/_/g, " ").replace("nan pixels", "pixels with no data (NaN)")).join("; ") || "not usable" }));
  const lam = hi - lo < 0.01 ? `${lo.toFixed(2)} µm` : `${lo.toFixed(2)} to ${hi.toFixed(2)} µm`;
  return { points, flagged, floor: floorMag(lc.floor), lam, first: lc.first, last: lc.last };
}

/** Round tick values between lo and hi. */
export function ticks(lo: number, hi: number, n = 4): number[] {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / n, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
  const step = (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * p;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

/** The y range in magnitudes (padded by the errors and the floor band) and a function placing a magnitude on a height: smaller magnitude (brighter) is nearer the top. */
export function yScale(c: MagCurve, top: number, bottom: number): { mMin: number; mMax: number; y: (m: number) => number; ticks: number[] } {
  const half = c.floor ?? 0;
  const mid = [...c.points].map((p) => p.m).sort((a, b) => a - b)[Math.floor(c.points.length / 2)];
  const lo = Math.min(...c.points.map((p) => p.m - (p.err ?? 0)), mid - half), hi = Math.max(...c.points.map((p) => p.m + (p.err ?? 0)), mid + half);
  const pad = (hi - lo || 0.1) * 0.1, mMin = lo - pad, mMax = hi + pad;
  return { mMin, mMax, y: (m) => top + ((m - mMin) / (mMax - mMin)) * (bottom - top), ticks: ticks(mMin, mMax) };
}

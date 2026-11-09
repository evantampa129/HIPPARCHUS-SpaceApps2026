// Data of the two time charts (flux against time, wavelength against time). DISPLAY ONLY: every value is one the analysis already holds, nothing is re-measured here.
// No imports, so the unit tests transpile and load this file alone.

// One chart point, and the parts of an epoch and a pair that the series read.
export interface SeriesPoint { id: string; mjd: number; y: number; err: number | null; usable: boolean; label: string }
interface E { obs_id: string; mjd: number; date_obs: string; wavelength_um: number; usable: boolean }
interface Ph { flux: number; flux_err: number }
interface Pr { a: string; b: string; flux_a: Ph; flux_b: Ph }

/** Wavelength of every epoch against its date; rejected epochs stay on the chart, marked as such. */
export function wavelengthSeries(epochs: E[]): SeriesPoint[] {
  return epochs.map((e) => ({ id: e.obs_id, mjd: e.mjd, y: e.wavelength_um, err: null, usable: e.usable,
    label: `${e.obs_id}, ${e.date_obs.slice(0, 10)}, ${e.wavelength_um.toFixed(3)} µm, ${e.usable ? "usable" : "rejected"}` }));
}

/** Aperture flux of every epoch that is part of a valid pair: the mean over the pairs that hold it (the epochs of a pair are measured on one grid, so the
 *  value can differ a little from pair to pair), with the largest of their errors. An epoch in no valid pair has no flux here and is not drawn. */
export function fluxSeries(epochs: E[], pairs: Pr[]): SeriesPoint[] {
  const acc = new Map<string, { v: number[]; e: number[] }>();
  const add = (id: string, p: Ph) => { const s = acc.get(id) ?? { v: [], e: [] }; s.v.push(p.flux); s.e.push(p.flux_err); acc.set(id, s); };
  for (const p of pairs) { add(p.a, p.flux_a); add(p.b, p.flux_b); }
  const out: SeriesPoint[] = [];
  for (const e of epochs) {
    const s = acc.get(e.obs_id);
    if (!s) continue;
    const y = s.v.reduce((x, z) => x + z, 0) / s.v.length;
    out.push({ id: e.obs_id, mjd: e.mjd, y, err: Math.max(...s.e), usable: e.usable,
      label: `${e.obs_id}, ${e.date_obs.slice(0, 10)}, flux ${y.toPrecision(4)} (MJy/sr summed over aperture pixels), ${e.wavelength_um.toFixed(3)} µm, in ${s.v.length} valid ${s.v.length === 1 ? "pair" : "pairs"}` });
  }
  return out;
}

/** The calendar date (YYYY-MM-DD, UTC) of a modified Julian date: MJD 40587 is 1970-01-01. */
export const mjdDate = (mjd: number): string => new Date(Math.round((mjd - 40587) * 86400000)).toISOString().slice(0, 10);

// The extra shapes of the light curve: the curve itself, and the epochs and pairs it reads.
interface EW extends E { wavelength_um: number }
interface PrF extends Pr { significance?: number | null; calibration_floor?: number | null; flux_ratio?: number | null }
export interface LightCurve { points: SeriesPoint[]; lamMin: number; lamMax: number; floor: number | null; first: string; last: string }

/** "Brightness over time" for one result: the epochs that sit in a valid pair with the shown pair's two epochs (the pair rule already
 *  keeps those at the same wavelength), with the flux and error the pairs already hold. Nothing is measured here. Null when fewer than two such epochs exist. */
export function lightCurve(epochs: EW[], pairs: PrF[], shown: { a: string; b: string } | null): LightCurve | null {
  if (!shown) return null;
  const keep = new Set<string>([shown.a, shown.b]);
  for (const p of pairs) { if (p.a === shown.a || p.a === shown.b) keep.add(p.b); if (p.b === shown.a || p.b === shown.b) keep.add(p.a); }
  const mine = pairs.filter((p) => keep.has(p.a) && keep.has(p.b));
  const eps = epochs.filter((e) => keep.has(e.obs_id));
  const points = fluxSeries(eps, mine).filter((q) => Number.isFinite(q.y)).sort((a, b) => a.mjd - b.mjd);
  if (points.length < 2) return null;
  const lam = eps.filter((e) => points.some((q) => q.id === e.obs_id)).map((e) => e.wavelength_um);
  const floors = mine.map((p) => p.calibration_floor).filter((x): x is number => x != null && Number.isFinite(x));
  return { points, lamMin: Math.min(...lam), lamMax: Math.max(...lam), floor: floors.length ? floors[0] : null, first: mjdDate(points[0].mjd), last: mjdDate(points[points.length - 1].mjd) };
}

// The mapping from data to drawing coordinates, with the tick values and the limits.
export interface Frame { x: (mjd: number) => number; y: (v: number) => number; xTicks: number[]; yTicks: number[]; yMin: number; yMax: number; xMin: number; xMax: number }

// Round tick values between lo and hi, about n of them.
const niceTicks = (lo: number, hi: number, n = 4): number[] => {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / n, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
  const step = (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * p;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : v);
  return out;
};

/** The mapping from data to a W×H drawing with a margin, y padded by 8 % (and by the error bars) so no point sits on the edge. Null when there is nothing to draw. */
export function frame(points: SeriesPoint[], W: number, H: number, m: { l: number; r: number; t: number; b: number }, xCount = 4): Frame | null {
  if (points.length === 0) return null;
  const xs = points.map((p) => p.mjd);
  const lo = Math.min(...points.map((p) => p.y - (p.err ?? 0))), hi = Math.max(...points.map((p) => p.y + (p.err ?? 0)));
  const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
  // With the axis ending at the data's own padding, the lowest points sat below the lowest labelled line and looked cut off.
  // The axis now ends on labelled lines: the lowest and highest points are always between two gridlines.
  const step0 = niceTicks(lo - pad, hi + pad, 4);
  const step = step0.length > 1 ? step0[1] - step0[0] : 0;
  const yMin = step > 0 ? Math.floor((lo - pad) / step + 1e-9) * step : lo - pad;
  const yMax = step > 0 ? Math.ceil((hi + pad) / step - 1e-9) * step : hi + pad;
  const xMin = Math.min(...xs), xMax = Math.max(...xs);
  const xs0 = xMax > xMin ? xMin : xMin - 0.5, xs1 = xMax > xMin ? xMax : xMax + 0.5;
  return {
    x: (v) => m.l + ((v - xs0) / (xs1 - xs0)) * (W - m.l - m.r),
    y: (v) => H - m.b - ((v - yMin) / (yMax - yMin)) * (H - m.t - m.b),
    xTicks: niceTicks(xs0, xs1, xCount), yTicks: niceTicks(yMin, yMax, 4), yMin, yMax, xMin: xs0, xMax: xs1,
  };
}


/** Vertical offsets (in pixels, 0 = the axis) that keep dots from overlapping: a dot goes to the first row (0, -1, +1, -2, +2, ...) where no dot already placed in that row is
 *  closer than `minDx` horizontally. Every dot keeps its own x; `rows` is the number of rows used. */
export function beeswarm(xs: number[], minDx: number, rowPx: number): { offsets: number[]; rows: number } {
  const rowsX: number[][] = [];
  const offsets = xs.map(() => 0);
  const order = xs.map((_, i) => i).sort((a, b) => xs[a] - xs[b]);
  for (const i of order) {
    let k = 0;
    for (;; k++) {
      const row = rowsX[k] ?? (rowsX[k] = []);
      if (row.every((x) => Math.abs(x - xs[i]) >= minDx)) { row.push(xs[i]); break; }
    }
    offsets[i] = (k % 2 === 0 ? -k / 2 : (k + 1) / 2) * rowPx + 0;   // + 0 turns -0 into 0
  }
  return { offsets, rows: rowsX.length };
}

/** An axis label broken into lines of at most `max` characters (at spaces), so a long label such as "aperture flux (MJy/sr summed over aperture pixels)" fits along the axis
 *  instead of running off the chart (it was once cut at "...aperture pi"). A single word longer than `max` stays whole. */
export function wrapLabel(label: string, max: number): string[] {
  const lines: string[] = [];
  let cur = "";
  for (const word of label.split(/\s+/).filter(Boolean)) {
    if (cur && cur.length + 1 + word.length > max) { lines.push(cur); cur = word; }
    else cur = cur ? `${cur} ${word}` : word;
  }
  if (cur) lines.push(cur);
  return lines;
}

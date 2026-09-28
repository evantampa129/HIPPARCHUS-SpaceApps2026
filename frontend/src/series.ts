// Data of the two time charts (flux against time, wavelength against time). DISPLAY ONLY: every value is one the analysis already holds, nothing is re-measured here.
// No imports, so the unit tests transpile and load this file alone.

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
      label: `${e.obs_id}, ${e.date_obs.slice(0, 10)}, flux ${y.toPrecision(4)} (image units), ${e.wavelength_um.toFixed(3)} µm, in ${s.v.length} valid ${s.v.length === 1 ? "pair" : "pairs"}` });
  }
  return out;
}

export interface Frame { x: (mjd: number) => number; y: (v: number) => number; xTicks: number[]; yTicks: number[]; yMin: number; yMax: number; xMin: number; xMax: number }

const niceTicks = (lo: number, hi: number, n = 4): number[] => {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / n, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
  const step = (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * p;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : v);
  return out;
};

/** The mapping from data to a W×H drawing with a margin, y padded by 8 % (and by the error bars) so no point sits on the edge. Null when there is nothing to draw. */
export function frame(points: SeriesPoint[], W: number, H: number, m: { l: number; r: number; t: number; b: number }): Frame | null {
  if (points.length === 0) return null;
  const xs = points.map((p) => p.mjd);
  const lo = Math.min(...points.map((p) => p.y - (p.err ?? 0))), hi = Math.max(...points.map((p) => p.y + (p.err ?? 0)));
  const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
  const yMin = lo - pad, yMax = hi + pad;
  const xMin = Math.min(...xs), xMax = Math.max(...xs);
  const xs0 = xMax > xMin ? xMin : xMin - 0.5, xs1 = xMax > xMin ? xMax : xMax + 0.5;
  return {
    x: (v) => m.l + ((v - xs0) / (xs1 - xs0)) * (W - m.l - m.r),
    y: (v) => H - m.b - ((v - yMin) / (yMax - yMin)) * (H - m.t - m.b),
    xTicks: niceTicks(xs0, xs1, 4), yTicks: niceTicks(yMin, yMax, 4), yMin, yMax, xMin: xs0, xMax: xs1,
  };
}

// HIPPARCHUS: "Listen": the light curve as sound. Import-free so node can test it. The plan is a list of events in time; a separate component plays it with Web Audio.
// Brighter is a higher note; a photo that was not used is a soft click at its place in time. Nothing is measured here.
// One light-curve point (date and magnitude), one sound event, and the length and pitch limits.
export interface ListenPoint { mjd: number; m: number }
export interface ListenEvent { t: number; kind: "tone" | "click"; freq?: number }
export const MIN_SECONDS = 10, MAX_SECONDS = 20, LOW_HZ = 220, HIGH_HZ = 880;

/** Total length: half a second per point, never under 10 s or over 20 s. */
export const totalSeconds = (n: number): number => Math.min(MAX_SECONDS, Math.max(MIN_SECONDS, n * 0.5));

/** Brightest (smallest magnitude) maps to HIGH_HZ and faintest to LOW_HZ on a logarithmic (musical) scale. All equal magnitudes give the middle note. */
export function freqOf(m: number, mMin: number, mMax: number): number {
  const u = mMax > mMin ? (mMax - m) / (mMax - mMin) : 0.5;
  return LOW_HZ * Math.pow(HIGH_HZ / LOW_HZ, Math.min(1, Math.max(0, u)));
}

// The list of tones (one per point) and clicks (one per unused photo) spread over the playing time; null with fewer than two points.
export function listenPlan(points: ListenPoint[], flaggedMjd: number[]): { seconds: number; events: ListenEvent[] } | null {
  if (points.length < 2) return null;
  const all = [...points.map((p) => p.mjd), ...flaggedMjd];
  const t0 = Math.min(...all), t1 = Math.max(...all), span = t1 > t0 ? t1 - t0 : 1;
  const seconds = totalSeconds(points.length);
  const at = (mjd: number) => 0.3 + ((mjd - t0) / span) * (seconds - 0.8);   // a short lead-in, and room for the last note to ring
  const ms = points.map((p) => p.m), mMin = Math.min(...ms), mMax = Math.max(...ms);
  const events: ListenEvent[] = [
    ...points.map((p) => ({ t: at(p.mjd), kind: "tone" as const, freq: freqOf(p.m, mMin, mMax) })),
    ...flaggedMjd.map((v) => ({ t: at(v), kind: "click" as const })),
  ].sort((a, b) => a.t - b.t);
  return { seconds, events };
}

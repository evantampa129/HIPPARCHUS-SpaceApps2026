// HIPPARCHUS: EXPERIMENTAL. The change in magnitude of each compared pair against its wavelength. DISPLAY ONLY: every number is the pair's own (magnitude.ts); nothing is
// measured or fitted here, and no cause is inferred. Pairs are compared at nearly the same wavelength by rule, so each pair sits at one wavelength.
import { pairMagnitudes, type MagPair } from "./magnitude";

export const DM_CAPTION = "Dust passing in front of a star usually dims it more at short wavelengths; a change intrinsic to the star can look different. This plot shows the data, not the cause.";
export const DM_MIN_POINTS = 3;
export const LAM_MIN = 0.75, LAM_MAX = 5;

export interface DmPair extends MagPair { a: string; b: string; dt_days?: number | null; lambda_a_um: number; lambda_b_um: number }
export interface DmPoint { id: string; lam: number; dm: number; err: number | null; floor: number | null; dtDays: number | null }

/** One point per valid pair that has a ratio above zero, sorted by wavelength. */
export function dmPoints(pairs: DmPair[]): DmPoint[] {
  const out: DmPoint[] = [];
  for (const p of pairs) {
    const m = pairMagnitudes(p);
    if (!m) continue;
    const lam = (p.lambda_a_um + p.lambda_b_um) / 2;
    if (!Number.isFinite(lam)) continue;
    out.push({ id: `${p.a}|${p.b}`, lam, dm: m.dm, err: m.dmErr, floor: m.floorCentral, dtDays: typeof p.dt_days === "number" ? p.dt_days : null });
  }
  return out.sort((x, y) => x.lam - y.lam);
}

/** True when there are enough pairs, spread over at least two wavelengths, for the plot to say anything; otherwise the card says so instead of drawing. */
export function enough(points: DmPoint[]): boolean {
  return points.length >= DM_MIN_POINTS && new Set(points.map((p) => p.lam.toFixed(2))).size >= 2;
}

/** The shared floor band half-height in magnitudes: the central floor of the pairs, or null when none is stored. */
export function bandHalf(points: DmPoint[]): number | null {
  const f = points.map((p) => p.floor).filter((x): x is number => x !== null);
  return f.length ? Math.max(...f) : null;
}

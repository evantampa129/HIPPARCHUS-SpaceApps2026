// HIPPARCHUS: EXPERIMENTAL. The change in magnitude of each compared pair against its wavelength. DISPLAY ONLY: every number is the pair's own (magnitude.ts); nothing is
// measured or fitted here, and no cause is inferred. Pairs are compared at nearly the same wavelength by rule, so each pair sits at one wavelength.
import { pairMagnitudes, type MagPair } from "./magnitude";

export const DM_CAPTION = "Dust passing in front of a star usually dims it more at short wavelengths; a change intrinsic to the star can look different. This plot shows the data, not the cause.";
// Fewest points to draw, and the wavelength window in micrometres for the plot.
export const DM_MIN_POINTS = 3;
export const LAM_MIN = 0.75, LAM_MAX = 5;

// One compared pair with its two wavelengths, and one point drawn for it.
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

// Vertical axis of the plot: brighter is up. A brightening is a NEGATIVE change in magnitude, so smaller values sit higher (smaller SVG y).
export const DM_Y_LABEL = "Change in AB magnitude (brighter is up)";
export const dmY = (m: number, yMin: number, yMax: number, top: number, bottom: number): number => top + ((m - yMin) / (yMax - yMin)) * (bottom - top);

/** The shared floor band half-height in magnitudes: the central floor of the pairs, or null when none is stored. */
export function bandHalf(points: DmPoint[]): number | null {
  const f = points.map((p) => p.floor).filter((x): x is number => x !== null);
  return f.length ? Math.max(...f) : null;
}

/** The points of ONE time gap at a time. Pairs are grouped by their days apart, each group spanning at most GAP_TOLERANCE_DAYS from its smallest value (so 182, 184 and 188 days are one group);
 *  pairs with no stored time gap are never drawn and are counted instead. */
export const GAP_TOLERANCE_DAYS = 10;
export interface Baseline { days: number; maxDays: number; label: string; points: DmPoint[] }
// Text of a time gap: one value, or the low and high ends of a group.
export const gapLabel = (lo: number, hi: number): string => (lo === hi ? `${lo} ${lo === 1 ? "day" : "days"}` : `${lo}\u2013${hi} days`);
export function baselines(points: DmPoint[]): { groups: Baseline[]; noGap: number } {
  const timed = points.filter((p) => p.dtDays !== null).sort((a, b) => Math.round(a.dtDays!) - Math.round(b.dtDays!));
  const groups: Baseline[] = [];
  for (const p of timed) {
    const d = Math.round(p.dtDays!), g = groups[groups.length - 1];
    if (g && d - g.days <= GAP_TOLERANCE_DAYS) { g.points.push(p); g.maxDays = d; g.label = gapLabel(g.days, d); }
    else groups.push({ days: d, maxDays: d, label: gapLabel(d, d), points: [p] });
  }
  return { groups: groups.sort((a, b) => b.points.length - a.points.length || a.days - b.days), noGap: points.length - timed.length };
}
/** The group to draw first. The group holding the headline pair (id "a|b") if it has enough points; otherwise the largest group that has enough, and `fellBack` says so. Null when no group has enough. */
export function defaultBaseline(groups: Baseline[], headlineId: string | null): { group: Baseline; fellBack: boolean; headlineLabel: string | null } | null {
  const head = headlineId === null ? undefined : groups.find((g) => g.points.some((p) => p.id === headlineId));
  if (head && enough(head.points)) return { group: head, fellBack: false, headlineLabel: head.label };
  const ok = groups.find((g) => enough(g.points));
  return ok ? { group: ok, fellBack: !!head, headlineLabel: head?.label ?? null } : null;
}
/** The wavelength range of the drawn points with a small margin (a tenth of the span, at least 0.1 µm), never below 0. */
export function lamRange(points: DmPoint[]): [number, number] {
  const lo = Math.min(...points.map((p) => p.lam)), hi = Math.max(...points.map((p) => p.lam));
  const pad = Math.max(0.1, (hi - lo) * 0.1);
  return [Math.max(0, lo - pad), hi + pad];
}
// Captions under the plot: the group drawn, and the fall-back to another group.
export const spanCaption = (label: string, n: number): string => `Drawn: ${n} pair${n === 1 ? "" : "s"} with the same time gap, ${label}, between the two photos.`;
export const fallbackCaption = (headlineLabel: string, label: string, n: number): string => `The time gap of the headline pair (${headlineLabel}) has too few pairs; showing ${label} (${n} pairs).`;

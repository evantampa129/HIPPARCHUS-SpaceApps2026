// Plain words for the Explore screens (owner, 2026-12-14): "photo" for exposure, "brighter or fainter" for the flux ratio, no Greek letters.
// Technical terms stay in Science mode and behind "How do we know?". Every number here is one the analysis or the stored evidence already holds.
import type { Analysis, Pair } from "./api";
import type { ChipKind } from "./Chip";
import cases from "./homeCases.json";

export const PLAIN_SENTENCES = cases.plain as Record<string, string>;
export const TOUR_BLIND = cases.tour.blind as {
  variables_total: number; variables_refused: number; steady_flagged: number; steady_n: number; steady_flagged_with_calibration: number; overall: string; evidence: string; doc: string;
};

/** How far the pair's control star moved from 1, in whole percent (the number the control-star line shows). */
export const controlPercent = (p: Pair): number => (p.control_star ? Math.round(Math.abs(p.control_star.ratio - 1) * 100) : 0);

/** The one sentence at the top of an Explore result. */
export function plainAnswer(name: string, kind: ChipKind, p: Pair | null, r: Pick<Analysis, "comparisons">): string {
  if (kind === "refused") return `We cannot compare the photos of ${name} fairly, so we say nothing about the star.`;
  if (kind === "notsig" || !p || p.flux_ratio == null) return `${name}: the photos show no clear change.`;
  const up = p.flux_ratio >= 1;
  const times = up ? p.flux_ratio : 1 / p.flux_ratio;
  const n = r.comparisons.length;
  if (kind === "likely") return `${name} looks about ${times.toFixed(1)} times ${up ? "brighter" : "fainter"}, but a comparison star also changed by about ${controlPercent(p.control_star ? p : [...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0)).find((c) => c.control_star) ?? p)}%, so we do not call it confirmed.`;
  return `${name} got ${times.toFixed(2)} times ${up ? "brighter" : "fainter"} in ${Math.round(p.dt_days)} days, at one infrared colour.${n > 1 ? ` We looked at ${n} pairs of photos.` : ""}`;
}

/** Before and after as two bars on one scale (the longer bar is 100%). before = 1 by definition of the ratio. */
export function brightnessBars(p: Pair | null): { before: number; after: number } | null {
  if (!p || p.flux_ratio == null || !(p.flux_ratio > 0)) return null;
  const hi = Math.max(1, p.flux_ratio);
  return { before: 100 / hi, after: (100 * p.flux_ratio) / hi };
}

/** Plain sentence for the one-line answer of a refused or quiet run (no jargon). */
export function plainCount(r: Pick<Analysis, "comparisons" | "n_epochs" | "n_usable">, kind: ChipKind): string {
  const n = r.comparisons.length;
  if (kind === "refused") return r.n_usable === 0 ? "None of the photos passed our quality checks." : "No two photos can be compared fairly.";
  if (kind === "notsig") return `We could compare ${n} pairs of photos. None changed clearly.`;
  return `We could compare ${n} pairs of photos.`;
}

/** Plain words for a failed request: what happened and what to do next. The server's own message stays behind a button. */
export function plainError(msg: string): { what: string; next: string } {
  if (/rate|too many|limit|capacity|busy|429|503/i.test(msg)) return { what: "The server is busy or you reached a limit for now.", next: "Wait a minute, or open a ready example below." };
  if (/IRSA|archive|502|504|timed? ?out|Failed to fetch|NetworkError/i.test(msg)) return { what: "The NASA photo archive did not answer.", next: "Try again in a minute, or open a ready example below." };
  if (/resolve|not found|unknown name|no such/i.test(msg)) return { what: "We could not find a star with that name.", next: "Check the spelling, or pick a star from the list." };
  return { what: "Something went wrong.", next: "Try again, or open a ready example below." };
}

/** The two bars with the uncertainty of each (the pair's own flux errors, as a share of the bar). Nothing new is computed: ratio, fluxes and errors are the pair's. */
export function brightnessBarsWithError(p: Pair | null): { before: number; after: number; beforeErr: number; afterErr: number } | null {
  const b = brightnessBars(p);
  if (!b || !p) return null;
  const rel = (ph: { flux: number; flux_err: number }) => (Number.isFinite(ph.flux) && ph.flux !== 0 && Number.isFinite(ph.flux_err) ? Math.abs(ph.flux_err / ph.flux) : 0);
  return { ...b, beforeErr: b.before * rel(p.flux_a), afterErr: b.after * rel(p.flux_b) };
}

/** True when the difference between the two bars is inside the uncertainty: no clear change overall, this pair below the rule, or below it once the central floor is added. */
export function withinNoise(p: Pair | null, kind: ChipKind | null, ruleSigma = 5): boolean {
  if (!p) return true;
  if (kind === "notsig" || kind === "refused") return true;
  if (!p.changed) return true;
  const f = p.significance_with_floor;
  return f != null && Number.isFinite(f) && Math.abs(f) < ruleSigma;
}

/** The sentence under the bars when the difference is within the noise. */
export const NOISE_LINE = "The difference is within the noise.";

/** The detector with the most photos at a position (ties: the lowest id), for the plain "analyse these photos" card; null when there is none. */
export function bestDetector(per: Record<string, number>): { detector: string; n: number } | null {
  const rows = Object.entries(per).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  return rows.length ? { detector: rows[0][0], n: rows[0][1] } : null;
}

// Plain words for the Explore screens (owner, 2026-12-14): "photo" for exposure, "brighter or fainter" for the flux ratio, no Greek letters.
// Technical terms stay in Science mode and behind "How do we know?". Every number here is one the analysis or the stored evidence already holds.
import type { Analysis, Pair } from "./api";
import type { ChipKind } from "./Chip";
import cases from "./homeCases.json";

export const PLAIN_SENTENCES = cases.plain as Record<string, string>;
export const TOUR_BLIND = cases.tour.blind as {
  variables_total: number; variables_refused: number; steady_flagged: number; steady_n: number; steady_flagged_with_calibration: number; overall: string; evidence: string; doc: string;
};

/** The one sentence at the top of an Explore result. */
export function plainAnswer(name: string, kind: ChipKind, p: Pair | null, r: Pick<Analysis, "comparisons">): string {
  if (kind === "refused") return `We cannot compare the photos of ${name} fairly, so we say nothing about the star.`;
  if (kind === "notsig" || !p || p.flux_ratio == null) return `${name}: the photos show no clear change.`;
  const up = p.flux_ratio >= 1;
  const times = up ? p.flux_ratio : 1 / p.flux_ratio;
  const n = r.comparisons.length;
  return `${name} got ${times.toFixed(2)} times ${up ? "brighter" : "fainter"} in ${Math.round(p.dt_days)} days.${n > 1 ? ` We looked at ${n} pairs of photos.` : ""}`;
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

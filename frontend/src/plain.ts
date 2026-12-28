// Plain words for the Explore screens: "photo" for exposure, "brighter or fainter" for the flux ratio, no Greek letters.
// Technical terms stay in Science mode and behind "How do we know?". Every number here is one the analysis or the stored evidence already holds.
import type { Analysis, Pair } from "./api";
import type { ChipKind } from "./Chip";
import cases from "./homeCases.json";

// The same limit as ratioNoiseDominated in noiseNote.ts (no runtime import here); tests/ratioValidity.test.mjs keeps them equal.
const noisy = (a: number | null | undefined, b: number | null | undefined): boolean => [a, b].some((s) => s != null && Number.isFinite(s) && Math.abs(s) < 5);

// Fixed sentences and the blind-test numbers, both read from homeCases.json.
export const PLAIN_SENTENCES = cases.plain as Record<string, string>;
export const TOUR_BLIND = cases.tour.blind as {
  variables_total: number; variables_refused: number; steady_flagged: number; steady_n: number; steady_flagged_with_calibration: number; overall: string; evidence: string; doc: string;
};

/** One-sigma error of the control ratio in whole percent, from its stored ratio and significance (0 when no significance is stored). */
export const controlErrorPercent = (p: Pair): number => (p.control_star && p.control_star.significance ? Math.round((Math.abs(p.control_star.ratio - 1) / Math.abs(p.control_star.significance)) * 100) : 0);

/** How far the pair's control star moved from 1, in whole percent (the number the control-star line shows). */
export const controlPercent = (p: Pair): number => (p.control_star ? Math.round(Math.abs(p.control_star.ratio - 1) * 100) : 0);

/** True when some pair reaches the rule on photon noise alone, every pair carries the central floor, and none passes the rule with it. (No floor on the pairs: false, the old rule applies.) */
export function withinAllowance(r: Pick<Analysis, "comparisons">): boolean {
  const c = r.comparisons;
  if (c.length === 0 || !c.some((p) => p.changed)) return false;
  if (!c.every((p) => p.significance_with_floor != null && Number.isFinite(p.significance_with_floor))) return false;
  return !c.some((p) => Math.abs(p.significance_with_floor as number) >= 5);
}

/** The one sentence at the top of an Explore result. */
export function plainAnswer(name: string, kind: ChipKind, p: Pair | null, r: Pick<Analysis, "comparisons">): string {
  if (kind === "refused") return `We cannot compare the photos of ${name} fairly, so we say nothing about the star.`;
  // RULE CHANGE (owner): a difference that only reaches the rule on photon noise is within the calibration allowance.
  if (kind === "notsig" && withinAllowance(r)) return `${name}: the photos differ clearly on their own noise, but the difference is within the calibration allowance, so we see no clear change.`;
  if (kind === "notsig" || !p || p.flux_ratio == null) return `${name}: the photos show no clear change.`;
  if (noisy(p.snr_a, p.snr_b)) return `${name}: one of the two photos is too faint (S/N below 5) to say how much brighter or fainter it is.`;
  const up = p.flux_ratio >= 1;
  const times = up ? p.flux_ratio : 1 / p.flux_ratio;
  const n = r.comparisons.length;
  if (kind === "likely" && !r.comparisons.some((c) => c.control_check === "outside_floor") && r.comparisons.some((c) => c.significance_with_floor_conservative != null) && !r.comparisons.some((c) => c.significance_with_floor_conservative != null && Math.abs(c.significance_with_floor_conservative) >= 5)) {
    // RULE CHANGE: likely also when the change holds with the central floor but not with the cautious one.
    return `${name} looks ${times.toFixed(1)} times ${up ? "brighter" : "fainter"}. This is not confirmed: it does not hold once the cautious calibration allowance is counted.`;
  }
  if (kind === "likely") {
    // The comparison-star reason is told only for a pair whose OWN comparison star is outside the floor, with that pair's own star; it is never borrowed from another pair.
    const lead = `${name} looks ${times.toFixed(1)} times ${up ? "brighter" : "fainter"}. This is not confirmed.`;
    if (p.control_check === "outside_floor" && p.control_star) return `${lead} A comparison star differs by ${controlPercent(p)}% ± ${controlErrorPercent(p)}%, so the readings may have shifted.`;
    if (p.control_check === "within_floor") return `${lead} The comparison star of this pair agrees, but one in another pair of photos differs, so the readings may have shifted.`;
    return `${lead} This pair has no comparison star to check the readings with.`;
  }
  return `${name} got ${times.toFixed(2)} times ${up ? "brighter" : "fainter"} in ${Math.round(p.dt_days)} days, at one infrared colour.${n > 1 ? ` We looked at ${n} pairs of photos.` : ""}`;
}

/** Before and after as two bars on one scale (the longer bar is 100%). before = 1 by definition of the ratio. */
export function brightnessBars(p: Pair | null): { before: number; after: number } | null {
  if (!p || p.flux_ratio == null || !(p.flux_ratio > 0) || noisy(p.snr_a, p.snr_b)) return null;
  const hi = Math.max(1, p.flux_ratio);
  return { before: 100 / hi, after: (100 * p.flux_ratio) / hi };
}

/** Plain sentence for the one-line answer of a refused or quiet run (no jargon). */
export function plainCount(r: Pick<Analysis, "comparisons" | "n_epochs" | "n_usable">, kind: ChipKind): string {
  const n = r.comparisons.length;
  if (kind === "refused") return r.n_usable === 0 ? "None of the photos passed our quality checks." : "No two photos can be compared fairly.";
  if (kind === "notsig" && withinAllowance(r)) return `We could compare ${n} pairs of photos. Some differ clearly on their own noise, but within the calibration allowance.`;
  if (kind === "notsig") return `We could compare ${n} pairs of photos. None changed clearly.`;
  return `We could compare ${n} pairs of photos.`;
}

/** The closest stored star name to what was typed (at most two edits away after dropping case, spaces and punctuation), else null. */
export function didYouMean(typed: string, names: string[]): string | null {
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
  const a = norm(typed);
  if (a.length < 3) return null;
  const dist = (x: string, y: string) => {
    const d = Array.from({ length: x.length + 1 }, (_, i) => [i, ...Array(y.length).fill(0)]);
    for (let j = 1; j <= y.length; j++) d[0][j] = j;
    for (let i = 1; i <= x.length; i++) for (let j = 1; j <= y.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (x[i - 1] === y[j - 1] ? 0 : 1));
    return d[x.length][y.length];
  };
  let best: string | null = null, bd = 3;
  for (const n of names) { const k = dist(a, norm(n)); if (k < bd && k > 0) { bd = k; best = n; } }
  return best;
}

/** Plain words for a failed request: what happened and what to do next. The server's own message stays behind a button. */
const CODE_TEXT: Record<string, { what: string; next: string }> = {
  name_lookup_disabled: { what: "This demo cannot look up star names here.", next: "Try one of the three stars above." },
  name_lookup_budget: { what: "The name service has reached its limit for today.", next: "Try one of the three stars above, or come back tomorrow." },
  not_found: { what: "We could not find a star with that name.", next: "Check the spelling, or try one of the three stars above." },
  name_service_down: { what: "The star-name service did not answer.", next: "Try again in a minute, or try one of the three stars above." },
  bad_name: { what: "That name has characters we cannot use.", next: "Use letters, numbers and spaces, or try one of the three stars above." },
  stored_only: { what: "This server only has the three stored stars.", next: "Open one of the three stars above." },
  offline: { what: "This server only has the three stored stars.", next: "Open one of the three stars above." },
  stored_unavailable: { what: "The stored result is not available on this server.", next: "Run the position live instead, or open one of the three stars above." },
  fov_unavailable: { what: "This server cannot make photos of that size.", next: "Use the default size, or open one of the three stars above." },
  archive_down: { what: "The NASA photo archive did not answer.", next: "Try again in a minute, or open a ready example below." },
  download_failed: { what: "The pictures of this position could not be downloaded just now.", next: "Try again in a minute, or open a ready example below." },
  rate_limited: { what: "You reached a limit for now.", next: "Wait a minute, or open a ready example below." },
  request_running: { what: "Another request is still running.", next: "Wait for it to finish, then try again." },
  server_busy: { what: "The server is busy.", next: "Wait a minute, or open a ready example below." },
  daily_limit: { what: "The live searches for today are used up.", next: "Open one of the three stars above." },
  analysis_timeout: { what: "That took too long and was stopped.", next: "Try again, or open one of the three stars above." },
};
// Plain words for a failed request; the server's code decides the cause when it sends one.
export function plainError(msg: string, code?: string | null): { what: string; next: string } {
  // The server's own code decides the cause when it sends one; the wording of the message is the fallback.
  const e = (code && CODE_TEXT[code]) || plainErrorBase(msg);
  const m = msg.match(/Did you mean "([^"]+)"\?/);
  return m ? { ...e, next: `${e.next} Did you mean ${m[1]}?` } : e;
}
// Fallback: guess the cause from the wording of the message.
function plainErrorBase(msg: string): { what: string; next: string } {
  // Each cause gets its own sentence, and "the list" is always "the three stars above" (there is no list, only three cards).
  if (/Name resolution|Sesame|name (look ?up|resolution).{0,30}disabled/i.test(msg)) return { what: "This demo cannot look up star names here.", next: "Try one of the three stars above." };
  if (/stored.?only|only (has|holds) the three stored|not stored here|needs a live archive request/i.test(msg)) return { what: "This server only has the three stored stars.", next: "Open one of the three stars above." };
  if (/no (spherex )?(exposures?|photos?|observations?)|not covered|no coverage/i.test(msg)) return { what: "SPHEREx has no photos of this spot yet.", next: "Try another star, or open one of the three stars above." };
  if (/too few|at least two|fewer than two|only one (epoch|photo)/i.test(msg)) return { what: "There are too few photos of this star to compare.", next: "Try another star, or open one of the three stars above." };
  if (/rate|too many|limit|capacity|busy|429|503/i.test(msg)) return { what: "The server is busy or you reached a limit for now.", next: "Wait a minute, or open a ready example below." };
  if (/IRSA|archive|502|504|timed? ?out|Failed to fetch|NetworkError/i.test(msg)) return { what: "The NASA photo archive did not answer.", next: "Try again in a minute, or open a ready example below." };
  if (/resolve|not found|unknown name|no such/i.test(msg)) return { what: "We could not find a star with that name.", next: "Check the spelling, or try one of the three stars above." };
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

/** What a name search does after the archive has listed the photos at the resolved position: analyse with the detector that covers it, or say plainly that SPHEREx has no photo there. */
export function nameSearchPlan(per: Record<string, number>, name: string): { detector: string; n: number; message: null } | { detector: null; n: 0; message: string } {
  const best = bestDetector(per);
  if (best) return { ...best, message: null };
  return { detector: null, n: 0, message: `SPHEREx has no photo of ${name} in the data we can search, so nothing can be compared. This does not say anything about the star; it was not in the part of the sky SPHEREx covered in these releases.` };
}

/** The detector with the most photos at a position (ties: the lowest id), for the plain "analyse these photos" card; null when there is none. */
export function bestDetector(per: Record<string, number>): { detector: string; n: number } | null {
  const rows = Object.entries(per).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  return rows.length ? { detector: rows[0][0], n: rows[0][1] } : null;
}

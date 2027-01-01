// The verdict chip of a whole run, as a pure function of its pairs (display only; no threshold, no method, no measurement is changed here).
// RULE CHANGE: "Changed" and "Likely changed" are shown only when at least one valid pair still passes the 5-sigma rule once the CENTRAL
// calibration floor (2.3%) is counted. When pairs reach 5 sigma on photon noise alone and none passes the central floor, the chip is "No clear change" and the
// plain sentence says the difference is within the calibration allowance. Reason: WASP-18, a stable star, was called "Likely changed" with 0 pairs passing any floor.
import type { Analysis, Pair } from "./api";
import type { ChipKind } from "./Chip";
import { withinAllowance } from "./plain";
export { withinAllowance };

/** The pair shown first: the strongest valid comparison. */
export const headlinePair = (r: Pick<Analysis, "comparisons">): Pair | null =>
  [...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0] ?? null;

/**
 * The verdict of the whole run: ONE display rule for every target, live and stored (mirrored in backend/hipparchus/display_verdict.py; both are tested against
 * frontend/tests/fixtures/verdict_rule_cases.json).
 * RULE CHANGE: "Changed" only if at least one valid pair passes 5 sigma with the CONSERVATIVE floor AND the comparison star of that pair agrees
 * (within its floor); "Likely changed" if a pair passes with the CENTRAL floor but not both of those; otherwise "No clear change". Refused when no pair can be compared.
 * Pairs without any floor number (legacy stored evidence) keep the earlier rule: changed, or likely when the comparison star moved by more than the floor.
 * Display only: no threshold, no method, no measurement changes.
 */
export function runVerdict(r: Pick<Analysis, "comparisons">): ChipKind {
  const c = r.comparisons;
  if (c.length === 0) return "refused";
  if (!c.some((p) => p.changed)) return "notsig";
  const has = (v: number | null | undefined): v is number => v != null && Number.isFinite(v);
  if (!c.some((p) => has(p.significance_with_floor) || has(p.significance_with_floor_conservative))) {
    return headlinePair(r)?.control_check === "outside_floor" ? "likely" : "changed";
  }
  const passCentral = (p: Pair) => has(p.significance_with_floor) && Math.abs(p.significance_with_floor) >= 5;
  const passCons = (p: Pair) => has(p.significance_with_floor_conservative) && Math.abs(p.significance_with_floor_conservative) >= 5;
  if (c.some((p) => passCons(p) && p.control_check === "within_floor")) return "changed";
  if (c.some(passCentral)) return "likely";
  return "notsig";
}

/** Why a "likely" chip is not "changed": the comparison star does not agree for a pair that passes the cautious floor ("control"), or no pair passes the cautious floor ("cautious"). */
export function likelyBecause(r: Pick<Analysis, "comparisons">): "control" | "cautious" {
  const passCons = r.comparisons.some((p) => p.significance_with_floor_conservative != null && Math.abs(p.significance_with_floor_conservative) >= 5);
  const anyFloor = r.comparisons.some((p) => p.significance_with_floor_conservative != null);
  return passCons || !anyFloor ? "control" : "cautious";
}

/** A pair picked from the list gets ITS OWN verdict and reason (the same display rule applied to that pair alone), never the sentence of the run's headline pair. */
export function pairView(r: Pick<Analysis, "comparisons">, p: Pair | null, kind: ChipKind | null): { pkind: ChipKind | null; pr: Pick<Analysis, "comparisons">; single: boolean } {
  // The pair on screen, the headline pair included, gets its own verdict and reason; the run's chip and title keep the run-level verdict.
  // A headline pair whose own verdict equals the run's keeps the run-level sentences and counts; one that differs is explained on its own.
  const picked = !!p && !!kind && kind !== "refused" && (p.pair_id !== headlinePair(r)?.pair_id || runVerdict({ comparisons: [p] }) !== kind);
  return picked ? { pkind: runVerdict({ comparisons: [p!] }), pr: { comparisons: [p!] }, single: true } : { pkind: kind, pr: r, single: false };
}


/** The control of the strongest qualifying pair supplies its own uncertainty. */
export function controlOutsideFloor(r: Pick<Analysis, "comparisons">): Pair | undefined {
  return r.comparisons.filter(c => c.control_star && c.control_check === "outside_floor")
    .sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0];
}

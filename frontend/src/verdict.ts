// The verdict chip of a whole run, as a pure function of its pairs (display only; no threshold, no method, no measurement is changed here).
// RULE CHANGE (owner 2026-12-16): "Changed" and "Likely changed" are shown only when at least one valid pair still passes the 5-sigma rule once the CENTRAL
// calibration floor (2.3%) is counted. When pairs reach 5 sigma on photon noise alone and none passes the central floor, the chip is "No clear change" and the
// plain sentence says the difference is within the calibration allowance. Reason: WASP-18, a stable star, was called "Likely changed" with 0 pairs passing any floor.
import type { Analysis, Pair } from "./api";
import type { ChipKind } from "./Chip";
import { withinAllowance } from "./plain";
export { withinAllowance };

/** The pair shown first: the strongest valid comparison. */
export const headlinePair = (r: Pick<Analysis, "comparisons">): Pair | null =>
  [...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0] ?? null;

/** The verdict of the whole run: refused when no pair can be compared; no clear change when no pair reaches the rule, or none passes it with the central floor; else changed, or likely when the control star of the strongest pair moved by more than the floor. */
export function runVerdict(r: Pick<Analysis, "comparisons">): ChipKind {
  if (r.comparisons.length === 0) return "refused";
  if (!r.comparisons.some((c) => c.changed)) return "notsig";
  if (withinAllowance(r)) return "notsig";
  // Control-star rule (calibration.ts): when the control star of the strongest pair moved by more than the calibration floor, the change is likely, not confirmed.
  return headlinePair(r)?.control_check === "outside_floor" ? "likely" : "changed";
}

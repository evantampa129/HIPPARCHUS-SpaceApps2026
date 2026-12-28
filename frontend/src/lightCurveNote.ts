// The clause of the light-curve caption about the change. It speaks for the pair on screen: the verdict and reason passed in are that pair's own (verdict.ts pairView).
import type { Analysis, Pair } from "./api";
import type { ChipKind } from "./Chip";
import { ratioNoiseDominated } from "./noiseNote";
import { likelyBecause } from "./verdict";

export function lightCurveChange(p: Pair | null, pkind: ChipKind, pr: Pick<Analysis, "comparisons">): string {
  const times = p?.flux_ratio != null ? (p.flux_ratio >= 1 ? p.flux_ratio : 1 / p.flux_ratio).toFixed(2) : "";
  const dir = p?.flux_ratio != null && p.flux_ratio >= 1 ? "brighter" : "fainter";
  if (ratioNoiseDominated(p?.snr_a, p?.snr_b) && (pkind === "changed" || pkind === "likely")) return "the ratio of its brightest pair is dominated by noise";
  if (p?.flux_ratio == null) return "there is no clear change";
  if (pkind === "changed") return `the change is ×${times} ${dir}`;
  // A likely change is never written as a plain "the change is": a calibration shift cannot be ruled out and it is not confirmed.
  // A pair that fails the cautious floor is not called "likely"; the caption follows the chip.
  if (pkind === "likely" && likelyBecause(pr) === "cautious") return `×${times} ${dir} in this pair, not significant once the cautious calibration allowance is counted${p.significance_with_floor_conservative != null ? ` (${Math.abs(p.significance_with_floor_conservative).toFixed(1)}σ)` : ""}: not confirmed`;
  if (pkind === "likely") return `the likely change is ×${times} ${dir}, not confirmed`;
  return "there is no clear change";
}

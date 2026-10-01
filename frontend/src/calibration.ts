// The sentences about a pair's significance, its control star and low signal. No imports, so the tests load it on their own.
// "Stable" is said only when the control star lies within the calibration floor measured from the stored control stars;
// a change without a control star says its calibration was not checked; a source detected at S/N < 3 is "barely detected", never "no change".

export interface PairNumbers {
  significance: number | null; changed: boolean;
  significance_with_floor?: number | null; calibration_floor?: number | null;
  control_star: { ratio: number; significance: number | null } | null;
  control_check?: "within_floor" | "outside_floor" | "no_control_star" | "floor_unknown";
  snr_a?: number | null; snr_b?: number | null; barely_detected?: boolean;
}

const f1 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "n/a" : x.toFixed(1));
const pct = (x: number) => `${(100 * x).toFixed(1)}%`;

export function verdictLine(p: PairNumbers): { tone: "bad" | "ok" | "warn"; text: string } {
  if (p.changed) return { tone: "bad", text: `Brightness changed at ${f1(p.significance)}σ (statistical errors only)` };
  if (p.barely_detected) {
    const low = Math.min(...[p.snr_a, p.snr_b].filter((s): s is number => s != null && Number.isFinite(s)));
    return { tone: "warn", text: `Barely detected: the source is at S/N ${f1(low)} in one of the two epochs, so only a large change could have been seen (${f1(p.significance)}σ)` };
  }
  return { tone: "ok", text: `No significant change (${f1(p.significance)}σ)` };
}

/** The significance with the calibration floor, written next to the statistical one; null when no floor was measured. */
export function floorLine(p: PairNumbers): string | null {
  if (p.significance_with_floor == null || p.calibration_floor == null) return null;
  return `With the calibration floor of ${pct(p.calibration_floor)}: ${f1(p.significance_with_floor)}σ (statistical only: ${f1(p.significance)}σ)`;
}

export function controlLine(p: PairNumbers, x?: number, y?: number): { tone: "ok" | "bad" | "warn"; text: string } {
  const c = p.control_star;
  if (!c || p.control_check === "no_control_star") return { tone: "warn", text: "No control star, calibration not checked: this result rests on the statistical errors only." };
  const where = x != null && y != null ? ` at pixel (${x}, ${y})` : "";
  const dev = Math.abs(c.ratio - 1);
  const own = c.significance ? ` Its own statistical error is ${pct(Math.abs((c.ratio - 1) / c.significance))}.` : "";
  const head = `Control star${where}: ×${c.ratio.toFixed(2)}, ${pct(dev)} from 1.`;
  if (p.control_check === "within_floor" && p.calibration_floor != null) {
    return { tone: "ok", text: `${head} Within the calibration floor of ${pct(p.calibration_floor)}: stable at that level.` };
  }
  if (p.control_check === "outside_floor" && p.calibration_floor != null) {
    return { tone: "bad", text: `${head} More than the calibration floor of ${pct(p.calibration_floor)}, so the calibration of the two epochs is not confirmed at that level.${own}` };
  }
  return { tone: "warn", text: `${head} No calibration floor is available, so stability is not claimed.${own}` };
}

/** Table cell: the control star's significance, or why there is none. */
export function controlCell(p: PairNumbers): string {
  if (!p.control_star) return "none (not checked)";
  return `${f1(p.control_star.significance)}σ`;
}

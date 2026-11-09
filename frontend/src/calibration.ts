// The sentences about a pair's significance, its control star and low signal. No imports, so the tests load it on their own.
// "Stable" is said only when the control star lies within the calibration floor measured from the stored control stars;
// a change without a control star says its calibration was not checked; a source detected at S/N < 3 is "barely detected", never "no change".

// The numbers of one pair that the verdict sentences use.
export interface PairNumbers {
  significance: number | null; changed: boolean;
  significance_with_floor?: number | null; calibration_floor?: number | null;
  significance_with_floor_conservative?: number | null; calibration_floor_conservative?: number | null;
  control_star: { ratio: number; significance: number | null } | null;
  control_check?: "within_floor" | "outside_floor" | "no_control_star" | "floor_unknown";
  snr_a?: number | null; snr_b?: number | null; barely_detected?: boolean;
}

// Formats a number with one decimal, or "n/a" when it is missing.
const f1 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "n/a" : x.toFixed(1));
// Formats a fraction as a percentage.
const pct = (x: number) => `${(100 * x).toFixed(1)}%`;

// The one-line brightness verdict of a pair and the tone it is drawn in.
export function verdictLine(p: PairNumbers): { tone: "bad" | "ok" | "warn"; text: string } {
  if (p.changed) return { tone: "bad", text: `Brightness changed at ${f1(p.significance)}σ (statistical errors only)` };
  if (p.barely_detected) {
    const low = Math.min(...[p.snr_a, p.snr_b].filter((s): s is number => s != null && Number.isFinite(s)));
    return { tone: "warn", text: `Barely detected: the source is at S/N ${f1(low)} in one of the two epochs, so only a large change could have been seen (${f1(p.significance)}σ)` };
  }
  return { tone: "ok", text: `No significant change (${f1(p.significance)}σ)` };
}

/** "What does this mean?": two plain sentences under a pair's verdict, written only from the numbers already shown (no new claim).
 *  Line 1 says what the verdict is; line 2 says what it does not tell the reader. */
export function meaningLines(p: PairNumbers): [string, string] {
  if (p.barely_detected) return [
    "The star is too faint in one of the two exposures to measure a small change.",
    "Only a large change could have been seen, so this is not a safe reading of 'no change'.",
  ];
  if (!p.changed) return [
    "The difference between the two exposures is smaller than the noise would let us call real (below 5σ).",
    "That is not proof that nothing happened: a change smaller than the uncertainty cannot be seen.",
  ];
  const sf = significantWithFloor(p);
  const second = p.control_check === "outside_floor"
    ? "The control star differs by more than the calibration floor too, so a calibration shift cannot be ruled out; treat the change as unconfirmed."
    : sf === true ? "It stays at 5σ or more once the calibration floor is added, so calibration alone does not explain it."
    : sf === false ? "It falls below 5σ once the calibration floor is added, so calibration could account for part of it."
    : "No calibration floor was measured, so calibration was not checked.";
  return ["The two exposures differ by more than noise would explain (5σ or more, counting statistical errors only).", second];
}

/** The significance with the calibration floor, written next to the statistical one. The conservative floor (the 95% upper limit) decides; the central value is shown beside it.
 *  Null when no floor was measured. Older servers send only the central value: then that is all that is shown. */
export function floorLine(p: PairNumbers): string | null {
  const cons = p.significance_with_floor_conservative, fc = p.calibration_floor_conservative;
  if (cons != null && fc != null) {
    const central = p.significance_with_floor != null && p.calibration_floor != null ? `; central floor ${pct(p.calibration_floor)}: ${f1(p.significance_with_floor)}σ` : "";
    return `With the conservative calibration floor of ${pct(fc)} (95% upper limit): ${f1(cons)}σ${central}; statistical only: ${f1(p.significance)}σ`;
  }
  if (p.significance_with_floor == null || p.calibration_floor == null) return null;
  return `With the calibration floor of ${pct(p.calibration_floor)}: ${f1(p.significance_with_floor)}σ (statistical only: ${f1(p.significance)}σ)`;
}

/** Whether a change stays significant (at least 5σ) once the conservative floor is included; null when no floor is known. */
export function significantWithFloor(p: PairNumbers): boolean | null {
  const s = p.significance_with_floor_conservative ?? p.significance_with_floor;
  return s == null || !Number.isFinite(s) ? null : Math.abs(s) >= 5;
}

// The line about the control star check and the tone it is drawn in.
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

/** The status of the same-visit null test, as the server sent it (null_test_status) or, for stored evidence without it, derived from the count. */
export function nullTestText(r: { null_tests: unknown[]; null_test_status?: { possible: boolean; ran: number; reason: string | null } | null }): { ran: boolean; headline: string; detail: string } {
  const st = r.null_test_status;
  const ran = st ? st.ran : r.null_tests.length;
  if (ran > 0) return { ran: true, headline: `${ran} same-visit null test${ran === 1 ? "" : "s"}`, detail: "" };
  // The server text counts with fixed plurals ("1 have"); the frozen pipeline code is not edited, so the singular is set here.
  // "because of 136 same-visit pairs, 135 fall ..." is two clauses run together; a colon joins them.
  const why = (st?.reason ?? "exposures of one visit see the star at different wavelengths, so they fail the half-channel wavelength rule and cannot be compared").replace(/\b1 fall at /g, "1 falls at ").replace(/\b1 have /g, "1 has ").replace(/^(of \d+ same-visit pairs), /, "$1: ");
  return { ran: false, headline: "null test not possible", detail: `Null test not possible for this target, because ${why}. No null test was run, so this is not a pass: the noise level is not checked against a same-visit pair here.` };
}

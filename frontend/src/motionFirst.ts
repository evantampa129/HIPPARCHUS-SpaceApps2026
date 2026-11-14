// Motion first, for a target that moves: one plain sentence with the speed and direction of the parallax-corrected fit, then the catalogue value and its source.
// Types and pure functions only (tests/motionFirst.test.mjs transpiles this file alone). The numbers come from GET /motion_summary/{id}, which reads the stored evidence file.
// Shapes of the stored motion summary: one catalogue value, and the whole summary.
export interface MotionCatalogue { label: string; source: string; reliable: boolean; speed_arcsec_yr: number; bearing_deg: number; difference_sigma: number; agrees: boolean }
export interface MotionSummary {
  name: string; label: string; speed_arcsec_yr: number; speed_err: number; bearing_deg: number; compass: string; baseline_days: number; n_epochs: number;
  parallax_mas: number; parallax_source: string; old_speed_arcsec_yr: number; old_speed_err: number; catalogues: MotionCatalogue[]; gaia_note: string | null;
}

// A number with a fixed count of decimals.
const num = (v: number, d = 1) => v.toFixed(d);

// The one plain sentence of speed and direction shown first.
export function motionSentence(m: MotionSummary): string {
  return `Moves ${num(m.speed_arcsec_yr)}″ per year toward the ${m.compass.replace(/-/g, " ")}.`;
}

// One line per catalogue: its value, the direction, whether it agrees within 3 sigma, and (for an unreliable row) that it is unreliable. The source text follows in the page.
export function catalogueLine(c: MotionCatalogue): string {
  const sig = `${c.difference_sigma >= 0 ? "+" : "\u2212"}${Math.abs(c.difference_sigma).toFixed(1)}σ`;   // the larger of the east and north differences
  const verdict = !c.reliable ? "close to the fit, but not a valid check" : c.agrees ? "agrees with the fit" : "does not agree with the fit";
  return `${c.label}: ${num(c.speed_arcsec_yr, 2)}\u2033 per year (${verdict}; largest difference on one axis ${sig}).`;
}

// The earlier fit without the parallax term, kept for comparison; and the detail line of the present fit.
export const oldFitLine = (m: MotionSummary): string =>
  `Without the parallax term the earlier fit gave ${num(m.old_speed_arcsec_yr, 2)} ± ${num(m.old_speed_err, 2)}″ per year; it is kept for comparison.`;

export const fitDetailLine = (m: MotionSummary): string =>
  `Straight-line fit to ${m.n_epochs} SPHEREx positions over ${Math.round(m.baseline_days)} days, ${num(m.speed_arcsec_yr, 2)} ± ${num(m.speed_err, 2)}″ per year, after removing the yearly parallax shift (${num(m.parallax_mas, 1)} mas).`;

// True when a response has the fields this module reads.
export function validSummary(m: unknown): m is MotionSummary {
  const t = m as MotionSummary | null;
  return !!t && typeof t.speed_arcsec_yr === "number" && typeof t.compass === "string" && Array.isArray(t.catalogues);
}

/** Barnard's Star saturates SPHEREx in every epoch (barnard_spherex-d6.json: 0 of 58 usable, flagged pixels on the star in all 58), so say how the motion was still measured. */
export function saturationNote(id: string, m: Pick<MotionSummary, "n_epochs">): string | null {
  return id === "barnard"
    ? `All ${m.n_epochs} frames used here are saturated at the core of the star. The centroid is measured from the unflagged pixels in the wings around the core, which is why the position can be used even though the brightness cannot.`
    : null;
}

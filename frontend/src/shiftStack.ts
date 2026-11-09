// HIPPARCHUS: texts of the shift-and-stack panel (EXPERIMENTAL, simulated movers). Pipeline stage: Explain.
// Inputs: GET /shift_stack_summary (the stored study of real RW Aurigae cutouts). Import-free so the unit test loads it alone.
// Shapes of the stored study: a control run, one set of frames, and the whole summary.
export type Control = { n_searches: number; false_alarms: number; ci95: [number, number]; max_snr_median: number } | null;
export type SSet = { id: string; name: string; frames: number; baseline_days_min: number; baseline_days_max: number; real_no_injection: Control; noise_only: Control; time_shuffled: Control; recovery: { flux: number; n: number; recovered: number }[] };
export type ShiftStackSummary = { label: string; movers: string; threshold_snr: number; psf_note: string; flux_unit: string; sets: SSet[]; why_not_a_detection: string };

// True when the summary has the experimental label and at least one well-formed set.
export const validShiftStack = (v: unknown): v is ShiftStackSummary => {
  const s = v as ShiftStackSummary | null;
  return !!s && s.label === "EXPERIMENTAL" && Array.isArray(s.sets) && s.sets.length > 0 && s.sets.every((x) => Array.isArray(x.recovery) && typeof x.frames === "number");
};

// A fraction as a whole percent.
const pct = (x: number): string => `${Math.round(x * 100)}%`;

/** The false-alarm rate on the real stored frames with nothing injected, in one sentence per set. */
export function falseAlarmSentence(s: SSet, thr: number): string {
  const c = s.real_no_injection;
  if (!c) return `${s.name}: no search of the real frames without an injection is stored.`;
  return `${s.name}: with nothing injected, ${c.false_alarms} of ${c.n_searches} search${c.n_searches === 1 ? "" : "es"} of the real frames reached a stacked S/N of ${thr} or more `
    + `(95% interval ${pct(c.ci95[0])} to ${pct(c.ci95[1])}).`;
}

/** Two controls beside it: pure noise, and the same frames with their times shuffled. */
export function controlsSentence(s: SSet, thr: number): string {
  const parts: string[] = [];
  if (s.noise_only) parts.push(`${s.noise_only.false_alarms} of ${s.noise_only.n_searches} searches of pure noise reached ${thr}`);
  if (s.time_shuffled) parts.push(`${s.time_shuffled.false_alarms} of ${s.time_shuffled.n_searches} searches of the real frames with shuffled times reached ${thr}`);
  return parts.length ? `${parts.join("; ")}.` : "";
}

// The simulated recovery by injected flux, in one sentence.
export function recoverySentence(s: SSet): string {
  return "Simulated sources recovered, by flux in single-frame flux errors: " + s.recovery.map((r) => `${r.flux} → ${r.recovered} of ${r.n}`).join("; ") + ".";
}

// Fixed sentences of the panel.
export const PANEL_HEADLINE = "Stacked S/N of 6 or more also appears in real frames with nothing injected, so it is not a detection.";
export const PANEL_NOTE = "Every injected source in this panel is SIMULATED; no real moving object is claimed. The figures come from the stored study on real RW Aurigae cutouts, not from the result above.";
export const PSF_NOTE = "The simulated sources are circular Gaussians of an assumed width, not the SPHEREx point-spread function.";

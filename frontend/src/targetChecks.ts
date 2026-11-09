// HIPPARCHUS: the "Why not?" checklist for a whole target. DISPLAY ONLY: the rows come from the server (backend/hipparchus/target_checks.py), which
// reads existing outputs of the analysis (quality flags, pair verdicts, floors, stored stability run). Nothing here decides anything. No React import, so tests load it alone.
// The four states of a check, one row of the list, and the whole answer.
export type CheckState = "passed" | "refused" | "caution" | "na";

export interface CheckRow {
  id: string; title: string; state: CheckState;
  fraction: number | null;   // 0..1 share that passed, for the bar; null when a share does not apply
  value: string;             // the evidence value, as a short phrase with numbers
  why: string;               // the reason in a sentence
  source: string;            // which existing output the row reads
}
export interface TargetChecksAnswer { headline: string; rows: CheckRow[]; label: string }

/** Text and symbol for every state, so colour is never the only signal. */
export const STATE: Record<CheckState, { text: string; mark: string }> = {
  passed: { text: "PASSED", mark: "✓" },
  refused: { text: "REFUSED", mark: "✕" },
  caution: { text: "PARTLY", mark: "!" },
  na: { text: "NOT AVAILABLE", mark: "–" },
};

/** Bar width in percent (0 to 100, whole numbers); a missing share draws no bar. */
export function barPercent(f: number | null): number | null {
  return f == null || !Number.isFinite(f) ? null : Math.round(Math.min(1, Math.max(0, f)) * 100);
}

/** One line for assistive technology: state, title, value. */
export function rowLabel(r: CheckRow): string {
  return `${STATE[r.state].text}: ${r.title}. ${r.value}`;
}

/** How many rows are in each state (for the one-line summary above the picture). */
export function tally(rows: CheckRow[]): Record<CheckState, number> {
  const t: Record<CheckState, number> = { passed: 0, refused: 0, caution: 0, na: 0 };
  for (const r of rows) t[r.state] += 1;
  return t;
}

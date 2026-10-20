// HIPPARCHUS: the predicted path of the target of a LIVE analysis, from the catalogue proper motion given with the position (the form's epoch and two proper-motion fields,
// which a resolved name fills in). Pure helpers, no runtime imports (tests/formMotion.test.mjs transpiles this file alone).
// The server moves the analysed position back from REFERENCE_EPOCH (the year the form moves a position to) and predicts it at each frame's date (GET /combine/{id}/motion).
export const REFERENCE_EPOCH = 2026.0;     // backend/hipparchus/position.py REFERENCE_EPOCH
export interface FormMotion { pmRa: number; pmDec: number; atYear: number }

const num = (s: string): number | null => { const t = s.trim(); if (!t) return null; const v = Number(t); return Number.isFinite(v) ? v : null; };

/** The proper motion of the form, or null unless the epoch AND both components are given (then the form has moved the position to REFERENCE_EPOCH). */
export function formMotion(epoch: string, pmRa: string, pmDec: string): FormMotion | null {
  const e = num(epoch), a = num(pmRa), d = num(pmDec);
  if (e === null || a === null || d === null || Math.abs(a) > 100000 || Math.abs(d) > 100000) return null;
  return { pmRa: a, pmDec: d, atYear: REFERENCE_EPOCH };
}

export function formMotionQuery(m: FormMotion): string {
  return `&pm_ra=${encodeURIComponent(String(m.pmRa))}&pm_dec=${encodeURIComponent(String(m.pmDec))}&at_year=${encodeURIComponent(String(m.atYear))}`;
}

export const FORM_MOTION_CHECKBOX = "Show the predicted position (the proper motion given with the position)";

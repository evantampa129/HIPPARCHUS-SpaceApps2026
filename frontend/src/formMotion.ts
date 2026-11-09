// HIPPARCHUS: the predicted path of the target of a LIVE analysis, from the catalogue proper motion given with the position (the form's epoch and two proper-motion fields,
// which a resolved name fills in). Pure helpers, no runtime imports (tests/formMotion.test.mjs transpiles this file alone).
// The server moves the analysed position back from REFERENCE_EPOCH (the year the form moves a position to) and predicts it at each frame's date (GET /combine/{id}/motion).
export const REFERENCE_EPOCH = 2026.0;     // backend/hipparchus/position.py REFERENCE_EPOCH
export interface FormMotion { pmRa: number; pmDec: number; atYear: number; source?: "stored" }

// A number from a text field, or null when it is empty or not finite.
const num = (s: string): number | null => { const t = s.trim(); if (!t) return null; const v = Number(t); return Number.isFinite(v) ? v : null; };

/** The proper motion of the form, or null unless the epoch AND both components are given (then the form has moved the position to REFERENCE_EPOCH). */
export function formMotion(epoch: string, pmRa: string, pmDec: string): FormMotion | null {
  const e = num(epoch), a = num(pmRa), d = num(pmDec);
  if (e === null || a === null || d === null || Math.abs(a) > 100000 || Math.abs(d) > 100000) return null;
  return { pmRa: a, pmDec: d, atYear: REFERENCE_EPOCH };
}

// The query-string part that sends the proper motion to the server.
export function formMotionQuery(m: FormMotion): string {
  return `&pm_ra=${encodeURIComponent(String(m.pmRa))}&pm_dec=${encodeURIComponent(String(m.pmDec))}&at_year=${encodeURIComponent(String(m.atYear))}${m.source === "stored" ? "&pm_source=stored" : ""}`;
}

/** A position this close to a stored example is that example: used to offer its stored result and to use the proper motion already stored for it. */
export const STORED_MATCH_ARCSEC = 10;
export interface StoredFacts { ra: number; dec: number; proper_motion?: { pm_ra: number; pm_dec: number; at_year: number } }

/** The stored example within STORED_MATCH_ARCSEC of a position (the nearest one), or null. Detector does not matter: the sky position is the same star. */
export function nearStored<T extends StoredFacts>(items: T[], ra: number, dec: number): T | null {
  let best: T | null = null, bestD = Infinity;
  for (const t of items) {
    const d = Math.hypot((ra - t.ra) * Math.cos((dec * Math.PI) / 180), dec - t.dec) * 3600;
    if (d <= STORED_MATCH_ARCSEC && d < bestD) { best = t; bestD = d; }
  }
  return best;
}

/** The proper motion already stored in the repository for the star at this position (from /targets), or null when nothing is stored for it. No lookup is made. */
export function storedMotion<T extends StoredFacts>(items: T[], ra: number, dec: number): FormMotion | null {
  const pm = nearStored(items, ra, dec)?.proper_motion;
  return pm && Number.isFinite(pm.pm_ra) && Number.isFinite(pm.pm_dec) ? { pmRa: pm.pm_ra, pmDec: pm.pm_dec, atYear: pm.at_year, source: "stored" } : null;
}

// Labels of the checkbox for the typed and for the stored proper motion.
export const FORM_MOTION_CHECKBOX = "Show the predicted position (the proper motion given with the position)";

export const STORED_MOTION_CHECKBOX = "Show the predicted position (stored proper motion)";

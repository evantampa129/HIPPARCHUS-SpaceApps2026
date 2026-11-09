// HIPPARCHUS: pure helpers for the independent ASAS-SN check of RW Aurigae (stored evidence, display only). No runtime imports.
// Shapes of the stored independent check: one pair of dates and the whole check.
export interface ExternalPair { from: string; to: string; delta_mag: number; ground_direction: string; spherex_direction: string; outcome: string }
export interface ExternalCheck {
  name: string; label: string; service: string; verdict: string; pairs: ExternalPair[]; caveats: string[]; acknowledgement: string;
  saturated_rows_after_mjd_60800?: number | null;
}

// True when the stored check has pairs, caveats, a verdict and a numeric change for every pair.
export function validExternal(v: unknown): v is ExternalCheck {
  const o = v as ExternalCheck | null;
  return !!o && Array.isArray(o.pairs) && o.pairs.length > 0 && Array.isArray(o.caveats) && typeof o.verdict === "string" && o.pairs.every((p) => typeof p.delta_mag === "number");
}

/** One pair as a sentence: the ground-based change and whether its direction agrees with the SPHEREx one. */
export function externalPairSentence(p: ExternalPair): string {
  const mag = Math.abs(p.delta_mag).toFixed(2);
  const agree = p.outcome === "consistent" ? "the direction agrees with SPHEREx" : `the outcome is "${p.outcome}"`;
  return `From ${p.from} to ${p.to} the ground-based g-band light was ${p.ground_direction}, by ${mag} mag; ${agree} (${p.spherex_direction}).`;
}

/** The caveat sentences in plain words: the evidence file names an internal flag and an internal count; the page says the same thing without those names. */
export function plainCaveat(c: string, satRows?: number | null): string {
  // The word "aperture" is technical; the stored caveat is shown with the measuring circle described in plain words (the evidence file itself is unchanged).
  const b = /^The aperture \((\d+) px of (\d+) arcsec\) holds (.*); (.*) estimates (\d+) % of the aperture flux comes from neighbours (\(.*\))\.$/.exec(c);
  if (b) return `The measuring circle (${b[1]} pixels of ${b[2]} arcsec each) holds ${b[3]}; ${b[4]} estimates ${b[5]} % of the light in it comes from neighbours ${b[6]}.`;
  const m = /^(.*) so the SATURATED_APERTURE flag is applied in the primary run and the rows that carry it are counted \(saturated_rows_after_mjd_60800\)\.$/.exec(c);
  if (!m) return c.replace(/SATURATED_APERTURE/g, "saturated").replace(/\bsaturated_rows_after_mjd_60800\b/g, "the count of saturated rows after MJD 60800");
  const tail = satRows === 0 ? "none of the rows after MJD 60800 carried that flag"
    : typeof satRows === "number" ? `${satRows} rows after MJD 60800 carried that flag and were left out` : "later rows flagged as saturated are counted separately";
  return `${m[1]} so rows flagged as saturated are not used in the main run; ${tail}.`;
}

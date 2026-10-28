// Stored analyses of stars that are not presets (WASP-18, WASP-12; served by /explore/stored from submission/evidence/fainter_stars.json).
// A searched name or position that lands on one of them opens its stored analysis first; the live run (at most 8 epochs) is only a "Quick look".
// Pure functions, no imports, so the unit tests can transpile this file alone.

export interface StoredAnalysis {
  id: string; name: string; ra: number; dec: number; detector: string; gaia_g: number | null;
  n_epochs: number; n_usable: number; valid_pairs: number;
  flagged_no_floor: number; flagged_central_floor: number; flagged_conservative_floor: number;
  floor_central: number; floor_conservative: number;
  kind: "changed" | "likely" | "refused" | "notsig"; chip: string;
  headline_pair: { a: string; b: string; flux_ratio: number; significance: number; significance_central_floor: number; significance_conservative_floor: number } | null;
  evidence_file: string;
}

/** The stored analysis within `arcsec` of a position (the nearest one), or null. The angle is the true sky distance. */
export function storedAt(items: StoredAnalysis[], ra: number, dec: number, arcsec: number): StoredAnalysis | null {
  let best: StoredAnalysis | null = null, bestD = Infinity;
  for (const t of items) {
    const dd = Math.hypot((ra - t.ra) * Math.cos((dec * Math.PI) / 180), dec - t.dec) * 3600;
    if (dd <= arcsec && dd < bestD) { best = t; bestD = dd; }
  }
  return best;
}

/** The number of epochs a live run really used: the server's own count (epoch_cap.used), else every epoch it returned. Never a constant of the page. */
export const quickUsed = (r: { epoch_cap?: { used: number } | null; n_epochs: number }): number => r.epoch_cap?.used ?? r.n_epochs;

/** The sentence that labels a live run of a limited number of epochs on a star whose full analysis is stored. It says what the quick look is and that it may differ. */
export function quickLookNote(s: Pick<StoredAnalysis, "name" | "chip" | "valid_pairs" | "n_epochs">): string {
  // RULE CHANGE (owner, improvement plan round 1, item 1.2): the badge at the top of the result carries "Live quick look (n of N images)", so this note no longer repeats the words or the count.
  return `The full stored analysis of ${s.name} uses all ${s.n_epochs} epochs and says: ${s.chip}, ${s.valid_pairs} valid pairs. This verdict may differ from it.`;
}

/** The line next to the verdict of a live run on a preset whose stored evidence gives a verdict of its own (Epsilon Indi B, R Draconis): the live run uses only part of the images, so it is not a confirmation. */
export function liveTargetNote(name: string, verdict: string, id = ""): string {
  const what = id === "r_dra" ? `The stored result for ${name} says` : `The stored evidence for ${name} says its brightness is`;
  const tail = id === "r_dra" ? `its brightness is ${verdict}` : verdict;
  // RULE CHANGE (owner, improvement plan round 1, item 1.2): the counts are in the badge at the top of the result.
  return `${what} ${tail}. This live result is not a confirmation.`;
}

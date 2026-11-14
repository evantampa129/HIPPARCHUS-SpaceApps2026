// HIPPARCHUS: what to say when a pair's difference is "inside the noise". Import-free so node can test it. Display only: it reads the numbers the
// pair already carries and decides nothing about the verdict.
//
// Two different situations used to share the words "within the noise":
//   - the photon-noise significance itself is below the rule (5 sigma): the difference IS within the noise;
//   - the pair is clear on photon noise but not once the central calibration floor is counted: that is "within the calibration allowance", not noise.

export type NoiseKind = "noise" | "allowance" | null;

export interface NoiseInput {
  /** |significance| on photon noise only, or null. */
  significance: number | null | undefined;
  /** |significance| with the central floor added, or null. */
  significanceWithFloor: number | null | undefined;
  /** The existing rule for "inside the noise" (plain.ts withinNoise), already evaluated. */
  within: boolean;
  /** The pair-quality rule sigma (5). */
  ruleSigma: number;
}

/** "noise": say it is within the noise. "allowance": clear on photon noise, inside the calibration allowance. null: not inside the noise at all. */
export function noiseKind(i: NoiseInput): NoiseKind {
  if (!i.within) return null;
  const s = i.significance;
  const f = i.significanceWithFloor;
  if (s != null && Number.isFinite(s) && Math.abs(s) >= i.ruleSigma && f != null && Number.isFinite(f) && Math.abs(f) < i.ruleSigma) return "allowance";
  return "noise";
}

/** The sentence for the "allowance" case. `explore` avoids the technical words of the plain view; the other form is the owner's wording. */
export function allowanceSentence(i: { significance: number; significanceWithFloor: number; floorPercent: string; floorMagText: string | null }, explore: boolean): string {
  const s = Math.abs(i.significance).toFixed(1);
  const f = Math.abs(i.significanceWithFloor).toFixed(1);
  const mag = i.floorMagText ? ` (${i.floorMagText} mag)` : "";
  if (explore) return `Clear on the photos' own noise, but within the calibration allowance (${i.floorPercent}%${i.floorMagText ? `, ${i.floorMagText} mag` : ""}): not a confirmed change.`;
  return `Statistically clear (${s}σ on photon noise), but within the calibration allowance (${f}σ with the ${i.floorPercent}%${mag} floor): not a confirmed change.`;
}

/** The S/N below which the flux ratio of a pair is dominated by noise (the same limit as Judge Mode, which shows "n/a (S/N<5)" there). */
export const RATIO_MIN_SNR = 5;

/** True when either photo of the pair has a known S/N below the limit: its flux ratio is then mostly noise and is shown as such. Unknown S/N says nothing. */
export function ratioNoiseDominated(snrA: number | null | undefined, snrB: number | null | undefined): boolean {
  const low = (s: number | null | undefined) => s != null && Number.isFinite(s) && Math.abs(s) < RATIO_MIN_SNR;
  return low(snrA) || low(snrB);
}

/** What the big ratio shows instead of "×0.52" for such a pair: the same words as Judge Mode. */
export const RATIO_NOISE_DOMINATED = "n/a (S/N<5)";
/** The same in full, for tables, lists and saved files. */
export const RATIO_NA = "n/a (S/N < 5), dominated by noise";
export const RATIO_NOISE_SENTENCE = "The ratio of the two fluxes is dominated by noise: at least one of the two photos has a signal-to-noise ratio below 5, so the ratio itself is not shown as a measurement.";

/** A Gaia star that the stored evidence (submission/evidence/catalog_match.json, "gaia_in_aperture") puts inside the measuring aperture of a stored star. tests/apertureNeighbour.test.mjs keeps this equal to that file. */
export const APERTURE_NEIGHBOUR: Record<string, { g: number; sepArcsec: number }> = { wise0855: { g: 16.3, sepArcsec: 6.8 } };
export const neighbourSentence = (name: string, n: { g: number; sepArcsec: number }): string =>
  `A Gaia star of magnitude G = ${n.g.toFixed(1)} lies ${n.sepArcsec.toFixed(1)}″ from ${name}, inside the measuring aperture, so part of the measured light may come from that star and not from ${name}.`;

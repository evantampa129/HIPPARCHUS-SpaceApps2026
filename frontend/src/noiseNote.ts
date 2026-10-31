// HIPPARCHUS (round A7, item 2): what to say when a pair's difference is "inside the noise". Import-free so node can test it. Display only: it reads the numbers the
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

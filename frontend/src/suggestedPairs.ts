// HIPPARCHUS: the short list "Suggested pairs at the same wavelength" of the image-series card. Pure helpers; no runtime imports
// (tests/suggestedPairs.test.mjs transpiles this file alone). It reads the pairs the existing pair check already made: nothing is recomputed here.
// The parts of a pair this list reads, and a pair with its verdict and wavelength gap.
export interface SuggestedInput { pair_id: number; a: string; b: string; dt_days: number; lambda_a_um: number; lambda_b_um: number }
export interface Suggested<P extends SuggestedInput> { pair: P; valid: boolean; dlambda_um: number }

// The most pairs offered.
export const MAX_SUGGESTED = 5;

/** Valid comparisons first, then the same-visit pairs (the null tests), each group closest in wavelength first, at most MAX_SUGGESTED in all. */
export function suggestedPairs<P extends SuggestedInput>(comparisons: P[], nullTests: P[], max = MAX_SUGGESTED): Suggested<P>[] {
  const one = (valid: boolean) => (p: P): Suggested<P> => ({ pair: p, valid, dlambda_um: Math.abs(p.lambda_a_um - p.lambda_b_um) });
  const order = (x: Suggested<P>, y: Suggested<P>) => x.dlambda_um - y.dlambda_um || y.pair.dt_days - x.pair.dt_days || x.pair.pair_id - y.pair.pair_id;
  return [...comparisons.map(one(true)).sort(order), ...nullTests.map(one(false)).sort(order)].slice(0, max);
}

/** One line: the two dates, the wavelength and how far apart the two wavelengths are, and why this pair is in the list. */
export function suggestedLabel(s: Suggested<SuggestedInput>, dateOf: (obsId: string) => string): string {
  const nm = Math.round(s.dlambda_um * 1000);
  return `${dateOf(s.pair.a)} and ${dateOf(s.pair.b)}, ${s.pair.lambda_a_um.toFixed(3)} µm, wavelengths ${nm === 0 ? "equal" : `${nm} nm apart`}${s.valid ? "" : " (same visit, a control)"}`;
}

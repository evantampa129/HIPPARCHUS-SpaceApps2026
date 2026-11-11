/** Secondary check, pre-registered (docs/BLIND_TEST_ROUND2_PREREGISTRATION.md): Benjamini-Hochberg at q = 0.05 over one star's pairs.
 *  Display only: it changes no verdict and no threshold. Input: the significances (in sigma) of the star's valid pairs with the central floor. */
export const BH_Q = 0.05;

// Two-sided normal tail probability for a significance in sigma.
export function twoSidedP(sigma: number): number {
  // two-sided normal tail p = erfc(|s| / sqrt 2); Chebyshev fit of erfc (Numerical Recipes erfcc, relative error below 1.2e-7)
  const x = Math.abs(sigma) / Math.SQRT2;
  const t = 1 / (1 + 0.5 * x);
  const y = t * Math.exp(-x * x - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
  return y;
}

/** True when at least one pair is flagged by the BH step-up (the smallest p-value passes q/m, or a larger one passes q i/m). */
export function bhFlags(sigmas: number[], q = BH_Q): boolean {
  const m = sigmas.length;
  const ps = sigmas.map(twoSidedP).sort((a, b) => a - b);
  return ps.some((p, i) => p * m <= q * (i + 1) * (1 + 1e-12));
}

// The sentence reporting the Benjamini-Hochberg check over one star's pairs.
export function bhLine(sigmas: number[], mainFlagged: boolean): string {
  const m = sigmas.length;
  if (m === 0) return "Secondary check, pre-registered for round 2: no pair could be compared, so there is nothing to test.";
  const bh = bhFlags(sigmas);
  const head = `Secondary check, pre-registered for round 2: with a Benjamini–Hochberg test at q = 0.05 over this star's ${m} pair${m === 1 ? "" : "s"}, ${bh ? "a change is flagged" : "no change is flagged"}.`;
  const diff = bh === mainFlagged ? "" : ` This differs from the main verdict (${mainFlagged ? "a change is flagged" : "no change is flagged"}); the main verdict stands.`;
  return head + diff;
}

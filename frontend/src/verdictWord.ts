// HIPPARCHUS: the one-word verdict of the result card. Import-free so node can test it. Display only: the kind itself comes from verdict.ts (runVerdict), unchanged.
// The four kinds of verdict, and the one word shown for each.
export type WordKind = "changed" | "likely" | "refused" | "notsig";
export const VERDICT_WORD: Record<WordKind, string> = { changed: "Changed", likely: "Not confirmed", notsig: "No clear change", refused: "We can't tell" };
/** What the word means, in one sentence, for the reader who sees only the word. It adds nothing the verdict rule does not already say. */
export const VERDICT_MEANING: Record<WordKind, string> = {
  changed: "A pair of photos passes the strict rule and the comparison star agrees, so this is a change we stand behind.",
  likely: "There is a difference, but it does not pass every check, so we do not call it a change.",
  notsig: "The photos differ by no more than the photon noise allows, so we see no clear change.",
  refused: "No two photos can be compared fairly, so nothing is said about the star.",
};

/** The word follows the SAME display result as the chip. A "likely" run is "Likely changed" when a pair passes the cautious floor but its comparison star does not agree,
 *  and "Not confirmed" (the cautious chip) when no pair passes the cautious floor. `cautious` is likelyBecause(r) === "cautious" from verdict.ts, the value the chip is built from. */
export function wordFor(kind: WordKind, cautious: boolean): string {
  return kind === "likely" && !cautious ? "Likely changed" : VERDICT_WORD[kind];
}
// The one-sentence meaning that goes with the word.
export function meaningFor(kind: WordKind, cautious: boolean): string {
  return kind === "likely" && !cautious
    ? "A pair passes the strict rule even with the cautious calibration allowance, but the comparison star differs too, so a calibration shift cannot be ruled out. We call it likely, not confirmed."
    : VERDICT_MEANING[kind];
}

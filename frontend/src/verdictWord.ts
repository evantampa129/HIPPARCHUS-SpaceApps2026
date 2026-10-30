// HIPPARCHUS: the one-word verdict of the result card. Import-free so node can test it. Display only: the kind itself comes from verdict.ts (runVerdict), unchanged.
export type WordKind = "changed" | "likely" | "refused" | "notsig";
export const VERDICT_WORD: Record<WordKind, string> = { changed: "Changed", likely: "Not confirmed", notsig: "No clear change", refused: "Can't tell" };
/** What the word means, in one sentence, for the reader who sees only the word. It adds nothing the verdict rule does not already say. */
export const VERDICT_MEANING: Record<WordKind, string> = {
  changed: "A pair of photos passes the strict rule and the comparison star agrees, so this is a change we stand behind.",
  likely: "There is a difference, but it does not pass every check, so we do not call it a change.",
  notsig: "The photos differ by no more than the calibration allows, so we see no clear change.",
  refused: "No two photos can be compared fairly, so nothing is said about the star.",
};

// HIPPARCHUS (round A7, item 5): the one short line of the Simple view that puts the ratio and its size in magnitudes side by side. Display only.
/** "×2.56 is −1.02 mag (brighter)"; `magText` is deltaMagText's "−1.02 mag, brighter". Null when there is no magnitude. */
export function simpleMagLine(ratioText: string, magText: string | null): string | null {
  if (!magText) return null;
  return `${ratioText} is ${magText.replace(/, (brighter|fainter|no change)$/, " ($1)")}`;
}

/** Display-side typography for strings that come from frozen evidence files (the files themselves are never edited):
 *  µm for "um"/"micron", × for a multiplication "x" in front of a number, ≥ and ≤ for ">=" and "<=". */
export function typo(text: string): string {
  return text
    .replace(/(\d)\s*(?:um|microns?)\b/g, "$1 µm")
    .replace(/\b(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?) (?:um|microns?)\b/g, "$1 to $2 µm")
    .replace(/>=/g, "≥")
    .replace(/<=/g, "≤")
    .replace(/(^|[\s(])x(\d)/g, "$1×$2");
}

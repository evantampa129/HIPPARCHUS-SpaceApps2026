/** Display-side typography for strings that come from frozen evidence files (the files themselves are never edited):
 *  µm for "um"/"micron", × for a multiplication "x" in front of a number, ≥ and ≤ for ">=" and "<=", ± for "+/-", and σ for "5 sigma". */
export function typo(text: string): string {
  return text
    .replace(/(\d)\s*(?:um|microns?)\b/g, "$1 µm")
    .replace(/\b(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?) (?:um|microns?)\b/g, "$1 to $2 µm")
    .replace(/\+\/-/g, "±")
    .replace(/\bepsilon Indi\b/g, "ε Indi")
    .replace(/\bnan pixels\b/g, "pixels with no data (NaN)")
    .replace(/(\d)\s*sigma\b/g, "$1σ")
    .replace(/>=/g, "≥")
    .replace(/<=/g, "≤")
    .replace(/(^|[\s(])x(\d)/g, "$1×$2");
}

/** A reason code such as "nan_pixels" in words: underscores become spaces, then the typography rules apply ("pixels with no data (NaN)"). */
export const words = (code: string): string => typo(code.replace(/_/g, " "));

/** A number for display: a real minus sign, and no "−0.0" for a value that rounds to zero. */
export function num(v: number, decimals: number): string {
  const t = Math.abs(v).toFixed(decimals);
  return v < 0 && Number(t) !== 0 ? `\u2212${t}` : t;
}

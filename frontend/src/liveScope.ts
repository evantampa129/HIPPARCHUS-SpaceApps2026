// Honest scope of a live answer. When a run says "We can't tell" or has only a few comparable pairs, the page says exactly what was
// checked and what was not, with every number read from the run itself. Wording and display only: no method, threshold or rejection rule is touched here.
// No runtime imports, so a node:test file can load this module alone.

/** Fewer comparable pairs than this count as "few usable pairs" for the sentence below (display only; it decides nothing about the result). */
export const FEW_PAIRS = 3;

// The parts of a run's epochs and issues that this note reads.
type Issue = { code: string; severity: string; message: string };
type EpochLike = { usable: boolean; issues: Issue[] };
// The parts of a run that the note reads.
export interface ScopeInput {
  detector: string; n_epochs: number; n_usable: number;
  epoch_cap?: { used: number; available: number };
  epochs: EpochLike[]; comparisons: unknown[];
  target_evidence?: unknown;
}

// Words in an issue message that mark saturation; and a small count-with-noun helper.
const SATURATION = /SATURAT|OVERFLOW|BLOOM/i;
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The first reason an epoch was rejected, in plain words (a count of epochs per reason is read from the run's own issues). */
function reason(e: EpochLike): string | null {
  const bad = e.issues.find((i) => i.severity === "reject");
  if (!bad) return e.usable ? null : "other quality problems";
  switch (bad.code) {
    case "flagged_pixels": return SATURATION.test(bad.message) ? "flagged pixels (saturation)" : "flagged pixels";
    case "nan_pixels": return "missing values on the star";
    case "bad_variance": return "a missing or invalid noise estimate";
    case "off_edge": return "the star too near the edge of the cutout";
    case "bad_wavelength": return "an unusable wavelength";
    default: return "other quality problems";
  }
}

/** One plain sentence or null. `kind` is the chip kind the result already shows ("refused" is "We can't tell"). */
export function scopeNote(r: ScopeInput, kind: string | null): string | null {
  if (r.target_evidence || !kind) return null;
  if (kind !== "refused" && r.comparisons.length >= FEW_PAIRS) return null;
  const checked = r.n_epochs;
  if (checked <= 0) return null;
  const available = Math.max(r.epoch_cap?.available ?? checked, checked);
  const det = r.detector.replace(/^SPHEREx-/, "");
  const counts = new Map<string, number>();
  for (const e of r.epochs) { const why = reason(e); if (why) counts.set(why, (counts.get(why) ?? 0) + 1); }
  const rejected = [...counts.entries()].sort((a, b) => b[1] - a[1]);
  const nRejected = rejected.reduce((s, [, n]) => s + n, 0);
  let why: string;
  if (nRejected === 0) why = `${plural(r.n_usable, "photo passed", "photos passed")} the quality checks`;
  else if (nRejected === checked) why = rejected.length === 1 ? `${checked === 1 ? "it" : checked === 2 ? "both" : `all ${checked}`} had ${rejected[0][0]}` : `none passed the quality checks (${rejected.map(([w, n]) => `${n} had ${w}`).join(", ")})`;
  else why = `${r.n_usable} passed the quality checks and ${nRejected} did not (${rejected.map(([w, n]) => `${n} had ${w}`).join(", ")})`;
  const pairs = kind === "refused" ? "" : ` They give ${plural(r.comparisons.length, "pair", "pairs")} that can be compared.`;
  const rest = available - checked;
  const tail = rest > 0 ? ` The other ${rest} were not checked in this quick look.` : " Every image of this detector was checked.";
  return `We checked ${checked} of ${available} ${available === 1 ? "image" : "images"} on detector ${det}; ${why}.${pairs}${tail}`;
}

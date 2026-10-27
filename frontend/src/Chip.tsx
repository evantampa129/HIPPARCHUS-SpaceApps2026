// HIPPARCHUS: one chip for the three verdict words. The label is text (and a symbol), so colour is never the only signal.
export type ChipKind = "changed" | "likely" | "refused" | "notsig";
export const CHIPS: Record<ChipKind, { text: string; mark: string }> = {
  changed: { text: "Changed", mark: "▲" },
  // Owner decision 2026-12-15 (audit C1): a change whose comparison star differs by more than the calibration floor (so a calibration shift cannot be ruled out) is "likely", not confirmed.
  likely: { text: "Likely changed", mark: "▲" },
  refused: { text: "We can't tell", mark: "✕" },
  notsig: { text: "No clear change", mark: "≈" },
};
/** A "likely" verdict whose pairs all fail the cautious calibration allowance (the pair is statistically different, but the change is not confirmed) is shown with a neutral chip,
 *  never an upward arrow. Display only: the verdict class is still "likely" (frontend/src/verdict.ts, mirrored in backend/hipparchus/display_verdict.py). */
export const CAUTIOUS_CHIP = { text: "Not confirmed", mark: "≈" };
export const chipFor = (kind: ChipKind, cautious = false) => (kind === "likely" && cautious ? CAUTIOUS_CHIP : CHIPS[kind]);
export function Chip({ kind, cautious = false }: { kind: ChipKind; cautious?: boolean }) {
  const c = chipFor(kind, cautious);
  return <span className={`chip chip-${kind}${kind === "likely" && cautious ? " chip-cautious" : ""}`} data-testid={`chip-${kind}`}><span aria-hidden="true">{c.mark}</span> {c.text}</span>;
}

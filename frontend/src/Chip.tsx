// HIPPARCHUS: one chip for the three verdict words. The label is text (and a symbol), so colour is never the only signal.
export type ChipKind = "changed" | "likely" | "refused" | "notsig";
export const CHIPS: Record<ChipKind, { text: string; mark: string }> = {
  changed: { text: "Changed", mark: "▲" },
  // Owner decision 2026-12-15 (audit C1): a change whose comparison star differs by more than the calibration floor (so a calibration shift cannot be ruled out) is "likely", not confirmed.
  likely: { text: "Likely changed", mark: "▲" },
  refused: { text: "We can't tell", mark: "✕" },
  notsig: { text: "No clear change", mark: "≈" },
};
export function Chip({ kind }: { kind: ChipKind }) {
  const c = CHIPS[kind];
  return <span className={`chip chip-${kind}`} data-testid={`chip-${kind}`}><span aria-hidden="true">{c.mark}</span> {c.text}</span>;
}

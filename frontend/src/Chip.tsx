// HIPPARCHUS: one chip for the three verdict words. The label is text (and a symbol), so colour is never the only signal.
export type ChipKind = "changed" | "refused" | "notsig";
export const CHIPS: Record<ChipKind, { text: string; mark: string }> = {
  changed: { text: "CHANGED", mark: "▲" },
  refused: { text: "REFUSED", mark: "✕" },
  notsig: { text: "NOT SIGNIFICANT", mark: "–" },
};
export function Chip({ kind }: { kind: ChipKind }) {
  const c = CHIPS[kind];
  return <span className={`chip chip-${kind}`} data-testid={`chip-${kind}`}><span aria-hidden="true">{c.mark}</span> {c.text}</span>;
}

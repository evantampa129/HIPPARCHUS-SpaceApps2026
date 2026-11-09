// Pure helpers of the trust map (a grid of epoch pairs coloured by what hipparchus does with each pair), of the first-run hint and of the messages for empty or
// refused results. DISPLAY ONLY: the verdict of every pair comes from GET /explore/trust_map/{aid}, which calls the production compatibility rule; nothing here decides
// whether a pair can be compared. No imports, so the unit tests transpile and load this file alone.

// Shapes of the trust map: a pair kind, one epoch, one cell of the grid, and the whole map.
export type CellKind = "comparison" | "null_test" | "refused" | "not_measured";
export interface TrustEpoch { obs_id: string; date_obs: string; mjd: number | null; wavelength_um: number | null; usable: boolean }
export interface TrustCell { i: number; j: number; kind: CellKind; codes: string[]; reasons: string[] }
export interface TrustMapData { analysis_id: string; n_epochs: number; counts: Record<string, number>; epochs: TrustEpoch[]; cells: TrustCell[] }

// The kinds of cell with their labels and meanings.
export const KINDS: { kind: CellKind; label: string; meaning: string }[] = [
  { kind: "comparison", label: "Comparison", meaning: "Valid pair: same detector, matching wavelength, clean pixels. Measured." },
  { kind: "null_test", label: "Null test", meaning: "Two exposures of the same visit, minutes apart: nothing should change, so this checks the method." },
  { kind: "refused", label: "Refused", meaning: "HIPPARCHUS will not compare these two exposures; the reason is on hover." },
  { kind: "not_measured", label: "Not measured", meaning: "The rules allow it but no measurement was stored for this pair." },
];

// A count with its noun, in the plural when needed.
const plural = (n: number, one: string, many = one + "s") => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

/** One sentence with the number of epochs, the number of pairs and how they split. */
export function countsSentence(d: TrustMapData): string {
  const total = d.cells.length;
  if (d.n_epochs === 0) return "No epochs, so no pairs.";
  const parts = KINDS.filter((k) => (d.counts[k.kind] ?? 0) > 0).map((k) => `${(d.counts[k.kind] ?? 0).toLocaleString("en-US")} ${k.label.toLowerCase()}`);
  return `${plural(total, "pair")} of ${plural(d.n_epochs, "epoch")}: ${parts.length ? parts.join(", ") : "none classified"}.`;
}

// A wavelength in micrometres, or a note that it is unknown.
const wl = (v: number | null) => (v == null ? "wavelength unknown" : `${v.toFixed(3)} µm`);

/** The hover text of one cell: both dates and wavelengths, the kind, and the reasons of a refusal. */
export function cellTitle(d: TrustMapData, c: TrustCell): string {
  const a = d.epochs[c.i], b = d.epochs[c.j];
  const head = `${a.date_obs.slice(0, 10)} (${wl(a.wavelength_um)}) and ${b.date_obs.slice(0, 10)} (${wl(b.wavelength_um)}): ${KINDS.find((k) => k.kind === c.kind)?.label ?? c.kind}`;
  return c.reasons.length ? `${head}. ${c.reasons.join(" ")}` : head;
}

// A plain message for a result with nothing to compare.
export interface ResultMessage { tone: "empty" | "refused"; title: string; body: string }

/** A plain message when there is nothing to compare: no exposures, no usable epoch, or every pair refused. Null when there is at least one valid comparison. */
export function resultMessage(r: { n_epochs: number; n_usable: number; comparisons: unknown[]; null_tests: unknown[]; refused_pairs: Record<string, number> }): ResultMessage | null {
  if (r.n_epochs === 0) {
    return { tone: "empty", title: "No exposures found.", body: "The archive returned no SPHEREx exposure for this detector and position. Try another detector (D1 to D6), or check the coordinates and the field of view. You can also press one of the stored targets, which need no archive search." };
  }
  if (r.n_usable === 0) {
    return { tone: "refused", title: "No usable epoch, so nothing can be compared.", body: "Every exposure was rejected by the quality checks (flagged pixels on the star, missing data or noise estimate). The refusals are the result: the images are shown with their reasons, and no brightness is reported. To try next: another detector (D1 to D6), or a stored target." };
  }
  if (r.comparisons.length === 0) {
    const top = Object.entries(r.refused_pairs).sort((a, b) => b[1] - a[1])[0];
    return { tone: "refused", title: "Every pair was refused.", body: `Not one pair of exposures can be compared${top ? `; the most common reason is ${top[0].replace(/_/g, " ").replace("nan pixels", "pixels with no data (NaN)")} (${top[1].toLocaleString("en-US")} pairs)` : ""}. That is a result, not a failure: a comparison made anyway would measure the instrument, not the star.${r.null_tests.length ? " Same-visit null tests exist; they only check the method." : ""} To try next: open the Why not? list on the trust map to see the reasons, or try another detector or a stored target.` };
  }
  return null;
}

// The steps of the first-visit tour.
export const FIRST_RUN_STEPS = [
  { n: 1, title: "Pick a target", body: "Press one of the preset targets, or enter coordinates and a detector." },
  { n: 2, title: "Analyze epochs", body: "hipparchus checks every pair of exposures before it measures anything." },
  { n: 3, title: "Read the trust map", body: "Green pairs can be compared; refused pairs say why. Then open a comparison." },
  { n: 4, title: "Ask Why not?", body: "Click a refused square, or pick a pair from the list, to see a drawing of why it was refused." },
];

/** The step of the first-visit tour after moving by `d` (1 next, -1 back): always one of 0, 1, 2. */
export const tourMove = (i: number, d: number): number => Math.min(FIRST_RUN_STEPS.length - 1, Math.max(0, i + d));
/** Which part of the page a step points at; the last two steps are about the result, which does not exist yet. */
export const TOUR_TARGET: ("presets" | "analyze" | null)[] = ["presets", "analyze", null, null];

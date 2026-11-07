// The notice for a capped live analysis, and the label of the stored stability table. No imports, so the tests load it on its own.

export interface EpochCap { used: number; available: number }

/** The sentence to show when the server capped the analysis, else null. `published` is where the all-epoch result is. */
export function capNotice(cap: EpochCap | undefined | null): string | null {
  if (!cap || !(cap.used < cap.available)) return null;
  return `This live analysis used the first ${cap.used} of ${cap.available} epochs; the published result uses all ${cap.available}: see`;
}

/** Shown above the stability table: it comes from the stored robustness file, not from the analysis on this page. */
export const STABILITY_LABEL = "Stored result, all epochs";
export const STABILITY_NOTE = "This table is read from the stored evidence file for the whole series. It does not change with the number of epochs of the live analysis above.";

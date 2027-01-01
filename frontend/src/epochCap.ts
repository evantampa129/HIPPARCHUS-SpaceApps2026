// The notice for a capped live analysis, and the label of the stored stability table. No imports, so the tests load it on its own.

// How many epochs the server used out of those available, and the date span.
export interface EpochCap { used: number; available: number; first_date?: string; last_date?: string }

/** The sentence to show when the server capped the analysis, else null. `published` is where the all-epoch result is. */
export function capNotice(cap: EpochCap | undefined | null, stored = true): string | null {
  if (!cap || !(cap.used < cap.available)) return null;
  const span = cap.first_date && cap.last_date ? `, spread over ${cap.first_date}\u2013${cap.last_date}` : "";
  const used = `${cap.used} of ${cap.available} epochs used${span} (the first and the last epoch and an even spread between them)`;
  // Only a stored star has a published full run; a free search says just what it used.
  return stored ? `${used}; the published result uses all ${cap.available}: see` : `${used}.`;
}

/** What the stability table is: the stored run (all epochs of the stored evidence), never the live analysis shown above it. */
export function stabilityLabel(storedEpochs: number | null | undefined): string {
  return storedEpochs ? `Stored run, all ${storedEpochs} epochs` : "Stored run, all epochs";
}

/** The sentence under the label. `live` is the analysis on the page: when it used fewer epochs, its pairs are not the pairs of the table. */
export function stabilityNote(storedEpochs: number | null | undefined, live: { used: number; available: number } | null | undefined): string {
  const base = "This table was computed on the stored run, from the stored evidence file for the whole series. It does not change with the analysis above";
  if (live && storedEpochs && live.used < storedEpochs) {
    return `${base}: that live analysis used ${live.used} of ${live.available} epochs, so its strongest pair and the pair behind this table can differ.`;
  }
  return `${base}.`;
}

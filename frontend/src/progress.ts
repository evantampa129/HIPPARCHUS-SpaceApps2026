// Progress of a running live analysis: the page makes up an id, sends it with /analyze and polls GET /progress/<id>. Import-free so node can test it.
// What the server reports about a running analysis.
export interface Progress { stage: string; downloaded: number; checked: number; n: number; pairs_done: number; pairs_total: number; stored?: boolean; message?: string | null }

/** 16 hexadecimal digits, the shape the server accepts (8 to 32). */
export function newProgressId(random: (a: Uint8Array) => Uint8Array = (a) => crypto.getRandomValues(a)): string {
  return Array.from(random(new Uint8Array(8))).map((b) => b.toString(16).padStart(2, "0")).join("");
}

// A count written with thousands separators.
const nf = (x: number) => x.toLocaleString("en-US");

/** The sentence under the busy message, or null when there is nothing to say (no data yet, finished, or an id the server does not know). */
export function progressText(p: Progress | null | undefined): string | null {
  if (!p) return null;
  // The server says in its own words when the run reads a stored result (no archive download).
  if (p.stored && p.message) return p.message;
  if (p.stage === "archive") return "Step 1 of 4: asking the IRSA archive which exposures cover this position.";
  if (p.stage === "waiting") return "Another request for the same position is already running; waiting for its result.";
  if (p.stage === "download") {
    // Only the step that is running now (downloads first, then the quality checks), never two steps at once.
    if (p.n <= 0) return "Step 2 of 4: no exposure of this detector covers the position.";
    return p.downloaded < p.n ? `Step 2 of 4: downloading cutouts, ${nf(p.downloaded)} of ${nf(p.n)}.` : `Step 3 of 4: quality checks, ${nf(p.checked)} of ${nf(p.n)}.`;
  }
  if (p.stage === "wise") return p.n > 0 ? `Getting WISE pictures from IRSA: ${nf(p.checked)} of ${nf(p.n)} files.` : "Asking IRSA which WISE pictures cover this position.";
  if (p.stage === "pairs") return `Step 4 of 4: comparing pairs, ${nf(p.pairs_done)} of ${nf(p.pairs_total)}.`;
  return null;
}

/** Overall fraction 0..1 (archive 5 %, downloads and checks 70 %, pairs 25 %); null when it cannot be told. */
export function progressFraction(p: Progress | null | undefined): number | null {
  if (!p || p.stage === "unknown" || p.stage === "waiting" || p.stage === "done") return p?.stage === "done" ? 1 : null;
  const clamp = (x: number) => Math.min(1, Math.max(0, x));
  if (p.stage === "archive") return 0.02;
  if (p.stage === "download") return p.n > 0 ? 0.05 + 0.7 * clamp((p.downloaded + p.checked) / (2 * p.n)) : 0.05;
  if (p.stage === "pairs") return 0.75 + 0.25 * (p.pairs_total > 0 ? clamp(p.pairs_done / p.pairs_total) : 1);
  return null;
}

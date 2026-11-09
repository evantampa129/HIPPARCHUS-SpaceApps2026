// HIPPARCHUS: the fixed badge at the top of every result: where the result comes from. No imports, so the tests load it on their own.
// "Stored result": the numbers were made beforehand and are read from stored files. "Live quick look (n of N images)": a live run on the archive, n of the N images of this detector.
// The notes under the badge no longer repeat these words or these counts.

// The parts of a result that decide its badge, and the badge.
export interface BadgeInput {
  stored_result?: unknown; stored_example?: unknown; target_evidence?: unknown;
  n_epochs: number; epoch_cap?: { used: number; available: number } | null;
}
export interface Badge { kind: "stored" | "live"; text: string }

// Stored result, or a live quick look with its image counts.
export function resultBadge(r: BadgeInput): Badge {
  if (r.stored_result || r.stored_example || r.target_evidence) return { kind: "stored", text: "Stored result" };
  const n = r.epoch_cap?.used ?? r.n_epochs, all = Math.max(r.epoch_cap?.available ?? r.n_epochs, n);
  return { kind: "live", text: `Live quick look (${n} of ${all} images)` };
}

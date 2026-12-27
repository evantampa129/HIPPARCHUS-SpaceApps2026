// The sentence under "Archive answer" when a listing did not come from a live query. It says which of these happened: a stored result, offline mode,
// a pause of live queries, or a real archive failure. No imports, so the unit test transpiles and loads this file alone.
export interface ArchiveAnswer { archive_status: string; archive_errors?: string[]; target_evidence?: unknown; stored_result?: unknown; stored_example?: unknown }

export function archiveNote(r: ArchiveAnswer): string | null {
  if (r.archive_status === "live") return null;
  if (r.archive_status === "partial") return "One SPHEREx release could not be queried (IRSA returned an error), so exposures from it are missing here.";
  const errors = r.archive_errors ?? [];
  const has = (re: RegExp) => errors.some((e) => re.test(e));
  // A stored result comes first: whatever the archive is doing now, this answer was never meant to come from it.
  if (r.stored_result || r.stored_example || r.target_evidence || has(/^stored (result|example)/i)) return "Stored result: these exposures come from a stored listing, and IRSA is not queried for it.";
  if (has(/offline mode/i)) return "Offline mode: IRSA is not queried; these exposures come from a stored listing.";
  if (has(/live archive queries are paused/i)) return "Live archive queries are paused for this position; these exposures come from a stored listing.";
  if (errors.length) return "The IRSA query failed; these exposures come from a listing saved earlier.";
  return "These exposures come from a listing saved earlier.";
}

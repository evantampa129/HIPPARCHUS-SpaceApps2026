/** The label every number from a run carries: which run (its id), whether it is a stored or a live run, when it was made, and how many epochs it holds.
 *  A number on the page never appears without this label next to its heading (frontend/tests/runtag.test.mjs and the e2e test check it). */
export interface RunInfo { id: string; source: "stored" | "stored result" | "live" | "cached"; date: string; epochs: number }

// Round A4, item 9: a stored result (a stored star, or the stored asteroid example) is shown as "stored result" with no date. Its generated_at is the day the server
// built the page from the stored files, which is not the day the result was made, so no date is claimed for it.
export function runInfo(r: { analysis_id: string; target_evidence?: unknown; stored_result?: unknown; stored_example?: unknown; generated_at: string; n_epochs: number; archive_status?: string }): RunInfo {
  if (r.stored_result || r.stored_example) return { id: r.analysis_id, source: "stored result", date: "", epochs: r.n_epochs };
  return { id: r.analysis_id, source: r.target_evidence ? "stored" : r.archive_status === "live" ? "live" : "cached", date: (r.generated_at || "").slice(0, 10), epochs: r.n_epochs };
}

// Item 0.5 (final list): no date of any kind in the tag. "cached" reads "cached result"; the RunInfo still carries date for callers, but it is never shown.
export function describeRun(i: RunInfo): string {
  const id = /^[0-9a-f]{16}$/.test(i.id) ? i.id.slice(0, 8) : i.id;
  const source = i.source === "cached" ? "cached result" : i.source;
  return `Run ${id} (${source}, ${i.epochs} ${i.epochs === 1 ? "epoch" : "epochs"})`;
}

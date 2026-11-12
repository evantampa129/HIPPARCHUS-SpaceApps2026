/** The label every number from a run carries: which run (its id), whether it is a stored or a live run, when it was made, and how many epochs it holds.
 *  A number on the page never appears without this label next to its heading (frontend/tests/runtag.test.mjs and the e2e test check it). */
export interface RunInfo { id: string; source: "stored" | "live" | "cached"; date: string; epochs: number }

export function runInfo(r: { analysis_id: string; target_evidence?: unknown; generated_at: string; n_epochs: number; archive_status?: string }): RunInfo {
  return { id: r.analysis_id, source: r.target_evidence ? "stored" : r.archive_status === "live" ? "live" : "cached", date: (r.generated_at || "").slice(0, 10), epochs: r.n_epochs };
}

export function describeRun(i: RunInfo): string {
  const day = i.date ? `, ${i.date}` : "";
  const id = /^[0-9a-f]{16}$/.test(i.id) ? i.id.slice(0, 8) : i.id;
  return `Run ${id} (${i.source}${day}, ${i.epochs} ${i.epochs === 1 ? "epoch" : "epochs"})`;
}

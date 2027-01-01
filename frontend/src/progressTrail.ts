// HIPPARCHUS: the stage trail and the honest time left of a live run. Import-free so node can test it. Display only; nothing here changes a result.
// The progress counts this module reads, and one step of the trail.
export interface TrailProgress { stage: string; downloaded: number; checked: number; n: number; pairs_done: number; pairs_total: number; stored?: boolean }
export interface TrailStep { id: "archive" | "download" | "measure" | "compare"; label: string; state: "done" | "now" | "next" }

// The four steps, in the order they run.
const ORDER = ["archive", "download", "measure", "compare"] as const;

/** Which of the four steps is running: the server's stage plus its counts (downloads first, then the quality checks, then the pairs). */
export function currentStep(p: TrailProgress): (typeof ORDER)[number] | null {
  if (p.stage === "archive") return "archive";
  if (p.stage === "download") return p.n > 0 && p.downloaded >= p.n ? "measure" : "download";
  if (p.stage === "pairs") return "compare";
  return null;
}

/** "Asking the archive → Downloading images 3 of 8 → Measuring → Comparing", each with its state. Null for a stored result, a finished run or an unknown stage. */
export function trail(p: TrailProgress | null | undefined): TrailStep[] | null {
  if (!p || p.stored) return null;
  const cur = currentStep(p);
  if (!cur) return null;
  const labels: Record<(typeof ORDER)[number], string> = {
    archive: "Asking the archive",
    download: p.stage === "download" && cur === "download" && p.n > 0 ? `Downloading images ${p.downloaded} of ${p.n}` : "Downloading images",
    measure: cur === "measure" && p.n > 0 ? `Measuring ${p.checked} of ${p.n}` : "Measuring",
    compare: cur === "compare" && p.pairs_total > 0 ? `Comparing ${p.pairs_done} of ${p.pairs_total}` : "Comparing",
  };
  const at = ORDER.indexOf(cur);
  return ORDER.map((id, i) => ({ id, label: labels[id], state: i < at ? "done" : i === at ? "now" : "next" }));
}

/** An honest time left, or null when it cannot be told. It uses only this run's own pace, and only after enough has happened for the pace to mean something
 *  (10 % of the work and 10 s). It never promises: the text says "about", rounds up to half-minutes and says it can change. */
export function timeLeftText(fraction: number | null, elapsedSeconds: number): string | null {
  if (fraction === null || !Number.isFinite(fraction) || !Number.isFinite(elapsedSeconds)) return null;
  if (fraction < 0.1 || fraction >= 0.995 || elapsedSeconds < 10) return null;
  const left = (elapsedSeconds * (1 - fraction)) / fraction;
  if (!Number.isFinite(left) || left < 0) return null;
  if (left < 20) return "Less than half a minute left, by this run's own pace; this can change.";
  const halves = Math.ceil(left / 30) / 2;
  const t = halves < 1 ? "under a minute" : `about ${halves % 1 ? halves.toFixed(1) : halves} minute${halves === 1 ? "" : "s"}`;
  return `${t[0].toUpperCase()}${t.slice(1)} left, by this run's own pace; this can change.`;
}

/** The line under a LIVE run's trail. Until the run's own pace can be told it says so ("Time left: estimating…"); then the estimate of timeLeftText; near the end, nothing. */
export const ESTIMATING_TEXT = "Time left: estimating…";
export function timeLeftLine(fraction: number | null, elapsedSeconds: number, live: boolean): string | null {
  const est = timeLeftText(fraction, elapsedSeconds);
  if (est) return est;
  if (!live) return null;
  const nearEnd = fraction !== null && Number.isFinite(fraction) && fraction >= 0.995;
  return nearEnd ? null : ESTIMATING_TEXT;
}

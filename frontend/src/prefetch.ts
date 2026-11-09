// HIPPARCHUS: warm-up of the three stored results (RW Aurigae, Barnard's Star, WISE 0855) once the home page is idle, so the first click opens fast.
// Only the STORED route is ever asked (GET /explore/stored_preset/<id>/analysis: read from this server's own stored files, never a live run, never the archive),
// and only for a star whose stored result this server says it holds. Nothing is asked when the visitor saves data or the connection is slow.
import { get } from "./api";
import { storedPresetAnalysisPath } from "./movers";

import { PREFETCH_IDS } from "./prefetchRules";
export { idsToPrefetch, mayPrefetch, warmFromLink } from "./prefetchRules";
// Answers already asked for, by path; and whether the visitor has started something.
const warm = new Map<string, Promise<unknown>>();
let engaged = false;
/** The visitor has started something (a result, a run, a link): the idle warm-up asks for nothing more, so it never competes with a page action or a navigation. */
export function stopWarmUp(): void { engaged = true; }

/** Ask for the stored results one after the other (never in parallel), when the browser is idle. Returns a function that stops it. */
export function startPrefetch(ids: string[]): () => void {
  let stopped = false;
  const idle = (fn: () => void) => ("requestIdleCallback" in window ? (window as unknown as { requestIdleCallback: (f: () => void, o?: { timeout: number }) => number }).requestIdleCallback(fn, { timeout: 4000 }) : globalThis.setTimeout(fn, 1500) as unknown as number);
  const run = async () => {
    for (const id of ids) {
      if (stopped || engaged) return;
      const path = storedPresetAnalysisPath(id);
      if (warm.has(path)) continue;
      const p = get<unknown>(path, {});
      warm.set(path, p);
      try { await p; } catch { warm.delete(path); }   // a miss changes nothing: the click then asks as before
    }
  };
  idle(() => { if (!stopped && !engaged) void run(); });
  return () => { stopped = true; };
}

/** The warmed answer for a stored path, used once (a later open asks again, so the page never shows an old result). Null when there is none. */
export function takeWarm<T>(path: string): Promise<T> | null {
  const p = warm.get(path);
  if (!p) return null;
  warm.delete(path);
  return p as Promise<T>;
}

/** Ask for one stored result right now (no idle wait): used for a ?star= link, so it runs in parallel with the page's other first requests. A miss changes nothing. */
export function warmNow(id: string): void {
  const path = storedPresetAnalysisPath(id);
  if (warm.has(path)) return;
  const p = get<unknown>(path, {});
  warm.set(path, p);
  p.catch(() => warm.delete(path));
}

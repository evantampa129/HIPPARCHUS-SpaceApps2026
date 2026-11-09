// The "Capacity" line: when the server refuses a request because of a limit, say WHICH limit it was, WHEN it lets the visitor in again, and that the stored
// targets still work. No imports, so the tests load it on their own. The wording follows the messages of backend/hipparchus/guard.py and budget.py.

// The kinds of limit the server can report.
export type CapacityKind = "visitor-rate" | "running" | "busy" | "daily-budget" | "budget-unavailable";

// What a refusal means for the visitor: which limit, when it resets, what still works.
export interface Capacity {
  kind: CapacityKind;
  /** Which limit was reached, in plain words. */
  limit: string;
  /** When the visitor can try again, in plain words. */
  resets: string;
  /** What still works. */
  works: string;
}

const PRESETS = "The stored targets (RW Aurigae, Barnard's Star, WISE 0855) and Judge Mode still work.";

/** "in 11 min 38 s" for short waits, "in about 3 h 20 min" for long ones. */
export function inText(seconds: number): string {
  const s = Math.max(1, Math.round(seconds));
  if (s < 60) return `in ${s} s`;
  if (s < 3600) return `in ${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
  return `in about ${Math.floor(s / 3600)} h ${String(Math.round((s % 3600) / 60)).padStart(2, "0")} min`;
}

/** The UTC clock time at which `seconds` from `nowMs` falls, as "14:05 UTC". */
export function utcClock(nowMs: number, seconds: number): string {
  const d = new Date(nowMs + seconds * 1000);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} UTC`;
}

/** The limit behind a refusal, or null when the answer is not a capacity refusal (a 422 or a 404 is not). `retry` is the Retry-After in seconds, if any. */
export function describeCapacity(status: number, message: string, retry: number | null, nowMs: number): Capacity | null {
  if (status !== 429 && status !== 503) return null;
  const at = (s: number | null, fallback: string) => (s ? `${inText(s)} (about ${utcClock(nowMs, s)})` : fallback);
  if (/daily live .* budget .* used up/i.test(message)) {
    return { kind: "daily-budget", limit: "The shared daily budget of live archive requests for all visitors is used up.", resets: `It resets at 00:00 UTC, ${at(retry, "after midnight UTC")}.`, works: PRESETS };
  }
  if (/budget state is unavailable/i.test(message)) {
    return { kind: "budget-unavailable", limit: "Live analysis is paused on this server.", resets: `The server checks again ${at(retry, "later")}.`, works: PRESETS };
  }
  if (/already have a request running/i.test(message)) {
    return { kind: "running", limit: "One live request per visitor at a time: yours is still running.", resets: `You can start another when it ends, or ${at(retry, "in a moment")}.`, works: PRESETS };
  }
  if (/server is busy/i.test(message)) {
    return { kind: "busy", limit: "The server is running as many live analyses as it can at once.", resets: `Try again ${at(retry, "in a minute")}.`, works: PRESETS };
  }
  return { kind: "visitor-rate", limit: "Your own limit of requests per hour from this address is reached (live analyses are limited more strictly than searches).", resets: `Your allowance returns ${at(retry, "within the hour")}.`, works: PRESETS };
}

// The wait shown after the server refuses a request with HTTP 429. No imports, so the tests load it on its own.

/** Seconds from a Retry-After header (delta-seconds form), or null when it is missing or not a positive whole number. */
export function retrySeconds(header: string | null | undefined): number | null {
  if (header == null || !/^\d{1,6}$/.test(header.trim())) return null;
  const n = Number(header.trim());
  return n > 0 ? n : null;
}

/** Whole seconds left until `until` (a clock time in ms), never negative. */
export function secondsLeft(until: number, now: number): number {
  return Math.max(0, Math.ceil((until - now) / 1000));
}

/** "11 min 38 s", "42 s". */
export function waitText(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  return s >= 60 ? `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s` : `${s} s`;
}

/** The server's refusal without its own "Try again in N s." tail, because the page shows a countdown that ticks. */
export function withoutWait(message: string): string {
  return message.replace(/\s*Try again in \d+ s\.?\s*$/, "").trim();
}

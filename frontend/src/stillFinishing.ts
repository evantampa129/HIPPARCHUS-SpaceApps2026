// HIPPARCHUS: the one sentence for "your previous live run is still finishing on the server". Import-free so node can test it. Display only.
/** How long the page tells the visitor to wait when the server has not said (the guard's own Retry-After for a running request is 30 s). */
export const FINISH_WAIT_SECONDS = 30;

/** The one message, with the seconds left; at zero it says the visitor can try now and what a repeat refusal means. */
export function stillFinishingText(secondsLeft: number): string {
  const s = Math.max(0, Math.round(secondsLeft));
  if (s > 0) return `Your previous run is still finishing on the server; you can start another in ${s >= 60 ? `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s` : `${s} s`}.`;
  return "You can start another live run now. If the server still says one is running, wait a little longer.";
}

// HIPPARCHUS: the words after Cancel on a live run. The server is asked to stop the run (POST /cancel/<id>); only a confirmed stop is said to be one.
export const CANCEL_HONEST = "Stopped waiting for the live run. The server may still finish it in the background; starting it again later may then be quicker.";
export const CANCEL_CONFIRMED = "Cancelled. The server stopped this run.";
// The note shown after cancelling; only a confirmed stop says the server stopped the run.
export function cancelNoteFor(status: string | null | undefined): string {
  return status === "cancelled" ? CANCEL_CONFIRMED : CANCEL_HONEST;
}

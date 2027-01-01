// HIPPARCHUS: the words after Cancel on a live run. The server is asked to stop the run (POST /cancel/<id>); only a confirmed stop is said to be one.
export const CANCEL_HONEST = "Stopped waiting for the live run. The server may still finish it in the background; starting it again later may then be quicker.";
/** Nothing was running on the server (a name search or a stored result): there is nothing that could still be finishing. */
export const CANCEL_NO_RUN = "Stopped waiting. No live run had started, so nothing is running on the server.";
export const CANCEL_CONFIRMED = "Cancelled. The server stopped this run.";
// The note shown after cancelling; only a confirmed stop says the server stopped the run.
export function cancelNoteFor(status: string | null | undefined): string {
  return status === "cancelled" ? CANCEL_CONFIRMED : CANCEL_HONEST;
}

// HIPPARCHUS: pure helpers for the NEOSSat (CADC) card. No runtime imports (tests/neossat.test.mjs transpiles this file alone).
// One NEOSSat observation listed by CADC, and how many are shown at first.
export interface NeossatObs { observation_id: string; date: string | null; exposure_s: number | null; url: string; preview_url?: string | null }
export const NEOSSAT_SHOWN = 3;
/** The server's list stops at this many; when it is reached, the true count at CADC may be higher. */
export const NEOSSAT_LIST_LIMIT = 25;
/** A preview address is only ever one on CADC itself (the browser loads it from there; nothing passes through this server). */
export function safePreview(u: string | null | undefined): string | null { return typeof u === "string" && /^https:\/\/ws\.cadc-ccda\.hia-iha\.nrc-cnrc\.gc\.ca\//.test(u) ? u : null; }
/** The entries shown (the newest few) and the sentence that says how many are not shown. */
export function shownObservations(a: NeossatAnswer): { shown: NeossatObs[]; more: string | null } {
  const shown = a.observations.slice(0, NEOSSAT_SHOWN), rest = a.observations.length - shown.length;
  const stops = a.observations.length >= NEOSSAT_LIST_LIMIT;   // the list itself stops there, so CADC may hold more than the list says
  return { shown, more: rest > 0 ? (stops ? `At least ${rest} more ${rest === 1 ? "is" : "are"} listed at CADC; the ${NEOSSAT_SHOWN} newest are shown.` : `${rest} more ${rest === 1 ? "is" : "are"} listed at CADC; the ${NEOSSAT_SHOWN} newest are shown.`) : null };
}
// The whole answer of the server for one position.
export interface NeossatAnswer { status: "ok" | "unavailable"; reason: string | null; archive: string; credit: string; acknowledgement?: string; note: string; radius_deg: number; observations: NeossatObs[] }

// Server path of the search at a position.
export const neossatPath = (ra: number, dec: number) => `/explore/neossat?ra=${encodeURIComponent(ra.toFixed(6))}&dec=${encodeURIComponent(dec.toFixed(6))}`;

// True when a response has a known status and an observation list.
export function validNeossat(v: unknown): v is NeossatAnswer {
  const a = v as NeossatAnswer | null;
  return !!a && (a.status === "ok" || a.status === "unavailable") && Array.isArray(a.observations);
}

/** One sentence for the answer: how many observations cover the position, or why we cannot say. "None found" is only said for a real empty answer. */
export function neossatSummary(a: NeossatAnswer): string {
  if (a.status !== "ok") return `NEOSSat observations could not be listed: ${a.reason ?? "unavailable"}`;
  const n = a.observations.length;
  if (n === 0) return a.reason ?? "CADC lists no NEOSSat observation that covers this position.";
  return `CADC lists ${n} NEOSSat observation${n === 1 ? "" : "s"} that cover${n === 1 ? "s" : ""} this position (newest first${n >= NEOSSAT_LIST_LIMIT ? `; the list stops at ${NEOSSAT_LIST_LIMIT}, so there may be more` : ""}).`;
}

/** A failed request in plain words: never the server's raw JSON (a float_parsing error body, for instance). */
export function neossatErrorText(message: string | null): string {
  const m = message ?? "";
  if (/^\s*[\[{]/.test(m) || /float_parsing|"loc"|"type"|"msg"/.test(m)) return "The NEOSSat service did not accept the request. Try again, or open the CADC archive directly.";
  if (/^5\d\d\b/.test(m) || /unavailable|timeout|timed out|Failed to fetch/i.test(m)) return "The CADC archive is unavailable at the moment. Try again later.";
  return m.length > 0 && m.length < 160 ? m : "The NEOSSat list is unavailable at the moment.";
}

/** The exposure as a rounded number with its unit ("1.1 s"), or "unknown". Display only. */
export function exposureText(s: number | null | undefined): string {
  if (s == null || !Number.isFinite(s)) return "unknown";
  const r = s >= 100 ? Math.round(s) : Math.round(s * 10) / 10;
  return `${Number.isInteger(r) ? r : r.toFixed(1)} s`;
}

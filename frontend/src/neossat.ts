// HIPPARCHUS: pure helpers for the NEOSSat (CADC) card. No runtime imports (tests/neossat.test.mjs transpiles this file alone).
export interface NeossatObs { observation_id: string; date: string | null; exposure_s: number | null; url: string }
export interface NeossatAnswer { status: "ok" | "unavailable"; reason: string | null; archive: string; credit: string; note: string; radius_deg: number; observations: NeossatObs[] }

export const neossatPath = (ra: number, dec: number) => `/explore/neossat?ra=${encodeURIComponent(ra.toFixed(6))}&dec=${encodeURIComponent(dec.toFixed(6))}`;

export function validNeossat(v: unknown): v is NeossatAnswer {
  const a = v as NeossatAnswer | null;
  return !!a && (a.status === "ok" || a.status === "unavailable") && Array.isArray(a.observations);
}

/** One sentence for the answer: how many observations cover the position, or why we cannot say. "None found" is only said for a real empty answer. */
export function neossatSummary(a: NeossatAnswer): string {
  if (a.status !== "ok") return `NEOSSat observations could not be listed: ${a.reason ?? "unavailable"}`;
  const n = a.observations.length;
  if (n === 0) return a.reason ?? "CADC lists no NEOSSat observation that covers this position.";
  return `CADC lists ${n} NEOSSat observation${n === 1 ? "" : "s"} that cover${n === 1 ? "s" : ""} this position (newest first${n >= 25 ? "; the list stops at 25" : ""}).`;
}

/** A failed request in plain words: never the server's raw JSON (a float_parsing error body, for instance). */
export function neossatErrorText(message: string | null): string {
  const m = message ?? "";
  if (/^\s*[\[{]/.test(m) || /float_parsing|"loc"|"type"|"msg"/.test(m)) return "The NEOSSat service did not accept the request. Try again, or open the CADC archive directly.";
  if (/^5\d\d\b/.test(m) || /unavailable|timeout|timed out|Failed to fetch/i.test(m)) return "The CADC archive is unavailable at the moment. Try again later.";
  return m.length > 0 && m.length < 160 ? m : "The NEOSSat list is unavailable at the moment.";
}

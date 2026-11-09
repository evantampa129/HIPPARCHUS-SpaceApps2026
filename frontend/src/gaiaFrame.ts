// Gaia DR3 positions on a frame, at the date of that frame. Types and pure helpers only (tests/gaiaFrame.test.mjs transpiles this file alone).
// The data come from GET /explore/pixels/{aid}/epoch/{obs}/gaia (backend/hipparchus/gaia_frame.py); the page only draws them.
// One catalogue source placed on the frame, and the whole answer for one frame.
export interface GaiaSource { id: string; g: number | null; ra: number; dec: number; x: number; y: number; moves: boolean }
export interface GaiaFrame {
  label: string; catalogue: string; epoch_year: number; shape: number[]; status: "ok" | "unavailable"; reason: string | null;
  server?: string; n_in_frame?: number; sources: GaiaSource[];
}

// Server paths of the Gaia and the CatWISE sources of one epoch.
export const gaiaPath = (aid: string, obsId: string) => `/explore/pixels/${aid}/epoch/${obsId}/gaia`;

export const catwisePath = (aid: string, obsId: string) => `/explore/pixels/${aid}/epoch/${obsId}/catwise`;

// True when a response has a source list, a two-number shape and a known status.
export function validGaia(g: unknown): g is GaiaFrame {
  const t = g as GaiaFrame | null;
  return !!t && Array.isArray(t.sources) && Array.isArray(t.shape) && t.shape.length === 2 && (t.status === "ok" || t.status === "unavailable");
}

// The caption under the frame: what is drawn, for which date, and what it is not.
export function gaiaCaption(g: GaiaFrame, name = "Gaia DR3"): string {
  if (g.status !== "ok") return `${name} positions are not shown: ${g.reason ?? "unavailable"}`;
  const n = g.sources.length;
  const moving = g.sources.filter((s) => s.moves).length;
  // Say when the overlay is capped (the server keeps the 150 brightest of the n_in_frame sources of a crowded field).
  const capped = g.n_in_frame != null && g.n_in_frame > n ? ` (the ${n} brightest of ${g.n_in_frame}; the overlay is capped at ${n})` : "";
  // The proper-motion values and the 500 mas per year limit are correct; but beside a very bright, fast star (Barnard's Star) CatWISE lists many spurious entries of its glare that carry the star's own motion.
  const spuriousNote = name.startsWith("CatWISE") && moving >= 10 && moving >= 0.25 * n ? " Many fast-moving entries here are probably spurious fits of the glare of one very bright, fast star, not separate stars." : "";
  return `${g.catalogue}: ${n} source${n === 1 ? "" : "s"}${capped} in this frame, moved to ${g.epoch_year.toFixed(2)} with their proper motion${moving ? ` (${moving} fast-moving, ${name.startsWith("CatWISE") ? "drawn as purple diamonds, the same shape as the other CatWISE sources" : "drawn as squares"})` : ""}. Display only.${spuriousNote}`;
}

// The radius of a source mark in pixels of the frame: brighter sources are larger, between 0.6 and 1.6 pixels.
export const markRadius = (g: number | null): number => (g == null ? 0.6 : Math.min(1.6, Math.max(0.6, 1.6 - (g - 6) * 0.1)));

/** What the page says under the frame while an overlay is switched on but not drawn (loading, failed, or the frame is flagged and has no sources). Never silence. */
export function overlayStatus(name: string, g: GaiaFrame | null, failed: boolean, flaggedFrame: boolean): string | null {
  if (failed) return `${name} positions could not be loaded for this frame, so none are drawn.`;
  if (!g) return `Loading ${name} positions for this frame…`;
  if (g.status === "ok" && g.sources.length === 0) return `${name} lists no source inside this frame${flaggedFrame ? " (this frame is flagged; the overlay is drawn on flagged frames too)" : ""}, so nothing is drawn.`;
  return null;
}

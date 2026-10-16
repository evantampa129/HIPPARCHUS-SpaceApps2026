// Gaia DR3 positions on a frame, at the date of that frame. Types and pure helpers only (tests/gaiaFrame.test.mjs transpiles this file alone).
// The data come from GET /explore/pixels/{aid}/epoch/{obs}/gaia (backend/hipparchus/gaia_frame.py); the page only draws them.
export interface GaiaSource { id: string; g: number | null; ra: number; dec: number; x: number; y: number; moves: boolean }
export interface GaiaFrame {
  label: string; catalogue: string; epoch_year: number; shape: number[]; status: "ok" | "unavailable"; reason: string | null;
  server?: string; n_in_frame?: number; sources: GaiaSource[];
}

export const gaiaPath = (aid: string, obsId: string) => `/explore/pixels/${aid}/epoch/${obsId}/gaia`;

export const catwisePath = (aid: string, obsId: string) => `/explore/pixels/${aid}/epoch/${obsId}/catwise`;

export function validGaia(g: unknown): g is GaiaFrame {
  const t = g as GaiaFrame | null;
  return !!t && Array.isArray(t.sources) && Array.isArray(t.shape) && t.shape.length === 2 && (t.status === "ok" || t.status === "unavailable");
}

// The caption under the frame: what is drawn, for which date, and what it is not.
export function gaiaCaption(g: GaiaFrame, name = "Gaia DR3"): string {
  if (g.status !== "ok") return `${name} positions are not shown: ${g.reason ?? "unavailable"}`;
  const n = g.sources.length;
  const moving = g.sources.filter((s) => s.moves).length;
  return `${g.catalogue}: ${n} source${n === 1 ? "" : "s"} in this frame, moved to ${g.epoch_year.toFixed(2)} with their proper motion${moving ? ` (${moving} fast-moving, drawn as squares)` : ""}. Display only.`;
}

// The radius of a source mark in pixels of the frame: brighter sources are larger, between 0.6 and 1.6 pixels.
export const markRadius = (g: number | null): number => (g == null ? 0.6 : Math.min(1.6, Math.max(0.6, 1.6 - (g - 6) * 0.1)));

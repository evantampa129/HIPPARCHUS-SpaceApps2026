// HIPPARCHUS: pure helpers for the moving-object search. No runtime imports (tests/movers.test.mjs transpiles this file alone).
// Shapes of the moving-object answer: one frame of a track, the known-body match, a track, and the whole answer.
export interface MoverFrame { x: number; y: number; detected: boolean }
export interface MoverMatch { status: "matched" | "no_match" | "unavailable"; note: string; name?: string; separation_arcsec?: number }
export interface MoverTrack {
  id: number; n_detections: number; n_frames: number; n_visits: number; speed_arcsec_per_hour: number; bearing_deg: number; rms_arcsec: number;
  first_date: string; last_date: string; frames: Record<string, MoverFrame>; match: MoverMatch;
}
export interface MoversAnswer { status: "ok" | "too_few_frames" | "unavailable"; label: string; reason: string | null; n_frames: number; tracks: MoverTrack[]; what?: string; example?: boolean; shape?: number[]; ra?: number; dec?: number; detector?: string }

// Server paths: the search of one analysis, the stored example, and a stored star's result.
export const moversPath = (aid: string) => `/explore/movers/${aid}`;
/** The stored example: a known asteroid in stored cutouts (the same finder, compared with stored JPL Horizons positions). */
export const moverExamplePath = "/explore/mover_example";
/** The ordinary analysis of the seven stored frames of the example: built from the stored cutouts only, in any server mode (never /analyze, never the archive). */
export const moverExampleAnalysisPath = "/explore/mover_example/analysis";
// The stored result of a preset star, built only from the stored files of the server (no archive request).
export const storedPresetAnalysisPath = (id: string): string => `/explore/stored_preset/${id}/analysis`;

// True when a response has a known status, a track list and a label.
export function validMovers(v: unknown): v is MoversAnswer {
  const a = v as MoversAnswer | null;
  return !!a && (a.status === "ok" || a.status === "too_few_frames" || a.status === "unavailable") && Array.isArray(a.tracks) && typeof a.label === "string";
}

// Compass point of a bearing in degrees (0 is north, 90 is east).
const COMPASS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];
export const bearingWord = (deg: number): string => COMPASS[Math.round((((deg % 360) + 360) % 360) / 45) % 8];

/** One line per track: rate, direction, support, and the known-body note. */
export function trackLine(t: MoverTrack): string {
  const m = t.match.status === "matched" ? ` Matches a known small body: ${t.match.name} (${t.match.separation_arcsec} arcsec from the fitted position); a match, not a discovery.`
    : t.match.status === "no_match" ? " No known small body within 12 arcsec in JPL's identification service; that does not make it new." : ` ${t.match.note}`;
  return `Track ${t.id}: ${t.speed_arcsec_per_hour.toFixed(1)} arcsec per hour toward the ${bearingWord(t.bearing_deg)}, ${t.n_detections} detections in ${t.n_visits} visits.${m}`;
}

// The one sentence about how many tracks were found, or why no search was made.
export function moversSummary(a: MoversAnswer): string {
  if (a.status === "too_few_frames" || a.status === "unavailable") return a.reason ?? "Too few usable frames for a search.";
  const n = a.tracks.length;
  return n === 0 ? `No moving track was found in these ${a.n_frames} frames. That is not proof that nothing moves here.` : `${n} moving track${n === 1 ? "" : "s"} found in ${a.n_frames} frames.`;
}

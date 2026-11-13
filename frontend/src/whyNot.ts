// HIPPARCHUS: "Why not?" drawings for a refused pair (C1). DISPLAY ONLY: the verdict, the wavelength shift, the allowed shift and the flagged pixels all come from
// the production answers (/explore/compat, /explore/pixels/.../overlays); nothing here decides whether a pair can be compared. No imports of React, so tests load it alone.
import { runIndexSet } from "./overlays";
import type { TrustMapData } from "./trustMap";

export interface WavelengthRow { wavelength_a: number; wavelength_b: number; limit_um: number }
export interface WavelengthDrawing {
  lo: number; hi: number;            // the axis, in µm
  xa: number; xb: number;            // positions on a 0..W axis
  bandLo: number; bandHi: number;    // the allowed window around A, on the same axis
  shift: number; limit: number; within: boolean; W: number;
}
export const AXIS_W = 300;

/** Positions for the wavelength drawing: an axis wide enough for both wavelengths and the allowed window around the first one. */
export function wavelengthDrawing(r: WavelengthRow): WavelengthDrawing {
  const shift = Math.abs(r.wavelength_b - r.wavelength_a);
  const pad = Math.max(r.limit_um, shift) * 0.6;
  const lo = Math.min(r.wavelength_a - r.limit_um, r.wavelength_a, r.wavelength_b) - pad;
  const hi = Math.max(r.wavelength_a + r.limit_um, r.wavelength_a, r.wavelength_b) + pad;
  const x = (w: number) => ((w - lo) / (hi - lo)) * AXIS_W;
  return { lo, hi, xa: x(r.wavelength_a), xb: x(r.wavelength_b), bandLo: x(r.wavelength_a - r.limit_um), bandHi: x(r.wavelength_a + r.limit_um), shift, limit: r.limit_um, within: shift <= r.limit_um, W: AXIS_W };
}

export function wavelengthSentence(d: WavelengthDrawing): string {
  return d.within
    ? `The two wavelengths differ by ${d.shift.toFixed(3)} µm, inside the ${d.limit.toFixed(3)} µm allowed: wavelength is not the reason.`
    : `The star fell ${d.shift.toFixed(3)} µm apart on the filter, more than the ${d.limit.toFixed(3)} µm allowed (${(d.shift / d.limit).toFixed(1)} times), so a change in brightness could just be the star's spectrum.`;
}

export interface FlagCell { x: number; y: number; inAperture: boolean }
export interface FlagDrawing { nx: number; ny: number; cells: FlagCell[]; star: { x: number; y: number } | null; radius: number; nInAperture: number; planes: string[] }
interface Overlays {
  shape: [number, number];
  geometry: { x: number | null; y: number | null; aperture_radius_px: number; aperture_runs: number[] };
  flags: { available: boolean; planes: { name: string; role: string; n_in_aperture: number; runs: number[] }[] };
}

/** The pixels flagged "reject" by the pipeline, with those inside the star's aperture marked. Empty when the answer says no flags are available. */
export function flagDrawing(o: Overlays): FlagDrawing {
  const [ny, nx] = o.shape;
  const planes = o.flags.available ? o.flags.planes.filter((p) => p.role === "reject" && p.runs.length > 0) : [];
  const ap = runIndexSet(o.geometry.aperture_runs, nx, ny);
  const flagged = new Set<number>();
  for (const p of planes) for (const i of runIndexSet(p.runs, nx, ny)) flagged.add(i);
  const cells = [...flagged].map((i) => ({ x: i % nx, y: Math.floor(i / nx), inAperture: ap.has(i) }));
  const star = o.geometry.x == null || o.geometry.y == null ? null : { x: o.geometry.x, y: o.geometry.y };
  return { nx, ny, cells, star, radius: o.geometry.aperture_radius_px, nInAperture: cells.filter((c) => c.inAperture).length, planes: planes.filter((p) => p.n_in_aperture > 0).map((p) => p.name) };
}

export function flagSentence(d: FlagDrawing, which: string): string {
  return d.nInAperture === 0
    ? `${which}: no rejected pixel falls inside the star's aperture.`
    : `${which}: ${d.nInAperture} pixel${d.nInAperture === 1 ? "" : "s"} inside the star's aperture ${d.nInAperture === 1 ? "is" : "are"} flagged (${d.planes.join(", ") || "reject flags"}), so the flux cannot be trusted.`;
}

/** The refused pairs of a trust map as picker entries: a key for the cell, and a plain label with both dates and the reason codes. Capped so the list stays usable. */
export const PICK_CAP = 200;
export function refusedPairs(d: TrustMapData): { key: string; label: string }[] {
  return d.cells.filter((c) => c.kind === "refused").slice(0, PICK_CAP).map((c) => ({
    key: `${c.i}-${c.j}`,
    label: `${d.epochs[c.i].date_obs.slice(0, 10)} and ${d.epochs[c.j].date_obs.slice(0, 10)}: ${c.codes.map((x) => x.replace(/_/g, " ")).join(", ") || "refused"}`,
  }));
}

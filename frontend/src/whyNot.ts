// HIPPARCHUS: "Why not?" drawings for a refused pair. DISPLAY ONLY: the verdict, the wavelength shift, the allowed shift and the flagged pixels all come from
// the production answers (/explore/compat, /explore/pixels/.../overlays); nothing here decides whether a pair can be compared. No imports of React, so tests load it alone.
import { runIndexSet } from "./overlays";
import type { TrustMapData } from "./trustMap";

// Input and output of the wavelength drawing; the axis width is in drawing units.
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

// The sentence under the wavelength drawing.
export function wavelengthSentence(d: WavelengthDrawing): string {
  return d.within
    ? `The two wavelengths differ by ${d.shift.toFixed(3)} µm, inside the ${d.limit.toFixed(3)} µm allowed: wavelength is not the reason.`
    : `The star fell ${d.shift.toFixed(3)} µm apart on the filter, more than the ${d.limit.toFixed(3)} µm allowed (${(d.shift / d.limit).toFixed(1)} times), so a change in brightness could just be the star's spectrum.`;
}

// Shapes of the flagged-pixel drawing and of the overlay answer it reads.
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

// The sentence under the flagged-pixel drawing.
export function flagSentence(d: FlagDrawing, which: string): string {
  return d.nInAperture === 0
    ? `${which}: no rejected pixel falls inside the star's aperture.`
    : `${which}: ${d.nInAperture} pixel${d.nInAperture === 1 ? "" : "s"} inside the star's aperture ${d.nInAperture === 1 ? "is" : "are"} flagged (${d.planes.join(", ") || "reject flags"}), so the flux cannot be trusted.`;
}

/** The reason of a refused pair in words: its codes with underscores removed and each code once ("flagged pixels", not "flagged pixels, flagged pixels"). */
export const reasonOf = (codes: string[]): string => [...new Set(codes.map((x) => x.replace(/_/g, " ").replace("nan pixels", "pixels with no data (NaN)")))].join(", ") || "refused";

/** The refused pairs of a trust map as picker entries: a key for the cell, the two exposure ids with their dates, and the reason once. Sorted by reason, then date.
 *  `reason` keeps only the pairs with exactly that reason; the list is capped so it stays usable (`total` says how many matched). */
export const PICK_CAP = 200;
export interface Pick { key: string; label: string; reason: string }
// The refused pairs only.
export function refusedPairs(d: TrustMapData, reason = "", cap = PICK_CAP): Pick[] {
  return refusedPicker(d, reason, cap).pairs;
}
// The refused pairs with the total and a count per reason, for the picker.
export function refusedPicker(d: TrustMapData, reason = "", cap = PICK_CAP): { pairs: Pick[]; total: number; reasons: { reason: string; count: number }[] } {
  const all = d.cells.filter((c) => c.kind === "refused").map((c) => {
    const a = d.epochs[c.i], b = d.epochs[c.j], r = reasonOf(c.codes);
    return { key: `${c.i}-${c.j}`, reason: r, label: `${a.obs_id} (${a.date_obs.slice(0, 10)}) and ${b.obs_id} (${b.date_obs.slice(0, 10)}): ${r}`, order: [r, a.date_obs, b.date_obs] };
  });
  const counts = new Map<string, number>();
  for (const p of all) counts.set(p.reason, (counts.get(p.reason) ?? 0) + 1);
  const reasons = [...counts].map(([r, count]) => ({ reason: r, count })).sort((x, y) => y.count - x.count || x.reason.localeCompare(y.reason));
  const kept = all.filter((p) => !reason || p.reason === reason).sort((p, q) => p.order[0].localeCompare(q.order[0]) || p.order[1].localeCompare(q.order[1]) || p.order[2].localeCompare(q.order[2]));
  return { pairs: kept.slice(0, cap).map(({ key, label, reason: r }) => ({ key, label, reason: r })), total: kept.length, reasons };
}

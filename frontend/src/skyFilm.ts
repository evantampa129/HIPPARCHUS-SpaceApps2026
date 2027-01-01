// Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
// HIPPARCHUS: the sky film's data and the small decisions behind its player, kept out of React so they can be tested.
// Pipeline stage: Explain (display only). Inputs: /api/sky/frames or a prepared /sky/<id>.json. Outputs: what the player shows.

export interface FilmFrame {
  first_date: string; last_date: string; mjd: number; n_exposures: number;
  wavelength_min_um: number; wavelength_max_um: number; obs_ids: string[];
  png: string; change_png: string;
}

interface Exposure {
  obs_id: string; url: string; sha256: string; release?: string;
  prefix_bytes?: number | null;
  wavelength_table_url?: string; wavelength_table_sha256?: string;
}

export interface Film {
  ra: number; dec: number; detector: string; fov_arcmin: number; orientation: string; is_measurement: boolean;
  size_px: number; pixel_arcsec: number; native_pixel_arcsec: number;
  n_exposures: number; n_available: number; n_failed: number;
  visits: FilmFrame[]; days: FilmFrame[]; days_truncated: boolean;
  data: { source: string; doi: string[] };
  exposures?: Exposure[];
  archive_status: string; limit: number;
  gaia?: GaiaList;
  id?: string; days_file?: boolean;     // a prepared film keeps its day view in <id>.days.json
  centre_no_data?: boolean;
}

// Gaia DR3 stars around the position, at the catalogue's epoch (2016.0). They are catalogue predictions, not detections in these pictures.
export interface GaiaStar { id: string; ra: number; dec: number; pmra: number | null; pmdec: number | null; g: number | null }
export interface GaiaList { status: "ok" | "unavailable"; sources: GaiaStar[] }

export type Step = "visits" | "days";

// The five objects the challenge asks a tool to be tried on. Each has a prepared film, built from real cutouts by backend/scripts/make_sky_frames.py.
export const CHALLENGE_TARGETS = [
  { id: "barnard", name: "Barnard's Star", tip: "A nearby star that moves fast across the sky." },
  { id: "eps_indi_b", name: "Epsilon Indi B", tip: "Two faint brown dwarfs moving together." },
  { id: "wise0855", name: "WISE 0855", tip: "The coldest known brown dwarf. Very faint." },
  { id: "rw_aur", name: "RW Aurigae", tip: "A young star whose brightness varies." },
  { id: "r_dra", name: "R Draconis", tip: "A pulsating star whose brightness varies." },
] as const;

// A new position is downloaded from the archive as it is asked for, and each cutout can take many seconds: the first film uses a few exposures spread
// over the visits, and the person can then ask for all of them.
export const QUICK_EXPOSURES = 12;
export const ALL_EXPOSURES = 60;

export const FIELDS_ARCMIN = [3, 6, 12] as const;
export const DETECTORS = [
  { id: "SPHEREx-D1", um: "0.75–1.1" }, { id: "SPHEREx-D2", um: "1.1–1.6" }, { id: "SPHEREx-D3", um: "1.6–2.4" },
  { id: "SPHEREx-D4", um: "2.4–3.8" }, { id: "SPHEREx-D5", um: "3.8–4.4" }, { id: "SPHEREx-D6", um: "4.4–5.0" },
] as const;
export const SPEEDS = [{ label: "Slow", ms: 1600 }, { label: "Normal", ms: 800 }, { label: "Fast", ms: 350 }] as const;

export const framesOf = (film: Film, step: Step): FilmFrame[] => (step === "days" ? film.days : film.visits);

// The next frame of a looping film; `by` is +1 or -1.
export const stepIndex = (i: number, by: number, n: number): number => (n > 0 ? (((i + by) % n) + n) % n : 0);

// "2025-05-03" or "2025-05-03 to 2025-05-08".
export const frameDates = (f: FilmFrame): string => {
  const a = f.first_date.slice(0, 10), b = f.last_date.slice(0, 10);
  return a === b ? a : `${a} to ${b}`;
};

export const frameWavelength = (f: FilmFrame): string => {
  const a = f.wavelength_min_um.toFixed(2), b = f.wavelength_max_um.toFixed(2);
  return a === b ? `${a} µm` : `${a}–${b} µm`;
};

// A prepared film may belong to an object whose often-quoted position is out of date (it has moved since).
export interface Prepared { id: string; ra: number; dec: number; detector: string; fov_arcmin: number; was_ra?: number; was_dec?: number; note?: string }

// The prepared object that has moved away from about this position, if any (within 2 arcminutes of the old position).
export function movedFrom(list: Prepared[], ra: number, dec: number): Prepared | undefined {
  return list.find((p) => p.was_ra !== undefined && p.was_dec !== undefined
    && Math.hypot((ra - p.was_ra) * Math.cos((dec * Math.PI) / 180), dec - p.was_dec) * 60 < 2);
}

// Whether asking again for all exposures can add any: not once this server has been asked and gave fewer (its own cap).
export function canAddExposures(film: Pick<Film, "n_exposures" | "n_failed" | "n_available" | "limit">, askedAll: boolean): boolean {
  return !askedAll && film.n_exposures + film.n_failed < Math.min(film.n_available, ALL_EXPOSURES);
}

// The sentence under a film that cannot show change, or "" when it can.
export function filmLimit(film: Film, step: Step): string {
  const n = framesOf(film, step).length;
  if (n === 0) return "SPHEREx has no usable picture of this position in these wavelengths yet. Try other wavelengths.";
  if (n === 1) return "Only one visit so far, so there is nothing to compare yet.";
  return "";
}

// What is missing from a film that is shown, or "" when nothing is known to be.
export function filmNotice(film: Pick<Film, "n_failed" | "archive_status">): string {
  if (film.archive_status === "partial") return "The archive answered only in part, so some visits may be missing.";
  if (film.n_failed) return `${film.n_failed} exposures could not be downloaded, so some visits may be missing.`;
  return "";
}

// The server's warning that a typed position is out of date for a known target (or misses it), in the film's words.
export function movedWarning(warnings: { code: string; target_id: string | null }[] | undefined): { id: string | null; text: string } | null {
  const w = warnings?.find((x) => x.code === "CATALOGUE_POSITION_STALE") ?? warnings?.find((x) => x.code === "OFF_CUTOUT");
  if (!w) return null;
  const name = CHALLENGE_TARGETS.find((t) => t.id === w.target_id)?.name ?? "A known star near here";
  return { id: w.target_id, text: w.code === "OFF_CUTOUT" ? `${name} is not inside this picture: it is not at these coordinates now.`
    : `These are old coordinates for ${name}: it has moved since, and may be at the edge of this picture or outside it.` };
}

// A frame's colour depends on the wavelength of each exposure, so a star can brighten or fade for that reason alone.
export function wavelengthCaution(frames: FilmFrame[]): boolean {
  if (frames.length < 2) return false;
  const mids = frames.map((f) => (f.wavelength_min_um + f.wavelength_max_um) / 2);
  return Math.max(...mids) - Math.min(...mids) > 0.05;
}

// The film's address in the page URL, so that a view can be shared: ?sky=RA,Dec,detector,field
export function filmQuery(ra: number, dec: number, detector: string, fov: number): string {
  return `?sky=${ra.toFixed(6)},${dec.toFixed(6)},${detector.slice(-2)},${fov}`;
}

export function parseFilmQuery(search: string): { ra: number; dec: number; detector: string; fov: number } | null {
  const raw = new URLSearchParams(search).get("sky");
  if (!raw) return null;
  const [r, d, det, f] = raw.split(",");
  const ra = Number(r), dec = Number(d), fov = Number(f);
  if (!r || !d || !(ra >= 0 && ra < 360) || !(dec >= -90 && dec <= 90)) return null;
  return {
    ra, dec,
    detector: /^D[1-6]$/.test(det ?? "") ? `SPHEREx-${det}` : "SPHEREx-D3",
    fov: (FIELDS_ARCMIN as readonly number[]).includes(fov) ? fov : 6,
  };
}

export const GAIA_EPOCH = 2016.0;
export const yearOfMjd = (mjd: number): number => 2000 + (mjd - 51544.5) / 365.25;

// Where a sky position falls on the film's north-up, east-left picture, in percent from the left and the top; null outside it. Same tangent plane as the server.
export function placeOnPicture(film: Pick<Film, "ra" | "dec" | "size_px" | "pixel_arcsec">, ra: number, dec: number): { left: number; top: number } | null {
  const r = Math.PI / 180;
  const d = dec * r, d0 = film.dec * r, da = (ra - film.ra) * r;
  const c = Math.sin(d0) * Math.sin(d) + Math.cos(d0) * Math.cos(d) * Math.cos(da);
  if (c <= 0) return null;
  const east = (Math.cos(d) * Math.sin(da)) / c / r * 3600;
  const north = (Math.cos(d0) * Math.sin(d) - Math.sin(d0) * Math.cos(d) * Math.cos(da)) / c / r * 3600;
  const width = film.size_px * film.pixel_arcsec;
  const left = 50 - (east / width) * 100, top = 50 - (north / width) * 100;
  return left >= 0 && left <= 100 && top >= 0 && top <= 100 ? { left, top } : null;
}

// The brightest Gaia stars on the picture, each moved along its proper motion to the date of the frame (straight line, no parallax).
export function gaiaOnFrame(film: Film, mjd: number, max = 15): { id: string; g: number | null; left: number; top: number; fast: boolean }[] {
  const out: { id: string; g: number | null; left: number; top: number; fast: boolean }[] = [];
  const dt = yearOfMjd(mjd) - GAIA_EPOCH;
  for (const s of [...(film.gaia?.sources ?? [])].sort((a, b) => (a.g ?? 99) - (b.g ?? 99))) {
    const dec = s.dec + ((s.pmdec ?? 0) * dt) / 3.6e6;
    const ra = s.ra + ((s.pmra ?? 0) * dt) / 3.6e6 / Math.cos((s.dec * Math.PI) / 180);
    const at = placeOnPicture(film, ra, dec);
    if (at) out.push({ id: s.id, g: s.g, ...at, fast: Math.hypot(s.pmra ?? 0, s.pmdec ?? 0) > 500 });
    if (out.length === max) break;
  }
  return out;
}

// Catalogued asteroids and comets (GET /sky/known): JPL predictions for the frame's mean time, never detections.
export type KnownObject = { name: string; ra: number; dec: number; v: number | null; rate_arcsec_h: number | null };
export type Known = { status: "ok" | "working" | "busy" | "unavailable"; objects: KnownObject[]; limit_mag: number; source: string };
export const KNOWN_WAIT_MS = 10000;
export const KNOWN_TRIES = 24;

export function knownOnFrame(film: Film, objects: KnownObject[]): (KnownObject & { left: number; top: number })[] {
  return objects.flatMap((o) => { const at = placeOnPicture(film, o.ra, o.dec); return at ? [{ ...o, ...at }] : []; });
}

export function knownWords(k: Known, shown: number): string {
  if (k.status === "working") return "Asking JPL. This usually takes one to two minutes.";
  if (k.status === "busy") return "Another lookup is running. Try again in a minute or two.";
  if (k.status === "unavailable") return "The lookup is unavailable, so this says nothing about asteroids in the picture.";
  if (!shown) return `JPL predicts no catalogued asteroid or comet brighter than V ${k.limit_mag} inside this picture at this time.`;
  return `Circles: where JPL predicts ${shown === 1 ? "one catalogued object" : `${shown} catalogued objects`} at the frame's mean time. A prediction, not a detection: the object may be too faint to see.`;
}

export const ZOOMS = [1, 2, 4] as const;

// How far a zoomed picture may be moved, as a share (percent) of its own size, so that it always fills the frame.
export function clampPan(zoom: number, x: number, y: number): { x: number; y: number } {
  const most = 50 * (1 - 1 / zoom);
  const c = (v: number) => Math.min(most, Math.max(-most, v)) || 0;
  return { x: c(x), y: c(y) };
}

// The scale bar at a zoom: one arcminute, or a quarter of one when a whole arcminute would no longer fit the frame.
export function scaleBar(film: Pick<Film, "size_px" | "pixel_arcsec">, zoom: number): { label: string; percent: number } {
  const arcsec = zoom >= 4 ? 15 : 60;
  return { label: arcsec === 60 ? "1′" : "15″", percent: (arcsec / (film.size_px * film.pixel_arcsec)) * 100 * zoom };
}

// Where a mark on the picture lies from its centre, in words: the text form of the squares drawn over the picture.
export function offsetWords(film: Pick<Film, "size_px" | "pixel_arcsec">, at: { left: number; top: number }): string {
  const width = film.size_px * film.pixel_arcsec;
  const east = ((50 - at.left) / 100) * width, north = ((50 - at.top) / 100) * width;
  const side = (v: number, plus: string, minus: string) => `${Math.abs(v).toFixed(0)}″ ${v >= 0 ? plus : minus}`;
  return `${side(east, "east", "west")}, ${side(north, "north", "south")}`;
}

// Keep the reference frame in a difference export so that another observer can reproduce the view.
export function frameRecord(film: Film, step: Step, frame: FilmFrame, difference: boolean) {
  const reference = difference ? framesOf(film, step)[0] : undefined;
  const describe = ({first_date, last_date, mjd, wavelength_min_um, wavelength_max_um, obs_ids}: FilmFrame) =>
    ({first_date, last_date, mjd, wavelength_min_um, wavelength_max_um, obs_ids});
  const ids = new Set([...frame.obs_ids, ...(reference?.obs_ids ?? [])]);
  const exposures = film.exposures?.filter(exposure => ids.has(exposure.obs_id)) ?? [];
  const available = new Set(exposures.map(exposure => exposure.obs_id));
  return {
    schema: "hipparchus.sky-frame.v1", is_measurement: false,
    centre_icrs_deg: {ra: film.ra, dec: film.dec}, detector: film.detector,
    fov_arcmin: film.fov_arcmin, orientation: film.orientation, group_by: step,
    display: difference ? "frame-minus-first" : "intensity", frame: describe(frame),
    reference: reference ? describe(reference) : null, data: film.data, exposures,
    missing_exposure_records: [...ids].filter(id => !available.has(id)),
  };
}

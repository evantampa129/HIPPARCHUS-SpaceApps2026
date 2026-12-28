// HIPPARCHUS: the Planet X feasibility illustration. Geometry and a stored table only; nothing here is measured or calibrated.
// Assumptions, each cited or taken from a stored file:
//  - The displacement between two exposures is computed as in backend/hipparchus/distant_displacement.py (the Earth table in earthEphemeris.ts is generated there from
//    astropy's built-in ephemeris): parallax from Earth's heliocentric position at each epoch projected on the sky, plus circular Keplerian motion (360 deg / P, P = a^1.5 years).
//  - The older per-day reflex rate below (near opposition) is kept only for the cadence plan and the figure = Earth's mean motion 0.9856 deg/day divided by the distance in AU, i.e. 3548.2 arcsec/day / d
//    (Gaussian gravitational constant k = 0.01720209895 rad/day; the body's own orbital motion, about 5% of this at 400 AU and less beyond, is neglected).
//    The same formula draws report/figures/planet_x_detectability.png.
//  - SPHEREx pixels are 6.15 arcsec and a stored cutout is about 29 x 29 pixels (technical report, Section 3).
//  - Recovery against injected flux is the stored SIMULATED injection-recovery on real eps Indi B cutouts
//    (submission/evidence/injection_recovery_real_cutouts.json), in units of the local flux error. There is no calibrated zero point, so no magnitudes.
//  - Reflected light falls as the inverse fourth power of the distance (the Sun-body and body-observer legs); this relative scaling is an assumption, not a measurement.
import { EARTH_XY } from "./earthEphemeris";
export const ARCSEC_PER_DAY_AT_1AU = 3548.2;
export const PIXEL_ARCSEC = 6.15;
export const CUTOUT_PIXELS = 29;
export const REFERENCE_AU = 400;
export const APERTURE_PIXELS = 2; // radius of the frozen aperture; the pair check measures at one fixed sky position
export const PAIR_GAP_DAYS = { min: 182, max: 371 }; // the 8 accepted RW Aur pairs (rw_aur_spherex-d1.json)
// completeness at S/N > 3 against injected flux in units of the local flux error (stored, SIMULATED, 57 injections per level)
export const RECOVERY: ReadonlyArray<readonly [number, number]> = [[1, 0.14035], [2, 0.19298], [3, 0.33333], [5, 0.77193], [10, 1.0], [20, 1.0]];

// Motion of a body at a given distance: arcsec per day, pixels per day, days to cross the cutout, pixels moved in some days.
export const motionArcsecPerDay = (au: number) => ARCSEC_PER_DAY_AT_1AU / au;
export const motionPixelsPerDay = (au: number) => motionArcsecPerDay(au) / PIXEL_ARCSEC;
export const daysToCrossCutout = (au: number) => CUTOUT_PIXELS / motionPixelsPerDay(au);
export const pixelsMoved = (au: number, days: number) => motionPixelsPerDay(au) * days;
/** Reflected light relative to the same body at 400 AU (inverse fourth power; an assumption). */
export const relativeBrightness = (au: number) => Math.pow(REFERENCE_AU / au, 4);

/** Recovery fraction at a given injected flux (in flux errors), linear between the stored levels, 0 below the first. */
export function recoveryAt(k: number): number {
  if (k <= 0) return 0;
  if (k <= RECOVERY[0][0]) return RECOVERY[0][1] * k / RECOVERY[0][0];
  for (let i = 1; i < RECOVERY.length; i++) {
    const [x0, y0] = RECOVERY[i - 1], [x1, y1] = RECOVERY[i];
    if (k <= x1) return y0 + (y1 - y0) * (k - x0) / (x1 - x0);
  }
  return RECOVERY[RECOVERY.length - 1][1];
}

export const ARCSEC_PER_RAD = 206264.806;
export const YEAR_DAYS = 365.25;
const chordCache = new Map<number, number>();
/** Largest change of Earth's position (AU) over a gap, at any time of year, on Earth's own (eccentric) orbit. */
function maxChord(gapDays: number): number {
  let c = chordCache.get(gapDays);
  if (c === undefined) {
    c = 0;
    for (let s = 0; s < Math.floor(YEAR_DAYS); s++) {
      const a = earthAt(s), b = earthAt(s + gapDays);
      c = Math.max(c, Math.hypot(b[0] - a[0], b[1] - a[1]));
    }
    chordCache.set(gapDays, c);
  }
  return c;
}

export type Displacement = { parallaxArcsec: number; orbitalArcsec: number; actualArcsec: number; maxArcsec: number; actualPx: number; maxPx: number; projection: number };

/** Earth's heliocentric ecliptic (x, y) in AU at a phase in days into the table's year (linear between rows). */
export function earthAt(phase: number): [number, number] {
  const p = ((phase % YEAR_DAYS) + YEAR_DAYS) % YEAR_DAYS;
  const i = Math.floor(p), f = p - i;
  const a = EARTH_XY[i % EARTH_XY.length], b = EARTH_XY[(i + 1) % EARTH_XY.length];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
}

/** Displacement of a body at au AU between two exposures gapDays apart: parallax from Earth's two positions plus circular orbital motion.
 *  startPhase = days into Earth's year at the first exposure; targetLonDeg = the body's ecliptic longitude (latitude 0). */
export function displacement(au: number, gapDays: number, startPhase = 0, targetLonDeg = 0): Displacement {
  const e0 = earthAt(startPhase), e1 = earthAt(startPhase + gapDays);
  const lon = (targetLonDeg * Math.PI) / 180;
  const dEarth = Math.abs((e1[0] - e0[0]) * -Math.sin(lon) + (e1[1] - e0[1]) * Math.cos(lon));
  const parallaxArcsec = (dEarth / au) * ARCSEC_PER_RAD;
  const orbitalArcsec = (360 / Math.pow(au, 1.5)) * (gapDays / YEAR_DAYS) * 3600;
  const parallaxMax = Math.max((maxChord(gapDays) / au) * ARCSEC_PER_RAD, parallaxArcsec);
  const actualArcsec = parallaxArcsec + orbitalArcsec, maxArcsec = parallaxMax + orbitalArcsec;
  return { parallaxArcsec, orbitalArcsec, actualArcsec, maxArcsec, actualPx: actualArcsec / PIXEL_ARCSEC, maxPx: maxArcsec / PIXEL_ARCSEC, projection: dEarth / 2 };
}

// What the two sliders produce: wording for the motion and the flux, and a level.
export type Verdict = { disp: Displacement; motion: string; stays: boolean; inAperture: boolean; flux: string; level: "caught" | "borderline" | "missed"; summary: string };
/** "1 day", "2 days". */
export const days = (n: number) => `${n} ${n === 1 ? "day" : "days"}`;

/** What the two sliders mean. fluxAt400 is the body's flux, in local flux errors, if it were at 400 AU; it is scaled to the chosen distance. */
export function assess(au: number, gapDays: number, fluxAt400: number, startPhase = 0, targetLonDeg = 0): Verdict {
  const disp = displacement(au, gapDays, startPhase, targetLonDeg);
  const moved = disp.actualPx;
  const stays = moved < CUTOUT_PIXELS / 2; // it must stay well inside the cutout to be compared as a static source
  const k = fluxAt400 * relativeBrightness(au);
  const rec = recoveryAt(k);
  const inAperture = moved <= APERTURE_PIXELS; // only then does fixed-position photometry still have the body under it
  const level = rec >= 0.75 ? "caught" : rec >= 0.3 ? "borderline" : "missed";
  const motion = inAperture
    ? `moves ${moved.toFixed(1)} px in ${days(gapDays)}, so it is still inside the ${APERTURE_PIXELS}-pixel aperture and a pair measures part or all of it`
    : stays
      ? `moves ${moved.toFixed(1)} px in ${days(gapDays)}, so it is still in the cutout but outside the ${APERTURE_PIXELS}-pixel aperture, and photometry at a fixed position does not recover it`
      : `moves ${moved.toFixed(0)} px in ${days(gapDays)}, so it has left the ${CUTOUT_PIXELS}-pixel cutout and a static pair cannot be compared`;
  const flux = `${k.toFixed(k < 10 ? 1 : 0)} flux errors at this distance: ${Math.round(rec * 100)}% recovered in the simulation`;
  const summary = !stays ? "a static pair cannot use it: it leaves the cutout"
    : !inAperture ? "a static pair does not measure it: it leaves the aperture"
    : level === "caught" ? "inside the aperture, and bright enough in the simulation"
    : level === "borderline" ? "inside the aperture, borderline brightness" : "inside the aperture, too faint";
  return { disp, motion, stays, inAperture, flux, level, summary };
}

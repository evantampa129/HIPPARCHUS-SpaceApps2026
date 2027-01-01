// Written mostly by an AI coding assistant (Anthropic Claude).
// A SIMULATED Planet X drawn over a sky film. Nothing here is measured, and nothing is added to the pictures.
// The same model as feasibility.ts and backend/hipparchus/distant_displacement.py: Earth's stored position for each date (parallax)
// plus a circular orbit (360 deg / P per year, P = a^1.5 years), projected here at the film's own position on the sky.
import { ARCSEC_PER_RAD, YEAR_DAYS, earthAt } from "./feasibility";

export const PLANET_X_AU = { min: 400, max: 2000, step: 50, start: 1000 };
const EARTH_TABLE_MJD = 51544;                       // the table's first row is 2000-01-01
const OBLIQUITY = (23.4392911 * Math.PI) / 180;

/** Where the simulated body is on a date, in arcseconds east and north of the place it would be seen from the Sun on `midMjd` (the film's centre). */
export function planetXOffset(ra: number, dec: number, au: number, mjd: number, midMjd: number): { east: number; north: number } {
  const a = (ra * Math.PI) / 180, d = (dec * Math.PI) / 180;
  const toward = [Math.cos(d) * Math.cos(a), Math.cos(d) * Math.sin(a), Math.sin(d)];
  const east = [-Math.sin(a), Math.cos(a), 0];
  const north = [-Math.sin(d) * Math.cos(a), -Math.sin(d) * Math.sin(a), Math.cos(d)];
  const [x, y] = earthAt(mjd - EARTH_TABLE_MJD);
  const earth = [x, y * Math.cos(OBLIQUITY), y * Math.sin(OBLIQUITY)];
  const pole = [0, -Math.sin(OBLIQUITY), Math.cos(OBLIQUITY)];
  const along = [pole[1] * toward[2] - pole[2] * toward[1], pole[2] * toward[0] - pole[0] * toward[2], pole[0] * toward[1] - pole[1] * toward[0]];   // prograde, shorter away from the ecliptic
  const dot = (u: number[], v: number[]) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  const orbit = (360 / Math.pow(au, 1.5)) * 3600 * ((mjd - midMjd) / YEAR_DAYS);
  return {
    east: -(dot(earth, east) / au) * ARCSEC_PER_RAD + orbit * dot(along, east),
    north: -(dot(earth, north) / au) * ARCSEC_PER_RAD + orbit * dot(along, north),
  };
}

/** The largest shift that Earth's own motion gives a body at this distance, either side of its mean place (1 AU seen from `au` AU). */
export const planetXSwing = (au: number): number => ARCSEC_PER_RAD / au;

// HIPPARCHUS: "Open this position in" link builders. Pure, no runtime imports.
// URL formats: SIMBAD comes from OFFICIAL DOCUMENTATION (the SIMBAD page "Query by URLs", https://simbad.cds.unistra.fr/guide/sim-url.htx, example
// sim-coo?Coord=10h30+%2B12d20&Radius=15&Radius.unit=arcmin; the page was named by the owner, it did not load for us). Aladin Lite
// (aladin.cds.unistra.fr/AladinLite/?ra=&dec=&fov=, fov in degrees) and WiseView (byw.tools/wiseview#ra=&dec=&size=, size in arcseconds) come from the
// TOOLS' OWN ADDRESS BAR, not from documentation. WiseView is kept on http: its https address does not complete a secure connection (checked with curl, http answers 200). IRSA Viewer is left out: no documented URL with coordinates. Positions are decimal degrees (RA 0 to 360,
// Dec -90 to 90), six decimals; in the SIMBAD query the space is "+" and the sign of a positive Dec is %2B.

// Right ascension wrapped into 0 to 360 degrees, and declination limited to -90 to 90.
export function normRa(ra: number): number { const r = ((ra % 360) + 360) % 360; return Number(r.toFixed(6)) >= 360 ? 0 : r; }
export function clampDec(dec: number): number { return Math.max(-90, Math.min(90, dec)); }
// A number with at most six decimals, as written in the links.
const d6 = (x: number) => String(Number(x.toFixed(6)));

// Link to the position in Aladin Lite (field of view in degrees).
export function aladinUrl(ra: number, dec: number, fovDeg = 0.05): string {
  return `https://aladin.cds.unistra.fr/AladinLite/?ra=${d6(normRa(ra))}&dec=${d6(clampDec(dec))}&fov=${d6(fovDeg)}`;
}

// Link to the position in WiseView (size in arcseconds).
export function wiseviewUrl(ra: number, dec: number, sizeArcsec = 176): string {
  return `http://byw.tools/wiseview#ra=${d6(normRa(ra))}&dec=${d6(clampDec(dec))}&size=${Math.round(sizeArcsec)}`;
}

// Link to a SIMBAD cone search around the position (radius in arcminutes).
export function simbadUrl(ra: number, dec: number, radiusArcmin = 1): string {
  const d = clampDec(dec);
  const sign = d < 0 || Object.is(d, -0) ? "-" : "%2B";
  return `https://simbad.cds.unistra.fr/simbad/sim-coo?Coord=${d6(normRa(ra))}+${sign}${d6(Math.abs(d))}&Radius=${d6(radiusArcmin)}&Radius.unit=arcmin`;
}

// A star that moves fast (Barnard's Star has moved about 4.5 arcmin since 2000) is outside a 1 arcmin cone around its current position, so a preset is opened by its
// SIMBAD name (sim-id, "Query by identifier") instead; free positions keep the cone search above.
export function simbadIdUrl(mainId: string): string {
  return `https://simbad.cds.unistra.fr/simbad/sim-id?Ident=${encodeURIComponent(mainId.trim())}`;
}

// The SIMBAD link by name when the star has one, else by position.
export function simbadLink(ra: number, dec: number, mainId?: string | null): string {
  return mainId && mainId.trim() ? simbadIdUrl(mainId) : simbadUrl(ra, dec);
}

// True when both numbers are finite and the declination is within 90 degrees.
export function validPosition(ra: number, dec: number): boolean { return Number.isFinite(ra) && Number.isFinite(dec) && Math.abs(dec) <= 90; }

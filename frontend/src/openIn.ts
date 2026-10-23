// HIPPARCHUS: "Open this position in" link builders. Pure, no runtime imports.
// Only formats seen in the tools' own addresses are used: Aladin Lite (aladin.cds.unistra.fr/AladinLite/?ra=&dec=&fov=, fov in degrees) and WiseView
// (byw.tools/wiseview#ra=&dec=&size=, size in arcseconds). Positions are decimal degrees (RA 0 to 360, Dec -90 to 90), six decimals, no sexagesimal and no "+" sign.

export function normRa(ra: number): number { const r = ((ra % 360) + 360) % 360; return Number(r.toFixed(6)) >= 360 ? 0 : r; }
export function clampDec(dec: number): number { return Math.max(-90, Math.min(90, dec)); }
const d6 = (x: number) => String(Number(x.toFixed(6)));

export function aladinUrl(ra: number, dec: number, fovDeg = 0.05): string {
  return `https://aladin.cds.unistra.fr/AladinLite/?ra=${d6(normRa(ra))}&dec=${d6(clampDec(dec))}&fov=${d6(fovDeg)}`;
}

export function wiseviewUrl(ra: number, dec: number, sizeArcsec = 176): string {
  return `http://byw.tools/wiseview#ra=${d6(normRa(ra))}&dec=${d6(clampDec(dec))}&size=${Math.round(sizeArcsec)}`;
}

export function validPosition(ra: number, dec: number): boolean { return Number.isFinite(ra) && Number.isFinite(dec) && Math.abs(dec) <= 90; }

// The unit of the aperture sums shown for a pair. No imports, so the tests load it on their own.
//
// The measured quantity is an APERTURE SUM OF SURFACE BRIGHTNESS: the pixel values (MJy/sr) added over the aperture pixels, after the local sky is removed.
// That is not a flux density. Multiplied by the solid angle of one pixel it is the flux density inside the aperture, which the Spectral Explorer shows in mJy.

// The two units of an aperture sum, and the words that name each.
export type FluxUnit = "native" | "mjy";

export const UNIT_NATIVE_LABEL = "MJy/sr summed over the aperture pixels (aperture sum of surface brightness, not a flux density)";
export const UNIT_MJY_LABEL = "mJy in the aperture (the aperture sum times the pixel solid angle; not total flux)";

// Long and short names of a unit.
export const unitLabel = (u: FluxUnit): string => (u === "mjy" ? UNIT_MJY_LABEL : UNIT_NATIVE_LABEL);
export const unitShort = (u: FluxUnit): string => (u === "mjy" ? "mJy" : "MJy/sr summed");

/** A value of the aperture sum in the chosen unit; null when the pixel solid angle is not known. 1 MJy = 1e9 mJy. */
export function inUnit(value: number | null | undefined, srPerPixel: number | null | undefined, unit: FluxUnit): number | null {
  if (value == null || !Number.isFinite(value)) return null;
  if (unit === "native") return value;
  return srPerPixel != null && Number.isFinite(srPerPixel) && srPerPixel > 0 ? value * srPerPixel * 1e9 : null;
}

/** Number of digits that keeps three significant figures for small mJy values. */
export function fmtFlux(value: number | null, unit: FluxUnit): string {
  if (value == null) return "n/a";
  if (unit === "native") return value.toFixed(1);
  const a = Math.abs(value);
  return a === 0 ? "0" : a >= 100 ? value.toFixed(0) : a >= 10 ? value.toFixed(1) : value.toPrecision(3);
}

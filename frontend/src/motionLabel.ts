// HIPPARCHUS: the short label printed on the frame next to a predicted path, and the sizes of its markers. Pure helpers, no runtime imports
// (tests/motionLabel.test.mjs transpiles this file alone). The path itself is always drawn at its TRUE length; only the markers have a minimum size.

/** "predicted shift 12.3″ over 0.8 yr": the shift between the first and the last chosen epoch, as the server computed it. */
export function shiftLabel(totalArcsec: number, years: number): string {
  const arcsec = Number.isFinite(totalArcsec) ? totalArcsec : 0;
  const yr = Number.isFinite(years) ? Math.abs(years) : 0;
  const a = arcsec >= 100 ? arcsec.toFixed(0) : arcsec >= 10 ? arcsec.toFixed(1) : arcsec.toFixed(2);
  return `predicted shift ${a}″ over ${yr.toFixed(1)} yr`;
}

/** Marker sizes in grid pixels for a grid of `side` pixels: never smaller than a fraction of the frame, so they stay readable on a 21-pixel cutout. */
export function markerSizes(side: number): { ring: number; dot: number; arrow: number; arrowHalfWidth: number } {
  const s = Math.max(1, side);
  return { ring: Math.max(0.7, s * 0.03), dot: Math.max(0.45, s * 0.018), arrow: Math.max(1.1, s * 0.055), arrowHalfWidth: Math.max(0.5, s * 0.025) };
}

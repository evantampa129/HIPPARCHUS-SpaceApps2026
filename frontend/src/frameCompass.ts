// HIPPARCHUS: the compass (north and east) and the scale bar drawn on every frame of the image player, from the WCS of each frame (display only).
// Pure helpers, no runtime imports (tests/frameCompass.test.mjs transpiles this file alone). The server returns, per frame, the directions of north and east in
// the pixel grid (x to the right, y upwards, as the PNGs) and the arcsec per pixel (GET /explore/frame_geometry/{aid}).
// Per frame: north and east in the pixel grid, the arcsec per pixel and the image size.
export interface FrameGeometry { north: [number, number]; east: [number, number]; pixel_arcsec: number; shape: [number, number] }
export interface CompassLayout {
  /** Where the arrow of north and of east ends, in a 0-100 square (y downwards, as the screen), starting at `centre`. */
  centre: [number, number]; north: [number, number]; east: [number, number];
  /** The scale bar: its length in arcsec, its width in the 0-100 square, and the text. */
  bar_arcsec: number; bar_width: number; bar_label: string;
  label: string;
}

// Round scale-bar lengths to choose from, and the sizes of the drawing in the 0-100 square.
export const BAR_CHOICES_ARCSEC = [1, 2, 5, 10, 15, 20, 30, 60, 120, 300];
const ARROW = 11;          // length of an arrow in the 0-100 square
const LETTER_MARGIN = 7;         // the letters of the compass stay this far from every edge of the frame (0-100 square)
const MAX_BAR_FRACTION = 0.34;   // the bar never takes more than a third of the frame

/** The longest round length that fits in a third of the frame; the smallest choice when even that does not fit. */
export function barArcsec(frameArcsec: number): number {
  const fit = BAR_CHOICES_ARCSEC.filter((v) => v <= frameArcsec * MAX_BAR_FRACTION);
  return fit.length ? fit[fit.length - 1] : BAR_CHOICES_ARCSEC[0];
}

/** The picture is a square of side max(nx, ny) pixels with the grid centred in it, so the frame is that many pixels wide. */
export function compassLayout(g: FrameGeometry): CompassLayout {
  const side = Math.max(g.shape[0], g.shape[1]);
  const frameArcsec = side * g.pixel_arcsec;
  const bar = barArcsec(frameArcsec);
  // The letters sit a third of an arrow beyond the tips (FrameCompass.tsx). Whatever the rotation, the centre is moved just enough that both letters stay
  // inside the frame with a margin of LETTER_MARGIN in the 0-100 square.
  const reach = ARROW * 1.32;
  const fit = (c: number, dn: number, de: number) => {
    const lo = Math.min(0, dn, de) * reach, hi = Math.max(0, dn, de) * reach;
    return Math.min(Math.max(c, LETTER_MARGIN - lo), 100 - LETTER_MARGIN - hi);
  };
  const centre: [number, number] = [fit(80, g.north[0], g.east[0]), fit(80, -g.north[1], -g.east[1])];
  const tip = (v: [number, number]): [number, number] => [centre[0] + v[0] * ARROW, centre[1] - v[1] * ARROW];   // y up in the grid, down on the screen
  return {
    centre, north: tip(g.north), east: tip(g.east), bar_arcsec: bar, bar_width: (bar / frameArcsec) * 100, bar_label: `${bar}″`,
    label: `Compass: north points ${direction(g.north)}, east ${direction(g.east)}. Scale bar: ${bar} arcsec.`,
  };
}

/** A direction of the grid in words (the eight compass points of the screen), for the screen-reader label. */
export function direction(v: [number, number]): string {
  const deg = (Math.atan2(v[1], v[0]) * 180) / Math.PI;         // 0 = right, 90 = up
  const names = ["right", "up and right", "up", "up and left", "left", "down and left", "down", "down and right"];
  return names[((Math.round(deg / 45) % 8) + 8) % 8];
}

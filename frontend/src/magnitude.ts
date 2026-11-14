// HIPPARCHUS: magnitudes, display only. The one place that holds the formulas; no imports, so the tests load it on their own.
//
//   change in magnitude   dm = -2.5 log10(ratio)         (negative = brighter; a ratio of 2.56 gives -1.02 mag)
//   a floor as magnitudes  2.5 log10(1 + floor)           (10% gives 0.10 mag, 2.3% gives 0.025 mag)
//   error in magnitudes   sigma_m = (2.5 / ln 10) sigma_f / f = 1.0857 sigma_f / f
//   AB magnitude          m_AB = 23.9 - 2.5 log10(f / uJy)
// Nothing here is measured: every number is a re-expression of one the analysis already holds. A ratio at or below zero, a missing value or a value
// that is not finite gives null, never NaN.

// The same limit as ratioNoiseDominated in noiseNote.ts (kept here so this module has no runtime import); tests/ratioValidity.test.mjs keeps the two equal.
const noisy = (a: number | null | undefined, b: number | null | undefined): boolean => [a, b].some((s) => s != null && Number.isFinite(s) && Math.abs(s) < 5);

// Constants of the magnitude formulas above: 2.5 / ln 10, and the AB zero point for fluxes in microjansky.
export const MAG_PER_LN = 2.5 / Math.LN10; // 1.0857362...
export const AB_ZERO_UJY = 23.9;

/** Optical (ASAS-SN) and infrared (SPHEREx) magnitudes are measured in different bands: the sentence shown beside every ASAS-SN card. */
export const OPTICAL_VS_INFRARED_NOTE = "Optical (ASAS-SN) and infrared (SPHEREx) magnitude changes are not directly comparable; the comparison is qualitative.";

// True for a finite number; a missing or non-finite value never reaches a formula.
const ok = (x: number | null | undefined): x is number => typeof x === "number" && Number.isFinite(x);

/** Change in magnitude for a later / earlier flux ratio. Null unless the ratio is a finite number above zero. */
export function deltaMag(ratio: number | null | undefined): number | null {
  if (!ok(ratio) || ratio <= 0) return null;
  const m = -2.5 * Math.log10(ratio);
  return Number.isFinite(m) ? m + 0 : null; // + 0 turns -0 into 0
}

/** A fractional calibration floor (0.10 for 10%) as a size in magnitudes. Null unless it is a finite number of at least zero. */
export function floorMag(floor: number | null | undefined): number | null {
  if (!ok(floor) || floor < 0) return null;
  const m = 2.5 * Math.log10(1 + floor);
  return Number.isFinite(m) ? m : null;
}

/** Error in magnitudes from an error sigma_f on a flux f (the same unit). Null unless f is above zero and sigma_f is finite and not negative. */
export function sigmaMag(sigmaF: number | null | undefined, f: number | null | undefined): number | null {
  if (!ok(sigmaF) || !ok(f) || f <= 0 || sigmaF < 0) return null;
  const s = MAG_PER_LN * (sigmaF / f);
  return Number.isFinite(s) ? s : null;
}

/** AB magnitude of a flux density in microjansky. Null unless the flux is a finite number above zero. */
export function abMag(fluxMicroJy: number | null | undefined): number | null {
  if (!ok(fluxMicroJy) || fluxMicroJy <= 0) return null;
  const m = AB_ZERO_UJY - 2.5 * Math.log10(fluxMicroJy);
  return Number.isFinite(m) ? m : null;
}

/** An aperture sum in MJy/sr summed over pixels, times the solid angle of one pixel (sr), as microjansky inside the aperture. 1 MJy = 1e12 uJy. */
export function apertureMicroJy(sumMJyPerSr: number | null | undefined, srPerPixel: number | null | undefined): number | null {
  if (!ok(sumMJyPerSr) || !ok(srPerPixel) || srPerPixel <= 0) return null;
  const v = sumMJyPerSr * srPerPixel * 1e12;
  return Number.isFinite(v) ? v : null;
}

// The real minus sign used in signed magnitudes.
const MINUS = "\u2212";
/** A signed magnitude with a real minus sign and two decimals (three below 0.1): "−1.02", "+0.25", "+0.025". */
export function fmtSigned(m: number): string {
  const a = Math.abs(m), s = a < 0.1 ? a.toFixed(3) : a.toFixed(2);
  return Number(s) === 0 ? "0.00" : `${m < 0 ? MINUS : "+"}${s}`;
}
/** A size in magnitudes with two significant figures: "0.10", "0.025". */
export const fmtSize = (m: number): string => m.toPrecision(2);

/** "−1.02 mag, brighter" / "+0.25 mag, fainter" / "0.00 mag, no change". Null when the ratio gives no magnitude. */
export function deltaMagText(ratio: number | null | undefined): string | null {
  const m = deltaMag(ratio);
  if (m == null) return null;
  const t = fmtSigned(m);
  return `${t} mag, ${t === "0.00" ? "no change" : m < 0 ? "brighter" : "fainter"}`;
}

/** The pieces of a pair that a magnitude needs; Pair satisfies it. */
export interface MagPair { snr_a?: number | null; snr_b?: number | null;
  flux_ratio: number | null;
  delta_flux_err?: number | null;
  flux_a?: { flux: number; flux_err: number } | null;
  flux_b?: { flux: number; flux_err: number } | null;
  lambda_a_um?: number; lambda_b_um?: number;
  calibration_floor?: number | null; calibration_floor_conservative?: number | null;
  sr_per_pixel?: number | null;
}

export interface PairMagnitudes {
  dm: number; text: string;
  /** Photon-noise error of dm. */
  dmErr: number | null;
  floorCentral: number | null; floorConservative: number | null;
  /** AB magnitude of the aperture in the earlier and the later photo, only where the pixel solid angle is known. */
  ab: { a: number; b: number; lambdaA: number; lambdaB: number } | null;
}

/** Everything the page says in magnitudes about one pair; null when the ratio gives none. */
export function pairMagnitudes(p: MagPair | null | undefined): PairMagnitudes | null {
  if (!p || noisy(p.snr_a, p.snr_b)) return null;
  const dm = deltaMag(p.flux_ratio);
  const text = deltaMagText(p.flux_ratio);
  if (dm == null || text == null) return null;
  // sigma_R = delta_flux_err / flux_a is the photon-noise error of the ratio R, so sigma_m = 1.0857 sigma_R / R.
  const fa = p.flux_a?.flux;
  const sigR = ok(p.delta_flux_err) && ok(fa) && fa > 0 ? p.delta_flux_err / fa : null;
  const dmErr = sigR != null ? sigmaMag(sigR, p.flux_ratio) : null;
  const ua = apertureMicroJy(p.flux_a?.flux, p.sr_per_pixel), ub = apertureMicroJy(p.flux_b?.flux, p.sr_per_pixel);
  const a = abMag(ua), b = abMag(ub);
  const ab = a != null && b != null && ok(p.lambda_a_um) && ok(p.lambda_b_um) ? { a, b, lambdaA: p.lambda_a_um, lambdaB: p.lambda_b_um } : null;
  return { dm, text, dmErr, floorCentral: floorMag(p.calibration_floor), floorConservative: floorMag(p.calibration_floor_conservative), ab };
}

/** The label of an absolute magnitude. The sum is inside the measurement aperture, not a total flux, and the label says so. */
export const abLabel = (lambdaUm: number): string => `AB magnitude at \u03BB = ${lambdaUm.toFixed(2)} \u00B5m (SPHEREx), aperture only`;

/** The one line shown next to a ratio: the change, its photon-noise error and the two floors, all in magnitudes. */
export function magLine(p: MagPair | null | undefined): string | null {
  const m = pairMagnitudes(p);
  if (!m) return null;
  const err = m.dmErr != null ? `, \u00B1${fmtSize(m.dmErr)} mag from photon noise` : "";
  const fl = m.floorCentral != null && m.floorConservative != null ? `. Calibration allowance: ${fmtSize(m.floorCentral)} mag (central), ${fmtSize(m.floorConservative)} mag (cautious)` : "";
  return `In magnitudes: ${m.text}${err}${fl}.`;
}

/** The two absolute magnitudes of a pair, one sentence each part labelled with its own wavelength; null where no pixel solid angle is known. */
export function abLine(p: MagPair | null | undefined): string | null {
  const m = pairMagnitudes(p);
  if (!m?.ab) return null;
  return `${abLabel(m.ab.lambdaA)}: ${m.ab.a.toFixed(2)} earlier; ${abLabel(m.ab.lambdaB)}: ${m.ab.b.toFixed(2)} later.`;
}

/** The two calibration floors of the stored control stars (central 2.34%, conservative 10.03%), as fractions: the floors a page text names when it does not carry its own. */
export const STANDARD_FLOORS: readonly number[] = [0.0234, 0.1003];

/** Puts the size in magnitudes beside every percentage of a text that is one of the given floors ("2.3%" becomes "2.3% (0.025 mag)", "10%" becomes "10% (0.10 mag)").
 *  Only the percentages of those floors are touched, each once (a text already carrying the magnitude is left as it is), so the sentences of the page and their tests keep their own wording. */
export function floorsInMag(text: string, floors: readonly (number | null | undefined)[] = STANDARD_FLOORS): string {
  let out = text;
  for (const f of floors) {
    const m = floorMag(f);
    if (m == null || f == null) continue;
    const forms = new Set([`${(100 * f).toFixed(1)}`, `${+(100 * f).toFixed(1)}`, ...(f >= 0.05 ? [`${(100 * f).toFixed(0)}`] : [])]);
    for (const n of forms) {
      const re = new RegExp(`(?<![\\d.])${n.replace(".", "\\.")}%(?![\\d]| \\()`, "g");
      out = out.replace(re, (t) => `${t} (${fmtSize(m)} mag)`);
    }
  }
  return out;
}

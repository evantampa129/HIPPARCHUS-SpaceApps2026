import type { Pair } from "./api";

// The same limit as ratioNoiseDominated in noiseNote.ts (kept here so this module has no runtime import); tests/ratioValidity.test.mjs keeps the two equal.
const noisy = (a: number | null | undefined, b: number | null | undefined): boolean => [a, b].some((s) => s != null && Number.isFinite(s) && Math.abs(s) < 5);

// A CSV cell: empty for a missing value, quoted when it holds a comma, quote or line break.
const cell = (v: unknown): string => {
  if (v === null || v === undefined) return "";
  const s = typeof v === "number" ? (Number.isFinite(v) ? String(v) : "") : String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

/** The two parts of the error of one flux ratio R, as calibration_floor.significance_with_floor splits them: sigma_R = delta_flux_err / flux_a (photon noise) and f R (floor).
 *  S_f = (R - 1) / sqrt(sigma_R^2 + (f R)^2). Nothing new is computed: these are the terms of the stored formula. */
export function uncertaintySplit(p: Pair): { ratio: number; photon: number; central: number | null; conservative: number | null } | null {
  const fa = p.flux_a?.flux, R = p.flux_ratio;
  if (R == null || !fa || fa <= 0 || p.delta_flux_err == null || noisy(p.snr_a, p.snr_b)) return null;
  return {
    ratio: R, photon: p.delta_flux_err / fa,
    central: p.calibration_floor != null ? p.calibration_floor * R : null,
    conservative: p.calibration_floor_conservative != null ? p.calibration_floor_conservative * R : null,
  };
}

// The sentence that gives the two parts of a ratio's error, or null when they are not known.
export function splitText(p: Pair): string | null {
  const u = uncertaintySplit(p);
  if (!u) return null;
  const f = (x: number) => x.toFixed(3);
  const fl = u.central != null && u.conservative != null ? `calibration floor ±${f(u.central)} (central) or ±${f(u.conservative)} (cautious)` : "no calibration floor applied";
  return `Error of the brightness ratio ${u.ratio.toFixed(2)}: photon noise ±${f(u.photon)}; ${fl}. The two add in quadrature.`;
}

// Column order of the pair table.
export const PAIR_COLUMNS = ["pair_id", "epoch_a", "epoch_b", "days_apart", "wavelength_a_um", "wavelength_b_um", "flux_ratio", "delta_flux", "delta_flux_err",
  "significance", "significance_with_floor", "significance_with_floor_conservative", "calibration_floor", "calibration_floor_conservative", "changed", "flux_ratio_valid"] as const;

/** The pair table of a result as CSV. Header lines start with #; one row per comparable pair. */
export function pairsCsv(pairs: Pair[], star: string, generatedAt: string): string {
  const head = [`# HIPPARCHUS pair table for ${star}`, "# One row per comparable pair. Significances are in sigma; floors are fractions. flux_ratio_valid is false where a photo has S/N below 5: that ratio is dominated by noise and is kept only as raw data. Experimental: a flag is not a discovery."];
  const rows = pairs.map((p) => [p.pair_id, p.a, p.b, p.dt_days, p.lambda_a_um, p.lambda_b_um, p.flux_ratio, p.delta_flux, p.delta_flux_err,
    p.significance, p.significance_with_floor, p.significance_with_floor_conservative, p.calibration_floor, p.calibration_floor_conservative, p.changed,
    p.flux_ratio == null ? null : !noisy(p.snr_a, p.snr_b)].map(cell).join(","));
  return [...head, PAIR_COLUMNS.join(","), ...rows].join("\n") + "\n";
}

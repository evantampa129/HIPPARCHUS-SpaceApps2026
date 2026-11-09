// Pure helpers of the motion-track panel: where the measured centroids and the fitted vector fall on the sky, frame by frame. DISPLAY ONLY: every number comes from
// GET /motion_track/{id} (the stored proper-motion evidence); nothing here measures or fits. No imports, so the unit tests transpile and load this file alone.

// Shapes of the motion-track response: one measured epoch, the fit, and the whole track.
export interface TrackEpoch { obs_id: string; mjd: number; ra: number; dec: number; sx_px: number; sy_px: number; pix_arcsec: number; selected: boolean }
export interface TrackFit {
  status: string; ref_ra_deg: number; ref_dec_deg: number; t0_mjd: number;
  mu_E_arcsec_yr: number; mu_N_arcsec_yr: number; mu_E_err: number; mu_N_err: number; n_selected: number; baseline_days: number;
}
export interface MotionTrack {
  label: string; name: string; fit: TrackFit; epochs: TrackEpoch[];
  published: { source: string; published_mu_E_arcsec_yr?: number; published_mu_N_arcsec_yr?: number; published_mu_total_arcsec_yr?: number } | null;
}
// One epoch as arcsec east and north of the reference position, with its centroid error.
export interface TrackPoint { obs_id: string; mjd: number; date: string; e: number; n: number; se: number; sn: number }

/** Modified Julian Date to a calendar day (UTC), for the label of a frame. */
export const mjdDate = (mjd: number) => new Date(Date.UTC(1858, 10, 17) + mjd * 86400000).toISOString().slice(0, 10);

/** The selected epochs as arcsec east and north of the fit's reference position, oldest first. East is positive towards increasing RA (drawn to the left by the panel). */
export function trackPoints(t: MotionTrack): TrackPoint[] {
  const { ref_ra_deg: ra0, ref_dec_deg: dec0 } = t.fit;
  const c = Math.cos((dec0 * Math.PI) / 180);
  return t.epochs.filter((r) => r.selected).sort((a, b) => a.mjd - b.mjd).map((r) => ({
    obs_id: r.obs_id, mjd: r.mjd, date: mjdDate(r.mjd),
    e: (r.ra - ra0) * c * 3600, n: (r.dec - dec0) * 3600, se: r.sx_px * r.pix_arcsec, sn: r.sy_px * r.pix_arcsec,
  }));
}

/** The fitted straight line at one MJD, relative to the same reference as trackPoints (the weighted intercept is taken from the points). */
export function fitAt(t: MotionTrack, pts: TrackPoint[], mjd: number): { e: number; n: number } {
  const yr = (m: number) => (m - t.fit.t0_mjd) / 365.25;
  const mean = (v: number[]) => v.reduce((a, b) => a + b, 0) / (v.length || 1);
  const e0 = mean(pts.map((p) => p.e - t.fit.mu_E_arcsec_yr * yr(p.mjd)));
  const n0 = mean(pts.map((p) => p.n - t.fit.mu_N_arcsec_yr * yr(p.mjd)));
  return { e: e0 + t.fit.mu_E_arcsec_yr * yr(mjd), n: n0 + t.fit.mu_N_arcsec_yr * yr(mjd) };
}

/** Square view box (arcsec) around the points and the fitted line with a margin; equal scale in both axes. East is to the left, so x = -east. */
export function viewBox(pts: TrackPoint[], line: { e: number; n: number }[]) {
  const all = [...pts.map((p) => ({ e: p.e, n: p.n })), ...line];
  if (!all.length) return { x: -1, y: -1, size: 2 };
  const es = all.map((p) => p.e), ns = all.map((p) => p.n);
  const cx = (Math.min(...es) + Math.max(...es)) / 2, cy = (Math.min(...ns) + Math.max(...ns)) / 2;
  const size = Math.max(Math.max(...es) - Math.min(...es), Math.max(...ns) - Math.min(...ns), 1) * 1.3;
  return { x: -cx - size / 2, y: -cy - size / 2, size };
}

/** Frame k shows the points up to and including k; the index is clamped, so a stale slider value never draws nothing or throws. */
export const visibleCount = (k: number, n: number) => (n <= 0 ? 0 : Math.min(Math.max(Math.floor(k), 0), n - 1) + 1);

/** Plain-language summary of the fit, with the published value when the evidence has one. */
export function summary(t: MotionTrack): string {
  const f = t.fit, tot = Math.hypot(f.mu_E_arcsec_yr, f.mu_N_arcsec_yr);
  let s = `Fitted motion ${f.mu_E_arcsec_yr.toFixed(2)} ± ${f.mu_E_err.toFixed(2)} arcsec/yr east, ${f.mu_N_arcsec_yr.toFixed(2)} ± ${f.mu_N_err.toFixed(2)} north (${tot.toFixed(2)} in total) from ${f.n_selected} epochs over ${Math.round(f.baseline_days)} days.`;
  const p = t.published;
  if (p?.published_mu_E_arcsec_yr != null && p.published_mu_N_arcsec_yr != null) s += ` Published: ${p.published_mu_E_arcsec_yr.toFixed(2)} east, ${p.published_mu_N_arcsec_yr.toFixed(2)} north.`;
  else if (p?.published_mu_total_arcsec_yr != null) s += ` Published total: ${p.published_mu_total_arcsec_yr.toFixed(2)} arcsec/yr.`;
  return s;
}

/** A response is drawn only when it carries the EXPERIMENTAL label, a measured fit and at least two selected epochs. */
export function validTrack(t: unknown): t is MotionTrack {
  const x = t as MotionTrack | null;
  return !!x && x.label === "EXPERIMENTAL" && !!x.fit && x.fit.status === "measured" && Array.isArray(x.epochs) && x.epochs.filter((r) => r.selected).length >= 2;
}

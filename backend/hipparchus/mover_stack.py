"""Moving-object search by difference imaging and shift-and-stack (version 2, EXPERIMENTAL, not wired into the app or API).

Version 1 (mover_search.search) detects sources frame by frame at 5 sigma and then links them. This version combines the
signal of all frames along a trial trajectory before it decides anything:

  1. per frame, subtract a static reference: the median of the frames of OTHER visits, resampled to this frame's pixels;
  2. per frame, a Gaussian PSF matched filter on a sub-pixel grid; the noise is inflated where the static sky is bright
     (resampling an undersampled PSF leaves residuals there) and pixels with a bad flag get zero weight;
  3. trial linear trajectories from pairs of weak (SEED_SNR) peaks in different visits;
  4. along each trajectory the matched-filter sums of all frames are added; the best trajectories are refined;
  5. a track is kept if the combined S/N reaches THRESHOLD, stays above LOO_THRESHOLD when the strongest visit is left
     out, at least MIN_VISITS visits contribute positive signal, and the flux agrees between the visits.

Frames are used whenever some of their pixels are good: a flag at the field centre does not remove a frame, and the
OUTLIER plane is not masked (load), because the archive sets it on real moving objects. An empty answer means "none
found in these frames", not "none exists". A track is not a discovery claim: no catalogue is consulted here.

Inputs : frames with image, variance, bad, wcs, mjd, psf_fwhm_arcsec, obs_id (Frame, or quality.Epoch).
Outputs: tracks with position per frame, speed and combined S/N.
"""
from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS, FITSFixedWarning
from scipy import ndimage

from hipparchus import motion as M
from hipparchus import quality

VERSION = "2.0"
BAD_PLANES = quality.BAD_PLANES - {"OUTLIER"}
V_MIN, V_MAX = 1.5, 120.0          # arcsec per hour, as version 1
MIN_VISITS = 3                     # as version 1
MIN_SEED_DT_HOURS = 1.0
SUB = 3                            # sub-pixel samples per pixel and axis
MODEL_ERROR = 0.2                  # noise added per unit of static-sky surface brightness
SEED_SNR = 2.0
SEEDS_PER_FRAME = 25
THRESHOLD = 8.5                    # combined S/N of a track
LOO_THRESHOLD = 5.0                # combined S/N without the strongest visit
VISIT_SNR = 0.5                    # a visit "contributes" above this
MAX_FRAME_SHARE_SNR = 8.0          # per-frame cap, in S/N, used only for the leave-one-visit-out test
REFINE = 40
FLUX_SCATTER = 0.3                 # fractional flux variation between visits allowed on top of the noise
MAX_FLUX_CHI2 = 4.0                # reduced chi-square of the visit fluxes about their mean
MAX_TRACKS = 10


@dataclass
class Frame:
    """One cutout with the mask of this search (OUTLIER pixels kept)."""

    obs_id: str
    mjd: float
    image: np.ndarray
    variance: np.ndarray
    bad: np.ndarray
    wcs: WCS
    psf_fwhm_arcsec: float


def load(path: str, obs_id: str) -> Frame:
    """Read a cutout FITS file (IMAGE, FLAGS, VARIANCE, ZODI) with BAD_PLANES of this module."""
    with warnings.catch_warnings(), fits.open(path) as h:
        warnings.simplefilter("ignore", FITSFixedWarning)
        hdr = h["IMAGE"].header
        planes = quality.plane_bits(h["FLAGS"].header)
        bits = sum(b for name, b in planes.items() if name in BAD_PLANES)
        return Frame(obs_id, float(hdr["MJD-AVG"]), h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float),
                     h["VARIANCE"].data.astype(float), (h["FLAGS"].data.astype(np.int64) & bits) != 0, WCS(hdr),
                     float(hdr.get("PSF_FWHM", np.nan)))


def _design(a, b):
    return np.stack([np.ones_like(a), a, b, a * a, a * b, b * b, a ** 3, a * a * b, a * b * b, b ** 3], axis=-1)


class _Geometry:
    """Cubic fits of pixel <-> tangent plane (arcsec) for one frame; avoids thousands of iterative WCS inversions."""

    def __init__(self, wcs, shape, ra0, dec0):
        ny, nx = shape
        gx, gy = np.meshgrid(np.linspace(-6, nx + 5, 12), np.linspace(-6, ny + 5, 12))
        gx, gy = gx.ravel(), gy.ravel()
        ra, dec = wcs.celestial.pixel_to_world_values(gx, gy)
        xi, eta = M.to_plane(ra, dec, ra0, dec0)
        self.to_plane_c = np.linalg.lstsq(_design(gx / nx, gy / ny), np.column_stack([xi, eta]), rcond=None)[0]
        self.s = float(max(np.abs(xi).max(), np.abs(eta).max()))
        self.to_pix_c = np.linalg.lstsq(_design(xi / self.s, eta / self.s), np.column_stack([gx, gy]), rcond=None)[0]
        self.centre = np.array([xi.mean(), eta.mean()])
        self.radius = float(np.hypot(xi - xi.mean(), eta - eta.mean()).max())
        self.shape = shape

    def plane(self, x, y):
        out = _design(np.asarray(x, float) / self.shape[1], np.asarray(y, float) / self.shape[0]) @ self.to_plane_c
        return out[..., 0], out[..., 1]

    def pixel(self, xi, eta):
        far = (xi - self.centre[0]) ** 2 + (eta - self.centre[1]) ** 2 > self.radius ** 2   # the fit is not valid out there
        a, b = xi / self.s, eta / self.s
        x, y = (c[0] + a * (c[1] + a * (c[3] + a * c[6] + b * c[7]) + b * (c[4] + b * c[8])) + b * (c[2] + b * (c[5] + b * c[9]))
                for c in self.to_pix_c.T)
        return np.where(far, -1e6, x), np.where(far, -1e6, y)


def _kernels(sigma_px):
    h = max(2, int(math.ceil(3.0 * sigma_px)))
    y, x = np.mgrid[-h:h + 1, -h:h + 1].astype(float)
    offs = (np.arange(SUB) - (SUB - 1) / 2) / SUB
    for j, oy in enumerate(offs):
        for i, ox in enumerate(offs):
            k = np.exp(-((x - ox) ** 2 + (y - oy) ** 2) / (2 * sigma_px ** 2))
            yield i, j, k / k.sum()


def _prepare(frames):
    """Per frame: matched-filter numerator and denominator on the sub-pixel grid, after static subtraction."""
    frames = sorted(frames, key=lambda f: f.mjd)
    ref_f = frames[len(frames) // 2]
    ny, nx = ref_f.image.shape
    ra0, dec0 = (float(v) for v in ref_f.wcs.celestial.pixel_to_world_values((nx - 1) / 2, (ny - 1) / 2))
    geo = [_Geometry(f.wcs, f.image.shape, ra0, dec0) for f in frames]
    vis = M.visits([f.mjd for f in frames])
    subs, goods = [], []
    for f in frames:
        good = ~f.bad & np.isfinite(f.image) & np.isfinite(f.variance) & (f.variance > 0)
        img = f.image - M.background(f.image, ~good, 15)
        subs.append(np.where(good, img, 0.0))
        goods.append(good)
    maps = []
    for k, f in enumerate(frames):
        h, w = f.image.shape
        yy, xx = np.mgrid[0:h, 0:w]
        xi, eta = geo[k].plane(xx, yy)
        stack = []
        for j in range(len(frames)):
            if vis[j] == vis[k]:
                continue
            x, y = geo[j].pixel(xi, eta)
            val = ndimage.map_coordinates(subs[j], [y, x], order=3, mode="constant", cval=0.0)
            ok = ndimage.map_coordinates(goods[j].astype(float), [y, x], order=1, mode="constant", cval=0.0)
            stack.append(np.where(ok > 0.75, val, np.nan))
        if stack:
            st = np.array(stack)
            n = np.sum(np.isfinite(st), axis=0)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                ref = np.where(n > 0, np.nanmedian(st, axis=0), 0.0)
        else:
            ref, n = np.zeros(f.image.shape), np.zeros(f.image.shape)
        good = goods[k] & (n > 0)
        var0 = np.where(goods[k], f.variance, 1.0)
        bright = ndimage.maximum_filter(np.abs(ref), size=3)
        var = var0 * (1.0 + 1.57 / np.maximum(n, 1)) + (MODEL_ERROR * bright) ** 2
        wgt = np.where(good, 1.0 / var, 0.0)
        d = np.where(good, subs[k] - ref, 0.0)
        fwhm = f.psf_fwhm_arcsec if np.isfinite(f.psf_fwhm_arcsec) else 9.0
        sigma = fwhm / M.pixel_scale_arcsec(f.wcs) * M.FWHM_TO_SIGMA
        num, den = np.zeros((h * SUB, w * SUB)), np.zeros((h * SUB, w * SUB))
        for i, j, ker in _kernels(sigma):
            num[j::SUB, i::SUB] = ndimage.correlate(d * wgt, ker, mode="constant")
            dd = ndimage.correlate(wgt, ker * ker, mode="constant")
            full = ndimage.correlate(np.where(goods[k], 1.0, 0.0), ker * ker, mode="constant") / np.sum(ker * ker)
            den[j::SUB, i::SUB] = np.where(full > 0.5, dd, 0.0)   # too little of the PSF on good pixels: no information
        snr = np.where(den > 0, num / np.sqrt(np.where(den > 0, den, 1.0)), 0.0)
        vals = snr[den > 0]
        scale = max(1.0, float(1.4826 * np.median(np.abs(vals - np.median(vals))))) if vals.size > 50 else 1.0
        maps.append((num / scale ** 2, den / scale ** 2))
    return frames, geo, vis, maps, (ra0, dec0)


def _evaluate(p, t_h, geo, maps):
    """num, den (hypotheses x frames) of linear trajectories p = [xi, eta, vxi, veta] at hour 0."""
    num, den = np.zeros((len(p), len(maps))), np.zeros((len(p), len(maps)))
    for k, (nm, dm) in enumerate(maps):
        x, y = geo[k].pixel(p[:, 0] + p[:, 2] * t_h[k], p[:, 1] + p[:, 3] * t_h[k])
        ix = np.floor((x + 0.5) * SUB).astype(np.int64)
        iy = np.floor((y + 0.5) * SUB).astype(np.int64)
        inside = (ix >= 0) & (ix < nm.shape[1]) & (iy >= 0) & (iy < nm.shape[0])
        num[inside, k] = nm[iy[inside], ix[inside]]
        den[inside, k] = dm[iy[inside], ix[inside]]
    return num, den


def _scores(p, t_h, geo, maps, vis_onehot):
    """(combined S/N, leave-strongest-visit-out S/N, number of contributing visits) per trajectory."""
    num, den = _evaluate(p, t_h, geo, maps)
    total = num.sum(1) / np.sqrt(np.maximum(den.sum(1), 1e-300))
    nv, dv = num @ vis_onehot, den @ vis_onehot
    zv = nv / np.sqrt(np.maximum(dv, 1e-300))
    n_vis = np.sum((zv > VISIT_SNR) & (dv > 0), axis=1)
    capped = np.minimum(num, MAX_FRAME_SHARE_SNR * np.sqrt(den)) @ vis_onehot
    best = np.argmax(np.where(dv > 0, capped / np.sqrt(np.maximum(dv, 1e-300)), -np.inf), axis=1)
    r = np.arange(len(p))
    loo = (capped.sum(1) - capped[r, best]) / np.sqrt(np.maximum(dv.sum(1) - dv[r, best], 1e-300))
    loo = np.where(dv.sum(1) - dv[r, best] > 0, loo, 0.0)
    # A real object shows up in every visit that looks at it: the visit fluxes must agree with their weighted mean.
    seen = dv > 0
    flux = np.where(seen, nv / np.maximum(dv, 1e-300), 0.0)
    mean = num.sum(1) / np.maximum(den.sum(1), 1e-300)
    var = 1.0 / np.maximum(dv, 1e-300) + (FLUX_SCATTER * mean[:, None]) ** 2
    chi2 = np.sum(np.where(seen, (flux - mean[:, None]) ** 2 / var, 0.0), axis=1) / np.maximum(seen.sum(1) - 1, 1)
    loo = np.where(chi2 <= MAX_FLUX_CHI2, loo, -np.inf)
    speed = np.hypot(p[:, 2], p[:, 3])
    total = np.where((speed >= V_MIN) & (speed <= V_MAX), total, -np.inf)
    return total, loo, n_vis


def _seeds(frames, geo, maps):
    out = []
    for k, (num, den) in enumerate(maps):
        snr = np.where(den > 0, num / np.sqrt(np.where(den > 0, den, 1.0)), 0.0)
        peak = (snr == ndimage.maximum_filter(snr, size=2 * SUB + 1)) & (snr >= SEED_SNR)
        iy, ix = np.nonzero(peak)
        order = np.argsort(-snr[iy, ix], kind="stable")[:SEEDS_PER_FRAME]
        xi, eta = geo[k].plane((ix[order] + 0.5) / SUB - 0.5, (iy[order] + 0.5) / SUB - 0.5)
        out += [(k, float(a), float(b)) for a, b in zip(np.atleast_1d(xi), np.atleast_1d(eta))]
    return np.array(out, float).reshape(-1, 3)


def _refine(p, t_h, geo, maps, onehot, step_pos, step_vel):
    """Coordinate search of each trajectory for a higher combined S/N."""
    best = _scores(p, t_h, geo, maps, onehot)[0]
    moves = np.vstack([np.eye(4), -np.eye(4)])
    for shrink in (1.0, 1.0, 0.5, 0.5, 0.25, 0.25):
        step = np.array([step_pos, step_pos, step_vel, step_vel]) * shrink
        for m in moves:
            q = p + m * step
            s = _scores(q, t_h, geo, maps, onehot)[0]
            up = s > best
            p, best = np.where(up[:, None], q, p), np.where(up, s, best)
    return p


def search(frames: list, threshold: float = THRESHOLD, loo_threshold: float = LOO_THRESHOLD) -> dict:
    """Tracks of objects moving V_MIN..V_MAX arcsec per hour, seen in at least MIN_VISITS visits."""
    frames = sorted(frames, key=lambda f: f.mjd)
    base = {"version": VERSION, "n_frames": len(frames), "tracks": [],
            "settings": {"threshold": threshold, "loo_threshold": loo_threshold, "model_error": MODEL_ERROR, "seed_snr": SEED_SNR}}
    if len(frames) == 0 or len(np.unique(M.visits([f.mjd for f in frames]))) < MIN_VISITS:
        return {**base, "status": "too_few_frames", "reason": f"The search needs frames from at least {MIN_VISITS} visits."}
    frames, geo, vis, maps, (ra0, dec0) = _prepare(frames)
    maps = [(n.copy(), d.copy()) for n, d in maps]
    t = np.array([f.mjd for f in frames])
    t_ref = float(t.mean())
    t_h = (t - t_ref) * 24.0
    onehot = (vis[:, None] == np.unique(vis)[None, :]).astype(float)
    seeds = _seeds(frames, geo, maps)
    tracks: list[dict] = []
    if len(seeds) >= 2:
        k = seeds[:, 0].astype(int)
        dt = t_h[k][None, :] - t_h[k][:, None]
        dx, dy = seeds[:, 1][None, :] - seeds[:, 1][:, None], seeds[:, 2][None, :] - seeds[:, 2][:, None]
        with np.errstate(invalid="ignore", divide="ignore"):
            vx, vy = dx / dt, dy / dt
        sp = np.hypot(vx, vy)
        a, b = np.nonzero((dt >= MIN_SEED_DT_HOURS) & (sp >= V_MIN) & (sp <= V_MAX))
        p = np.column_stack([seeds[a, 1] - vx[a, b] * t_h[k[a]], seeds[a, 2] - vy[a, b] * t_h[k[a]], vx[a, b], vy[a, b]])
    else:
        p = np.empty((0, 4))
    span = max(float(t_h.max() - t_h.min()), 1.0)
    while len(p) and len(tracks) < MAX_TRACKS:
        total = np.concatenate([_scores(p[i:i + 20000], t_h, geo, maps, onehot)[0] for i in range(0, len(p), 20000)])
        top = p[np.argsort(-total, kind="stable")[:REFINE]]
        q = _refine(top, t_h, geo, maps, onehot, 3.0, 6.0 / span)
        cand = np.vstack([q, top])
        total, loo, n_vis = _scores(cand, t_h, geo, maps, onehot)
        ok = (total >= threshold) & (loo >= loo_threshold) & (n_vis >= MIN_VISITS)
        if not ok.any():
            break
        best = cand[np.where(ok)[0][np.argmax(total[ok])]]
        score = float(total[ok].max())
        num, den = _evaluate(best[None, :], t_h, geo, maps)
        per = {}
        for i, f in enumerate(frames):
            x, y = geo[i].pixel(best[0] + best[2] * t_h[i], best[1] + best[3] * t_h[i])
            x, y = float(x), float(y)
            h, w = f.image.shape
            if -0.5 <= x <= w - 0.5 and -0.5 <= y <= h - 0.5:
                z = float(num[0, i] / math.sqrt(den[0, i])) if den[0, i] > 0 else 0.0
                per[f.obs_id] = {"x": x, "y": y, "snr": z, "detected": bool(den[0, i] > 0 and z > 0)}
            # The signal of this track is used up: remove a PSF-sized disk from this frame's maps.
            if -4 <= x <= w + 3 and -4 <= y <= h + 3:
                yy, xx = np.mgrid[0:maps[i][0].shape[0], 0:maps[i][0].shape[1]]
                disk = np.hypot((xx + 0.5) / SUB - 0.5 - x, (yy + 0.5) / SUB - 0.5 - y) <= 1.5
                maps[i][0][disk] = 0.0
                maps[i][1][disk] = 0.0
        ra, dec = M.from_plane(best[0], best[1], ra0, dec0)
        i_best = np.where(ok)[0][np.argmax(total[ok])]
        tracks.append({"id": len(tracks) + 1, "snr": round(score, 2), "loo_snr": round(float(loo[i_best]), 2), "n_visits": int(n_vis[i_best]),
                       "speed_arcsec_per_hour": round(float(np.hypot(best[2], best[3])), 2),
                       "bearing_deg": round(float(math.degrees(math.atan2(best[2], best[3])) % 360.0), 1),
                       "ra": float(ra), "dec": float(dec), "mjd_ref": t_ref, "frames": per})
    return {**base, "status": "ok", "n_seeds": int(len(seeds)), "n_hypotheses": int(len(p)), "tracks": tracks,
            "reason": None if tracks else "No moving track was found in these frames."}

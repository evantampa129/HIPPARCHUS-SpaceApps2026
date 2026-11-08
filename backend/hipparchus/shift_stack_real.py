"""ADV-17 shift-and-stack on real cutouts (EXPERIMENTAL; the movers are SIMULATED).

We take real SPHEREx cutouts (their own pixels, variances, flags and WCS), add a simulated moving point
source, undo a grid of trial velocities and co-add with matched-filter weights. A search over every start
position and trial velocity returns the highest stacked S/N. We use that to measure

* recovery against injected flux and velocity, and
* false positives from three controls: noise-only frames, real frames with shuffled times, and the real
  frames with no injection.

Method in short. Each frame becomes a pair of images (num, den): the PSF-weighted flux sum and the
PSF-weighted inverse variance, with flagged, non-finite and bright-static-source pixels carrying no weight.
The stacked flux estimate at a start position p0 for velocity v is sum_i num_i(p0 + v dt_i) / sum_i den_i(...),
its uncertainty is 1/sqrt(sum_i den_i(...)), and S/N is their ratio. Frames are first resampled onto the
reference frame's pixel grid through their own WCS (4x finer), so the trial shifts are exact translations.

Flux is quoted in units of the single-frame matched-filter flux error at the injection position (the median
over the frames of 1 / sqrt(den)). The source is a circular Gaussian of assumed width; that width is an
assumption, not the SPHEREx ePSF. Nothing here is a detection claim and no calibrated depth is derived.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

Q = 4                      # fine-grid oversampling of the reference pixel grid
EXTENT = 6                 # fine grid reaches this many reference pixels beyond the reference frame
MARGIN = 3                 # start positions stay this far from the reference frame edge
STATIC_Z = 4.0             # pixels above this z (background-subtracted, in their own frame) are masked as static sources
BG_BOX = 11                # median-filter box (pixels) for the large-scale background
SIGMA_PX = 1.2             # assumed Gaussian width, pixels (the same assumption as injection_recovery_real_cutouts)
DETECT_SNR = 6.0           # detection threshold, fixed before any run
TOL_PX = 2.0               # a recovered track must start and end within this distance of the true one


# Normalised Gaussian smoothing kernel for a given sigma in pixels.
def gauss_kernel(sigma: float) -> np.ndarray:
    r = max(2, int(np.ceil(3.5 * sigma)))
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    k = np.exp(-(x ** 2 + y ** 2) / (2 * sigma ** 2))
    return k / k.sum()


def background(img, invalid=None, box=BG_BOX):
    """Large-scale background: a median filter that follows the real, spatially structured sky.

    Pixels in `invalid` (flagged, non-finite or masked sources) are replaced by the median of the valid ones first,
    so they do not pull the background.
    """
    good = np.isfinite(img) if invalid is None else (np.isfinite(img) & ~invalid)
    work = np.where(good, img, np.median(img[good]) if good.any() else 0.0)
    return ndimage.median_filter(work, size=box, mode="nearest")


def static_mask(img, var, bad, z=STATIC_Z):
    """(mask, lam): mask is True where a frame carries a bright source or an unusable pixel.

    lam >= 1 rescales the stated variance to the scatter of the background-subtracted pixels, because
    the real sky is structured and the stated variance alone understates it.
    """
    ok = ~bad & np.isfinite(img) & np.isfinite(var) & (var > 0)
    r = img - background(img)
    zz = np.zeros(img.shape)
    zz[ok] = r[ok] / np.sqrt(var[ok])
    mad = 1.4826 * np.median(np.abs(zz[ok] - np.median(zz[ok]))) if ok.any() else 1.0
    lam = max(1.0, float(mad) ** 2)
    zz = zz / np.sqrt(lam)
    m = ndimage.binary_dilation((zz > z) | (zz < -(z + 1.0)), iterations=2)
    return (m & ok) | ~ok, lam


class Frame:
    """One cutout prepared for stacking. `image` and `variance` can be replaced to inject or redraw noise."""

    def __init__(self, ep, ref, sigma=SIGMA_PX):
        self.obs_id, self.mjd = ep.obs_id, float(ep.mjd)
        self.image = np.asarray(ep.image, float).copy()
        self.variance = np.asarray(ep.variance, float)
        bad = np.asarray(ep.bad, bool)
        self.invalid, self.lam = static_mask(self.image, self.variance, bad, STATIC_Z)
        self.sigma = sigma
        ny, nx = self.image.shape
        # Geometry through the WCS: reference pixel offset -> this frame's pixel offset (a local affine map).
        cx, cy = (ref.image.shape[1] - 1) / 2.0, (ref.image.shape[0] - 1) / 2.0
        sky = ref.wcs.pixel_to_world(np.array([cx, cx + 1, cx]), np.array([cy, cy, cy + 1]))
        px, py = ep.wcs.world_to_pixel(sky)
        self.c = np.array([px[0], py[0]])
        self.T = np.array([[px[1] - px[0], px[2] - px[0]], [py[1] - py[0], py[2] - py[0]]])
        self.cref = np.array([cx, cy])
        self.shape = (ny, nx)

    def to_ref(self, p):
        """Reference-frame pixel positions (x, y) -> this frame's pixel positions."""
        p = np.asarray(p, float)
        return self.c + (self.T @ (p - self.cref).T).T if p.ndim == 2 else self.c + self.T @ (p - self.cref)


def weights(frame: Frame, image=None, variance=None):
    """num, den images (PSF-weighted flux sum and inverse variance) with masked pixels at zero weight."""
    img = frame.image if image is None else image
    var = frame.variance if variance is None else variance
    k = gauss_kernel(frame.sigma)
    w = np.where(frame.invalid, 0.0, 1.0 / np.where(var > 0, var * frame.lam, np.inf))
    d = np.where(frame.invalid, 0.0, img - background(img, frame.invalid))
    num = ndimage.correlate(d * w, k, mode="constant")
    den = ndimage.correlate(w, k ** 2, mode="constant")
    return num, den


# Coordinates of the fine grid of positions searched in the reference frame.
def fine_axes(ref_shape):
    ny, nx = ref_shape
    x0 = -EXTENT
    n = int(round((nx - 1 + 2 * EXTENT) * Q)) + 1
    m = int(round((ny - 1 + 2 * EXTENT) * Q)) + 1
    return x0, n, m


def resample(frame: Frame, num, den, ref_shape):
    """Resample num, den onto the fine reference grid; cov is True only where every neighbour carries weight."""
    x0, n, m = fine_axes(ref_shape)
    gx = x0 + np.arange(n) / Q
    gy = x0 + np.arange(m) / Q
    X, Y = np.meshgrid(gx, gy)
    pts = np.stack([X.ravel(), Y.ravel()], 1)
    fp = frame.to_ref(pts)
    coords = np.array([fp[:, 1], fp[:, 0]])
    ones = (den > 0).astype(float)
    kw = dict(order=1, mode="constant", cval=0.0)
    fn = ndimage.map_coordinates(num, coords, **kw).reshape(m, n)
    fd = ndimage.map_coordinates(den, coords, **kw).reshape(m, n)
    cov = ndimage.map_coordinates(ones, coords, **kw).reshape(m, n) > 0.999
    return np.where(cov, fn, 0.0), np.where(cov, fd, 0.0), cov


def velocity_grid(baseline_days, vmax, tol=0.25):
    """Trial velocities (px/day, reference pixels): step chosen so the end of the track is off by <= tol px per axis."""
    step = 2 * tol / max(baseline_days, 1e-9)
    n = int(np.floor(vmax / step))
    ax = np.arange(-n, n + 1) * step
    vx, vy = np.meshgrid(ax, ax)
    keep = np.hypot(vx, vy) <= vmax + 1e-9
    return np.stack([vx[keep], vy[keep]], 1)


def prepare(frames, images=None, variances=None):
    """Fine-grid (num, den, cov) arrays for every frame, in the order given."""
    out = []
    ref_shape = frames[0].shape
    for i, f in enumerate(frames):
        num, den = weights(f, None if images is None else images[i], None if variances is None else variances[i])
        out.append(resample(f, num, den, ref_shape) + (num, den))
    return out


def search(fine, dts, vgrid, ref_shape):
    """Highest stacked S/N over every start position and trial velocity.

    Returns (snr, x0, y0, vx, vy) with the start position in reference pixels at dt = 0.
    """
    x0, n, m = fine_axes(ref_shape)
    ny, nx = ref_shape
    lo_x, hi_x = int(round((MARGIN - x0) * Q)), int(round((nx - 1 - MARGIN - x0) * Q)) + 1
    lo_y, hi_y = int(round((MARGIN - x0) * Q)), int(round((ny - 1 - MARGIN - x0) * Q)) + 1
    best = (-np.inf, 0.0, 0.0, 0.0, 0.0)
    nfr = len(fine)
    for vx, vy in vgrid:
        sx = [int(round(Q * vx * t)) for t in dts]
        sy = [int(round(Q * vy * t)) for t in dts]
        if min(lo_x + a for a in sx) < 0 or max(hi_x + a for a in sx) > n:
            continue
        if min(lo_y + a for a in sy) < 0 or max(hi_y + a for a in sy) > m:
            continue
        num = den = 0.0
        ok = True
        for (fn, fd, cv), a, b in zip(fine, sx, sy):
            num = num + fn[lo_y + b:hi_y + b, lo_x + a:hi_x + a]
            den = den + fd[lo_y + b:hi_y + b, lo_x + a:hi_x + a]
            ok = ok & cv[lo_y + b:hi_y + b, lo_x + a:hi_x + a]
        if not np.any(ok):
            continue
        snr = np.where(ok & (den > 0), num / np.sqrt(np.where(den > 0, den, 1.0)), -np.inf)
        j = int(np.argmax(snr))
        if snr.flat[j] > best[0]:
            iy, ix = divmod(j, snr.shape[1])
            best = (float(snr.flat[j]), x0 + (lo_x + ix) / Q, x0 + (lo_y + iy) / Q, float(vx), float(vy))
    return best


# Position of a moving source in a frame at a time offset dt, for a start position and velocity.
def track(frame: Frame, p0, v, dt):
    return frame.to_ref(np.asarray(p0, float) + np.asarray(v, float) * dt)


def inject(frames, images, p0, v, dts, flux, sigma=SIGMA_PX):
    """Add a Gaussian of total `flux` at the track's position in each frame; returns the new image list."""
    out = []
    for f, img, dt in zip(frames, images, dts):
        x, y = track(f, p0, v, dt)
        ny, nx = img.shape
        r = int(np.ceil(5 * sigma))
        xs = np.arange(max(0, int(x) - r), min(nx, int(x) + r + 2))
        ys = np.arange(max(0, int(y) - r), min(ny, int(y) + r + 2))
        new = img.copy()
        if len(xs) and len(ys):
            XX, YY = np.meshgrid(xs, ys)
            new[np.ix_(ys, xs)] += flux * np.exp(-((XX - x) ** 2 + (YY - y) ** 2) / (2 * sigma ** 2)) / (2 * np.pi * sigma ** 2)
        out.append(new)
    return out


def flux_unit(frames, p0, v, dts):
    """Median over the frames of the single-frame matched-filter flux error 1/sqrt(den) at the track position."""
    errs = []
    for f, dt in zip(frames, dts):
        x, y = track(f, p0, v, dt)
        _, den = weights(f)
        xi, yi = int(round(x)), int(round(y))
        if 0 <= xi < den.shape[1] and 0 <= yi < den.shape[0] and den[yi, xi] > 0:
            errs.append(1.0 / np.sqrt(den[yi, xi]))
    return float(np.median(errs)) if len(errs) == len(frames) else None


def track_usable(frames, p0, v, dts, margin=3):
    """True when the whole track stays inside every frame and on pixels that carry weight."""
    for f, dt in zip(frames, dts):
        x, y = track(f, p0, v, dt)
        ny, nx = f.shape
        if not (margin <= x <= nx - 1 - margin and margin <= y <= ny - 1 - margin):
            return False
        xi, yi = int(round(x)), int(round(y))
        if f.invalid[yi, xi]:
            return False
    return True


def recovered(best, truth_p0, truth_v, dts, tol=TOL_PX, threshold=DETECT_SNR):
    """A search recovers the mover when its best S/N passes the threshold and its track matches the true one."""
    snr, x, y, vx, vy = best
    if not np.isfinite(snr) or snr < threshold:
        return False
    for t in (min(dts), max(dts)):
        a = np.array([x + vx * t, y + vy * t])
        b = np.asarray(truth_p0, float) + np.asarray(truth_v, float) * t
        if np.hypot(*(a - b)) > tol:
            return False
    return True


# Displacement in pixels for a rate in pixels per day over a number of days.
def displacement_px(rate_px_day, baseline_days):
    return rate_px_day * baseline_days

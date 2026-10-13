"""Decide whether two SPHEREx epochs can be compared, and compare them if so.

Pipeline stage: VERIFY and CHALLENGE (compatibility gate, then differential photometry).
Inputs : two quality.Epoch objects of the same target.
Outputs: a Verdict (compatible or refused, with reasons) and, when compatible,
         aperture photometry with propagated variance and a detection verdict.
         Photometry here is experimental and its flux errors are not calibrated.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from reproject import reproject_interp

from hipparchus.quality import APERTURE_PX, Epoch

# Two exposures are only comparable if the target was seen at (nearly) the same
# wavelength. Because of the linear variable filters, the same star lands on a
# different part of the detector in each visit, and so at a different
# wavelength. A brightness "change" between 1.2 and 1.4 microns is just the
# star's spectrum, not variability. We allow a shift of at most half of one
# spectral channel's width.
MAX_DLAMBDA_FRACTION = 0.5

# Exposures closer than this in time come from the same visit. They are still
# useful, but as a null test: any "change" there measures our own noise.
SAME_VISIT_DAYS = 0.5

# A difference counts as real only above this significance. 5 sigma keeps the
# expected number of false alarms tiny even when we test many pairs.
DETECTION_SIGMA = 5.0

# Annulus (pixels) used to measure the local sky level around the target.
SKY_INNER, SKY_OUTER = 4.0, 7.0


@dataclass
class Verdict:
    comparable: bool
    kind: str                  # "comparison", "null_test" or "refused"
    reasons: list[str] = field(default_factory=list)
    codes: list[str] = field(default_factory=list)   # one stable code per reason, for counting


def compatibility(a: Epoch, b: Epoch) -> Verdict:
    """Check, before touching any pixels, whether a and b may be compared."""
    reasons, codes = [], []
    for e in (a, b):
        for i in e.issues:
            if i.severity == "reject":
                reasons.append(f"{e.obs_id}: {i.message}")
                codes.append(i.code)
    if a.detector != b.detector:
        reasons.append(f"Different detectors (D{a.detector} vs D{b.detector}) see different wavelength ranges.")
        codes.append("different_detector")
    dlam = abs(a.wavelength_um - b.wavelength_um)
    limit = MAX_DLAMBDA_FRACTION * min(a.bandwidth_um, b.bandwidth_um)
    if dlam > limit:
        reasons.append(
            f"The target was observed at {a.wavelength_um:.3f} um and {b.wavelength_um:.3f} um. "
            f"The shift of {dlam:.3f} um is larger than the {limit:.3f} um allowed, so a change in "
            f"brightness could just be the spectrum.")
        codes.append("wavelength_mismatch")
    if reasons:
        return Verdict(False, "refused", reasons, codes)
    if abs(b.mjd - a.mjd) < SAME_VISIT_DAYS:
        return Verdict(True, "null_test", ["Both exposures come from the same visit, so this pair tests our noise level."], ["same_visit"])
    return Verdict(True, "comparison", [], [])


# With fewer clean sky pixels than this we don't trust the local sky level.
MIN_SKY_PIX = 8


def _rings(shape, x, y, r_ap=APERTURE_PX, r_in=SKY_INNER, r_out=SKY_OUTER):
    ny, nx = shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    d2 = (xx - x) ** 2 + (yy - y) ** 2
    ap = d2 <= r_ap ** 2
    sky = (d2 >= r_in ** 2) & (d2 <= r_out ** 2)
    return ap, sky


def photometry(img, var, bad, x, y, r_ap=APERTURE_PX, r_in=SKY_INNER, r_out=SKY_OUTER) -> dict:
    """Aperture sum minus the local sky, with its 1-sigma uncertainty.

    Values are in MJy/sr summed over aperture pixels. That is enough to compare two
    epochs of the same detector and wavelength; converting to an absolute flux
    density would also need the pixel solid angle, which cancels in a ratio.
    """
    ap, sky = _rings(img.shape, x, y, r_ap, r_in, r_out)
    sky_ok = sky & ~bad & np.isfinite(img)
    n_sky = int(sky_ok.sum())
    # Pixels in the aperture that are flagged, missing, or (after reprojection)
    # touched by a flagged pixel of the other epoch. Summing them would put bad
    # data into the flux without anyone knowing, so we make the flux NaN and
    # refuse the comparison instead.
    n_bad = int((ap & (bad | ~np.isfinite(img) | ~np.isfinite(var))).sum())
    n = int(ap.sum())
    if n_sky < MIN_SKY_PIX or n_bad:
        # Our earlier versions used a sky of 0 here, which silently biases the
        # flux. None of the three demonstration targets ever reaches this branch.
        return {"flux": float("nan"), "flux_err": float("nan"), "sky": float("nan"), "n_pix": n,
                "n_sky": n_sky, "n_bad": n_bad}
    # We take the median so stars that fall inside the annulus don't pull the sky up.
    bkg = float(np.median(img[sky_ok]))
    flux = float(np.sum(img[ap] - bkg))
    # Uncertainty: pixel variances in the aperture, plus the error of the sky
    # level estimate, which is subtracted from every one of the n pixels.
    sky_err2 = float(np.var(img[sky_ok]) / n_sky)
    err = float(np.sqrt(np.sum(var[ap]) + n ** 2 * sky_err2))
    return {"flux": flux, "flux_err": err, "sky": bkg, "n_pix": n, "n_sky": n_sky, "n_bad": n_bad}


def centroid(img, bad, x0, y0, half=3) -> tuple[float, float]:
    """Light-weighted centre of the star within a small box around (x0, y0)."""
    ny, nx = img.shape
    xs, ys = int(round(x0)), int(round(y0))
    y1, y2 = max(ys - half, 0), min(ys + half + 1, ny)
    x1, x2 = max(xs - half, 0), min(xs + half + 1, nx)
    box = img[y1:y2, x1:x2].copy()
    box[bad[y1:y2, x1:x2]] = np.nan
    # We use only the light above the box median, so the sky does not pull the
    # centre towards the middle of the box.
    w = np.clip(box - np.nanmedian(box), 0, None)
    w[~np.isfinite(w)] = 0
    if w.sum() <= 0:
        return float("nan"), float("nan")
    yy, xx = np.mgrid[y1:y2, x1:x2]
    return float((w * xx).sum() / w.sum()), float((w * yy).sum() / w.sum())


def control_star(img, bad, x, y, min_sep=APERTURE_PX + SKY_OUTER, edge=APERTURE_PX + 1):
    """Brightest clean pixel away from the target, used as a constancy check.

    If the target "changes" but a neighbouring star in the same two images does
    not, the change is unlikely to come from calibration or the method itself.
    Returns pixel (x, y) or None when no suitable star is in the cutout.
    """
    ny, nx = img.shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    ok = (~bad & np.isfinite(img)
          # Far enough that the target's light does not fall in the control
          # star's sky annulus. Near the cutout edge part of the annulus is
          # missing; photometry() then uses the sky pixels that remain.
          & ((xx - x) ** 2 + (yy - y) ** 2 >= min_sep ** 2)
          & (xx >= edge) & (xx <= nx - 1 - edge) & (yy >= edge) & (yy <= ny - 1 - edge))
    # We want the peak of a star (brighter than its 8 neighbours), not the
    # wing of a star whose centre lies outside the cutout.
    from scipy.ndimage import maximum_filter
    filled = np.where(np.isfinite(img), img, -np.inf)
    ok &= filled == maximum_filter(filled, size=3, mode="constant", cval=-np.inf)
    if not ok.any():
        return None
    cand = np.where(ok, img, -np.inf)
    j = int(np.argmax(cand))
    return float(xx.flat[j]), float(yy.flat[j])


def bilinear_var_factor(wcs_out, wcs_in, shape) -> np.ndarray:
    """Per-pixel factor sum(w_i**2) of the bilinear weights used by reproject.

    Reprojecting the variance map with the image's own weights gives
    sum(w_i * var_i), but the variance of an interpolated pixel is
    sum(w_i**2 * var_i): between 1/4 and 1 of that. Aperture sums do not need
    this (each input pixel's weights add up to about 1 over the aperture,
    checked in robustness.reprojection_noise_mc), but single-pixel
    significances do, or the significance map is too timid.
    """
    ny, nx = shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    bx, by = wcs_in.world_to_pixel_values(*wcs_out.pixel_to_world_values(xx, yy))
    fx, fy = bx - np.floor(bx), by - np.floor(by)
    return ((1 - fx) ** 2 + fx ** 2) * ((1 - fy) ** 2 + fy ** 2)


def reproject_epoch(b: Epoch, a: Epoch):
    """Epoch b's image, footprint, variance and bad-pixel map on a's grid, as (image, footprint, variance, bad).

    The three arrays share one pixel-to-pixel mapping, and that mapping through astropy's WCS is most of the
    cost, so we stack them and reproject once. The result is bit-identical to three separate reproject_interp
    calls (tests/test_compare.py checks this on real pairs); the footprint is the image's, as before.
    """
    cube = np.stack([b.image, b.variance, b.bad.astype(float)])
    out, fp = reproject_interp((cube, b.wcs), a.wcs, shape_out=(3,) + a.image.shape)
    return out[0], fp[0], out[1], out[2]


def compare(a: Epoch, b: Epoch, verdict: Verdict | None = None) -> dict:
    """Full comparison of epoch b against epoch a, on a's pixel grid.

    `verdict` is compatibility(a, b) when the caller has already computed it (the pair loop of pipeline.analyze does, to count refusals
    before any pixel work); it is never a different rule, only the same answer without asking twice. Cheap checks always run first:
    a refused pair costs no reprojection.
    """
    verdict = verdict or compatibility(a, b)
    out = {
        "a": a.obs_id, "b": b.obs_id,
        "dt_days": b.mjd - a.mjd,
        "lambda_a_um": a.wavelength_um, "lambda_b_um": b.wavelength_um,
        "verdict": asdict(verdict),
    }
    if not verdict.comparable:
        return out

    # We put b on a's pixel grid. The two visits have different pointings and
    # rotations, so subtracting raw arrays would compare different sky.
    # Interpolating the variance the same way is an approximation (it slightly
    # smooths the noise), which we accept for a quick-look difference.
    b_img, footprint, b_var, b_bad = reproject_epoch(b, a)
    bad = a.bad | (b_bad > 0) | (footprint == 0) | ~np.isfinite(b_img)

    pa = photometry(a.image, a.variance, a.bad, a.x, a.y)
    pb = photometry(b_img, b_var, bad, a.x, a.y)
    if not (np.isfinite(pa["flux"]) and np.isfinite(pb["flux"])):
        # We refuse rather than report a number built on bad pixels or no sky.
        out["verdict"] = asdict(Verdict(False, "refused",
            ["After aligning the two images, the aperture has flagged/missing pixels or too little clean sky."],
            ["aperture_invalid"]))
        out.update({"flux_a": pa, "flux_b": pb})
        return out
    dflux = pb["flux"] - pa["flux"]
    dflux_err = float(np.hypot(pa["flux_err"], pb["flux_err"]))
    sig = dflux / dflux_err if dflux_err > 0 else float("nan")

    # Constancy check on another star in the same two images. Its own
    # significance should be small; if it is large too, the "change" is more
    # likely a calibration difference between the epochs than real variability.
    ctrl = None
    pos = control_star(a.image, bad, a.x, a.y)
    if pos is not None:
        ca_ = photometry(a.image, a.variance, a.bad, *pos)
        cb_ = photometry(b_img, b_var, bad, *pos)
        e = float(np.hypot(ca_["flux_err"], cb_["flux_err"]))
        # Only meaningful if the control star is clearly detected in epoch a
        # (a NaN flux, from bad pixels or no sky, fails this test).
        if ca_["flux"] > 10 * ca_["flux_err"] and np.isfinite(cb_["flux"]):
            ctrl = {"x": pos[0], "y": pos[1], "flux_a": ca_["flux"], "flux_b": cb_["flux"],
                    "ratio": cb_["flux"] / ca_["flux"], "significance": (cb_["flux"] - ca_["flux"]) / e if e > 0 else None}

    # Where is the star in each epoch? The shift between the two centroids,
    # turned into arcseconds on the sky, is a direct measurement of motion.
    ca = centroid(a.image, a.bad, a.x, a.y)
    cb = centroid(b_img, bad, a.x, a.y)
    wa = a.wcs.pixel_to_world_values(*ca)
    wb = a.wcs.pixel_to_world_values(*cb)
    dra = (float(wb[0]) - float(wa[0])) * np.cos(np.radians(float(wa[1]))) * 3600
    ddec = (float(wb[1]) - float(wa[1])) * 3600

    # Significance map: the difference divided by its own noise, pixel by pixel.
    diff = (b_img - pb["sky"]) - (a.image - pa["sky"])
    # b's variance per pixel is corrected for the interpolation (see above).
    z = diff / np.sqrt(a.variance + b_var * bilinear_var_factor(a.wcs, b.wcs, a.image.shape))
    z[bad] = np.nan

    out.update({
        "flux_a": pa, "flux_b": pb,
        "delta_flux": dflux, "delta_flux_err": dflux_err, "significance": sig,
        "changed": bool(abs(sig) >= DETECTION_SIGMA),
        "flux_ratio": pb["flux"] / pa["flux"] if pa["flux"] > 0 else None,
        "control_star": ctrl,
        "centroid_shift_arcsec": {"dra": dra, "ddec": ddec, "total": float(np.hypot(dra, ddec))},
        "max_abs_z": float(np.nanmax(np.abs(z))) if np.isfinite(z).any() else None,
        # We keep these in memory for the images and the validation checks; never serialised.
        "_arrays": {"a": a.image, "b": b_img, "diff": diff, "z": z,
                    "a_var": a.variance, "b_var": b_var, "a_bad": a.bad, "bad": bad},
    })
    return out


def native_photometry(a: Epoch, b: Epoch) -> dict:
    """EXPERIMENTAL: measure each epoch on its own native pixel grid.

    compare() interpolates b onto a's grid before the aperture sum. Bilinear
    interpolation spreads a point source, so a 2-pixel aperture on the
    interpolated image collects about 1% less flux than on native pixels. That
    biases b/a low by the same amount whichever epoch is called b. Here we map
    a's target position into b's pixels through the two WCSs and run the same
    aperture photometry on b's native image, so neither epoch is resampled and
    no interpolation correction to the variance is needed. The published rule
    and benchmark still use compare(); this is a secondary method only.
    """
    verdict = compatibility(a, b)
    out = {"a": a.obs_id, "b": b.obs_id, "verdict": asdict(verdict)}
    if not verdict.comparable:
        return out
    # We map the target through the sky, not through pixel offsets, because the visits are rotated.
    bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(a.x, a.y)))
    pa = photometry(a.image, a.variance, a.bad, a.x, a.y)
    pb = photometry(b.image, b.variance, b.bad, bx, by)
    out.update({"flux_a": pa, "flux_b": pb, "b_position": [bx, by]})
    if not (np.isfinite(pa["flux"]) and np.isfinite(pb["flux"])):
        out["verdict"] = asdict(Verdict(False, "refused", ["The aperture has flagged/missing pixels or too little clean sky."],
                                        ["aperture_invalid"]))
        return out
    dflux = pb["flux"] - pa["flux"]
    err = float(np.hypot(pa["flux_err"], pb["flux_err"]))
    out.update({"delta_flux": dflux, "delta_flux_err": err,
                "significance": dflux / err if err > 0 else float("nan"),
                "flux_ratio": pb["flux"] / pa["flux"] if pa["flux"] > 0 else None})
    return out


# ---------------------------------------------------------------------------
# EXPERIMENTAL native-grid photometry, version 2 (centroiding, exact aperture
# overlap, clipped sky with neighbour masking). Nothing above this line uses
# these functions; the published numbers still come from compare().
# ---------------------------------------------------------------------------

# Sub-pixel samples per pixel side for the aperture overlap. Each pixel is cut
# into N x N cells and a cell counts if its centre is inside the circle. The
# area of the whole aperture is then within 0.2% of pi r^2 for r = 2 px
# (checked in tests/test_native_v2.py); the error of a single edge pixel's
# fractional weight is at most about 1/N.
APERTURE_SUBSAMPLE = 20
# Neighbours: pixels above this many robust sigmas of the sky are "detected".
NEIGHBOUR_SIGMA = 5.0
# A detected cluster whose peak is farther than this from the target is a neighbour.
NEIGHBOUR_MIN_SEP_PX = 3.0
# Half-size of the box used to fit the target position, and the largest shift we accept.
CENTROID_HALF = 3
CENTROID_MAX_SHIFT_PX = 1.5
# Width of the Gaussian used for the position fit. With sigma free and a lower
# bound of 0.4 px, every fit on the stable stars ran into the bound, because the
# core is narrower: a free fit gives 0.36-0.39 px, and the same pixel-integrated
# Gaussian fitted to the file ePSF gives 0.35-0.49 px depending on pixel phase.
# 0.5 px was fixed after that run (one disclosed post hoc change). It is wider
# than the core; 0.37 and 0.7 px give the same verdict on every star.
PSF_SIGMA_PX = 0.5
SKY_CLIP_SIGMA = 3.0
SKY_CLIP_ITER = 5


def aperture_weights(shape, x, y, r=APERTURE_PX, n_sub=APERTURE_SUBSAMPLE) -> np.ndarray:
    """Fraction of every pixel that lies inside the circle of radius r at (x, y).

    Pixel i covers [i - 0.5, i + 0.5]. We only evaluate the bounding box of the
    circle, then place the result in an array of zeros the size of the image.
    """
    ny, nx = shape
    w = np.zeros(shape)
    i0, i1 = max(int(np.floor(x - r - 0.5)), 0), min(int(np.ceil(x + r + 0.5)), nx - 1)
    j0, j1 = max(int(np.floor(y - r - 0.5)), 0), min(int(np.ceil(y + r + 0.5)), ny - 1)
    if i1 < i0 or j1 < j0:
        return w
    off = (np.arange(n_sub) + 0.5) / n_sub - 0.5          # cell centres inside a pixel
    xs = (np.arange(i0, i1 + 1)[:, None] + off[None, :])  # (mx, n_sub)
    ys = (np.arange(j0, j1 + 1)[:, None] + off[None, :])  # (my, n_sub)
    inside = ((ys[:, :, None, None] - y) ** 2 + (xs[None, None, :, :] - x) ** 2) <= r * r
    w[j0:j1 + 1, i0:i1 + 1] = inside.mean(axis=(1, 3))
    return w


def _clipped_sky(vals):
    """Median and robust sigma (1.4826 MAD) after iterative sigma clipping; also the kept mask."""
    keep = np.ones(vals.size, bool)
    for _ in range(SKY_CLIP_ITER):
        med = np.median(vals[keep])
        sd = 1.4826 * np.median(np.abs(vals[keep] - med))
        if not sd > 0:
            break
        new = np.abs(vals - med) <= SKY_CLIP_SIGMA * sd
        if new.sum() < 3 or (new == keep).all():
            break
        keep = new
    med = float(np.median(vals[keep]))
    sd = float(1.4826 * np.median(np.abs(vals[keep] - med)))
    return med, sd, keep


def neighbour_mask(img, bad, x, y, r_out=SKY_OUTER, k=NEIGHBOUR_SIGMA,
                   min_sep=NEIGHBOUR_MIN_SEP_PX, r_in=SKY_INNER):
    """Pixels belonging to detected neighbours of the target at (x, y).

    We estimate the sky level and its robust sigma from the clipped annulus,
    call every good pixel above sky + k sigma "detected", group detections into
    connected clusters, and call a cluster a neighbour when its peak is more
    than min_sep pixels from the target. The cluster that holds the target
    itself is never masked. Returns (mask of neighbour pixels, number of clusters).
    """
    from scipy.ndimage import label
    ny, nx = img.shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    d = np.hypot(xx - x, yy - y)
    good = ~bad & np.isfinite(img)
    ann = good & (d >= r_in) & (d <= r_out)
    if ann.sum() < MIN_SKY_PIX:
        return np.zeros(img.shape, bool), 0
    med, sd, _ = _clipped_sky(img[ann])
    if not sd > 0:
        return np.zeros(img.shape, bool), 0
    det = good & (d <= r_out + 2.0) & (img > med + k * sd)
    lab, n = label(det)          # 4-connected
    out = np.zeros(img.shape, bool)
    count = 0
    for i in range(1, n + 1):
        m = lab == i
        j = int(np.argmax(np.where(m, img, -np.inf)))
        if np.hypot(xx.flat[j] - x, yy.flat[j] - y) > min_sep:
            out |= m
            count += 1
    return out, count


def gaussian_centroid(img, var, bad, x0, y0, half=CENTROID_HALF, max_shift=CENTROID_MAX_SHIFT_PX,
                      sigma=PSF_SIGMA_PX) -> dict:
    """Fit a pixel-integrated 2D circular Gaussian in a (2 half + 1)^2 box around (x0, y0).

    Free parameters: total flux, x, y, constant background; the width is fixed
    at sigma (PSF_SIGMA_PX); weights 1/variance. The fit is rejected (ok False,
    position left at the start) when it does not converge, the flux is not
    positive, or the fitted position is more than max_shift pixels from the start.
    """
    from scipy.optimize import least_squares
    from scipy.special import erf
    ny, nx = img.shape
    xs, ys = int(round(x0)), int(round(y0))
    x1, x2, y1, y2 = max(xs - half, 0), min(xs + half + 1, nx), max(ys - half, 0), min(ys + half + 1, ny)
    sub = img[y1:y2, x1:x2]
    v = var[y1:y2, x1:x2]
    ok_pix = ~bad[y1:y2, x1:x2] & np.isfinite(sub) & np.isfinite(v) & (v > 0)
    fail = {"x": float(x0), "y": float(y0), "ok": False}
    if ok_pix.sum() < 0.6 * (2 * half + 1) ** 2:
        return {**fail, "reason": "too_few_pixels"}
    gx, gy = np.arange(x1, x2), np.arange(y1, y2)
    wgt = np.where(ok_pix, 1 / np.sqrt(np.where(ok_pix, v, 1.0)), 0.0)
    bkg0 = float(np.median(sub[ok_pix]))
    f0 = float(np.sum((sub - bkg0)[ok_pix]))
    if not f0 > 0:
        return {**fail, "reason": "no_flux"}

    def model(p):
        f, cx, cy, b = p
        t = 1 / (np.sqrt(2) * sigma)
        ix = 0.5 * (erf((gx + 0.5 - cx) * t) - erf((gx - 0.5 - cx) * t))
        iy = 0.5 * (erf((gy + 0.5 - cy) * t) - erf((gy - 0.5 - cy) * t))
        return b + f * iy[:, None] * ix[None, :]

    lo = [0.0, x0 - 2.0, y0 - 2.0, -np.inf]
    hi = [np.inf, x0 + 2.0, y0 + 2.0, np.inf]
    try:
        res = least_squares(lambda p: ((model(p) - sub) * wgt)[ok_pix], [f0, x0, y0, bkg0], bounds=(lo, hi))
    except Exception:
        return {**fail, "reason": "fit_error"}
    f, cx, cy, b = res.x
    if not res.success or not f > 0:
        return {**fail, "reason": "no_convergence"}
    if np.hypot(cx - x0, cy - y0) > max_shift:
        return {**fail, "reason": "shift_too_large"}
    return {"x": float(cx), "y": float(cy), "ok": True, "sigma_px": float(sigma), "fit_flux": float(f)}


def photometry_v2(img, var, bad, x, y, r_ap=APERTURE_PX, r_in=SKY_INNER, r_out=SKY_OUTER) -> dict:
    """Aperture photometry with fractional pixel weights and a clipped, neighbour-masked sky.

    flux = sum w_i (I_i - sky)
    err^2 = sum w_i^2 VAR_i + (sum w_i)^2 sigma_sky^2 / n_sky_eff

    sky is the median of the annulus pixels that survive 3-sigma clipping, with
    flagged pixels and detected neighbours (and their 1-pixel rim) removed.
    sigma_sky is 1.4826 times the median absolute deviation of the survivors,
    so a star in the annulus does not inflate it. The median of n Gaussian
    pixels has variance (pi/2) sigma^2 / n, so n_sky_eff = n_survivors * 2/pi.
    Pixels are treated as independent (true for native pixels, not for resampled ones).
    A neighbour that overlaps the aperture sets neighbour_in_aperture; the flux is
    still returned, flagged.
    """
    from scipy.ndimage import binary_dilation
    ny, nx = img.shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    d = np.hypot(xx - x, yy - y)
    w = aperture_weights(img.shape, x, y, r_ap)
    inap = w > 0
    n_bad = int((inap & (bad | ~np.isfinite(img) | ~np.isfinite(var))).sum())
    nb, n_nb = neighbour_mask(img, bad, x, y, r_out, r_in=r_in)
    sky_ok = (d >= r_in) & (d <= r_out) & ~bad & np.isfinite(img) & ~binary_dilation(nb, iterations=1)
    n_sky0 = int(sky_ok.sum())
    base = {"n_pix": int(inap.sum()), "n_bad": n_bad, "n_neighbours": n_nb, "n_neighbour_masked": int((nb & (d >= r_in) & (d <= r_out)).sum()),
            "neighbour_in_aperture": bool((nb & inap).any())}
    # We refuse an aperture that runs off the image instead of returning a truncated sum.
    full_area = np.pi * r_ap ** 2
    if n_sky0 < MIN_SKY_PIX or n_bad or w.sum() < 0.99 * full_area:
        return {"flux": float("nan"), "flux_err": float("nan"), "sky": float("nan"), "n_sky": n_sky0, **base}
    sky, sd, keep = _clipped_sky(img[sky_ok])
    n_sky = int(keep.sum())
    n_eff = n_sky * 2 / np.pi
    flux = float(np.sum(w[inap] * (img[inap] - sky)))
    err = float(np.sqrt(np.sum(w[inap] ** 2 * var[inap]) + w.sum() ** 2 * sd ** 2 / n_eff))
    return {"flux": flux, "flux_err": err, "sky": sky, "sky_sigma": sd, "n_sky": n_sky, "area": float(w.sum()), **base}


def native_photometry_v2(a: Epoch, b: Epoch) -> dict:
    """EXPERIMENTAL v2: native grids, Gaussian centroid per epoch, exact aperture overlap.

    As in native_photometry() we map a's target through the sky into b's pixels
    to get the starting position; unlike it we then fit the target position on
    each native image and centre the aperture there. If a fit fails, that epoch
    falls back to its WCS position and the output says so ("centroid_ok" False).
    """
    verdict = compatibility(a, b)
    out = {"a": a.obs_id, "b": b.obs_id, "verdict": asdict(verdict)}
    if not verdict.comparable:
        return out
    bx0, by0 = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(a.x, a.y)))
    ca = gaussian_centroid(a.image, a.variance, a.bad, a.x, a.y)
    cb = gaussian_centroid(b.image, b.variance, b.bad, bx0, by0)
    pa = photometry_v2(a.image, a.variance, a.bad, ca["x"], ca["y"])
    pb = photometry_v2(b.image, b.variance, b.bad, cb["x"], cb["y"])
    out.update({"flux_a": pa, "flux_b": pb, "centroid_a": ca, "centroid_b": cb,
                "centroid_fallback": not (ca["ok"] and cb["ok"]),
                "neighbour_flag": bool(pa["neighbour_in_aperture"] or pb["neighbour_in_aperture"]),
                "b_position": [cb["x"], cb["y"]]})
    if not (np.isfinite(pa["flux"]) and np.isfinite(pb["flux"])):
        out["verdict"] = asdict(Verdict(False, "refused", ["The aperture has flagged/missing pixels or too little clean sky."],
                                        ["aperture_invalid"]))
        return out
    dflux = pb["flux"] - pa["flux"]
    err = float(np.hypot(pa["flux_err"], pb["flux_err"]))
    out.update({"delta_flux": dflux, "delta_flux_err": err,
                "significance": dflux / err if err > 0 else float("nan"),
                "flux_ratio": pb["flux"] / pa["flux"] if pa["flux"] > 0 else None})
    return out

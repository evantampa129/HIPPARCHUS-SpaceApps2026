"""EXPERIMENTAL, SYNTHETIC: a small injection-recovery framework for single native SPHEREx epochs.

Everything this module creates is SYNTHETIC. It adds artificial sources to REAL cutouts and measures them back with the
repository's own code. Nothing here is an observational result and no number from it is a detection probability for a
real source: the host noise is real, the sources are not.

The path is the one of the blind-discovery prototype, applied to one native image at a time (no reprojection, so no
interpolation noise and no second epoch):

    inject  ->  discovery.detect_sources (with and without the variance map)
            ->  compare.photometry (production aperture) at the true and at the detected position
            ->  compare.photometry_v2 and psf_photometry.fit (experimental, only where they run)

What we reuse and do not rewrite: validation.epsf_unit_stamp / gaussian_star / add_shot_noise / cluster_bootstrap /
estimate_shot_scale (the ePSF stamp, the shot-noise convention and the cluster bootstrap of the earlier injection
studies), discovery.detect_sources, compare.photometry / photometry_v2 / gaussian_centroid / aperture_weights and
psf_photometry.load_epsf / fit. The expected-S/N convention is the one of validation.matched_snr_injection (aperture
flux divided by the error the pipeline will report after the source's own variance has been added), written here for a
single image because that function is built around a pair.

What the framework cannot say (also repeated in the M1 injection-recovery notes):
  * The ePSF we inject is the ePSF the forced fit then uses, so the ePSF fit has no model mismatch here ("inverse
    crime"); its bias and error ratio are best cases. A Gaussian profile can be injected to see a mismatch.
  * Injections in one epoch share that epoch's noise, so they are not independent; Clopper-Pearson intervals treat
    them as independent and are therefore too narrow. We also give a bootstrap over host epochs.
  * The sources get Gaussian shot noise with variance k * signal (k fitted from the file's own VARIANCE plane), not Poisson.
  * Real faint sources below our masking threshold may sit under an injection; they add to the noise like any real structure.

Stage: Challenge.
Inputs: real native cutouts plus synthetic source parameters.
Outputs: recovery tables per injected source (SYNTHETIC).
"""

from __future__ import annotations

import math

import numpy as np
from scipy import stats
from scipy.spatial import cKDTree

from hipparchus import discovery as D
from hipparchus import psf_photometry as P
from hipparchus import validation as V
from hipparchus.compare import (
    _rings,
    aperture_weights,
    gaussian_centroid,
    photometry,
    photometry_v2,
)
from hipparchus.quality import APERTURE_PX

PIXEL_ARCSEC = V.PIXEL_ARCSEC
# Expected aperture S/N levels of the injections (the "bins" of every table).
LEVELS = (3, 4, 5, 6, 8, 10, 15, 20, 30)
# A detection counts as the injected source if its centroid is this close (same radius as discovery.match_detections).
MATCH_PX = 1.5
# Injected sources of one image must be this far apart: aperture 2 + sky annulus 7 + ePSF half-width ~3.3 < 12.
MIN_SEP_PX = 12.0
# Real detections (found at a low threshold) are kept at least this far from every injection.
SOURCE_CLEAR_PX = 6.0


# ---------------------------------------------------------------------------------------------- statistics

def clopper_pearson(k: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    """Exact binomial interval for k successes out of n (the injections are the unit, NOT independent across one epoch)."""
    if n <= 0:
        return float("nan"), float("nan")
    a = (1.0 - conf) / 2.0
    lo = 0.0 if k == 0 else float(stats.beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1.0 - a, k + 1, n - k))
    return lo, hi


def robust(values) -> dict:
    """Median and 1.4826 * MAD of the finite values (the scatter that one bad value cannot inflate)."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return {"n": 0, "median": None, "scatter": None}
    med = float(np.median(v))
    return {"n": int(v.size), "median": med, "scatter": float(1.4826 * np.median(np.abs(v - med)))}


def auc(a, b) -> float:
    """P(a > b) + 0.5 P(a = b): the area under the ROC curve of a score that should be larger for a than for b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if a.size == 0 or b.size == 0:
        return float("nan")
    u = stats.mannwhitneyu(a, b, alternative="two-sided").statistic
    return float(u / (a.size * b.size))


# ---------------------------------------------------------------------------------------------- positions

def real_source_catalog(image, bad, variance, nsigma: float = 3.0) -> np.ndarray:
    """(x, y) of everything the production detector finds at a LOW threshold, with and without the variance map.

    We want injections away from real sources, so we mask generously: 3 sigma instead of 5, edge 0 so that sources
    near the border are also known. Returns an (n, 2) array (possibly empty).
    """
    # We detect at a low threshold with and without the variance map so that faint real sources are also kept away from injections.
    found = (D.detect_sources(image, bad, nsigma=nsigma, edge=0, variance=variance)
             + D.detect_sources(image, bad, nsigma=nsigma, edge=0))
    return np.array([[s["x"], s["y"]] for s in found], float).reshape(-1, 2)


# KD-tree of the points, or None when there are none.
def _tree(xy):
    xy = np.asarray(xy, float).reshape(-1, 2)
    return cKDTree(xy) if len(xy) else None


def draw_positions(rng, shape, bad, real_xy, k: int, *, edge: float = D.EDGE_PX, source_clear_px: float = SOURCE_CLEAR_PX,
                   min_sep: float = MIN_SEP_PX, bad_clear_px: float = APERTURE_PX + 1.0, bad_range=None,
                   max_tries: int = 4000) -> list[tuple[float, float]]:
    """Up to k continuous positions, uniform in the usable area, by rejection sampling.

    A position is accepted when (i) it is at least `edge` from the border (the sky annulus must fit), (ii) it is at
    least `source_clear_px` from every real detection, (iii) it is at least `min_sep` from the positions already drawn,
    and (iv) about flagged pixels: with bad_range None no flagged pixel lies within bad_clear_px (the aperture and a
    1 px rim are clean, as in validation._clean); with bad_range = (lo, hi) the NEAREST flagged pixel is at a distance
    in (lo, hi]. We may return fewer than k when the image has no room; we never relax a rule to fill the quota.
    """
    ny, nx = shape
    by, bx = np.nonzero(bad)
    t_bad, t_src = _tree(np.c_[bx, by]), _tree(real_xy)
    out: list[tuple[float, float]] = []
    for _ in range(max_tries):
        if len(out) >= k:
            break
        # We draw a candidate uniformly and keep it only if every clearance rule holds; we never relax a rule to fill the quota.
        x, y = float(rng.uniform(edge, nx - 1 - edge)), float(rng.uniform(edge, ny - 1 - edge))
        d_bad = float(t_bad.query([x, y])[0]) if t_bad is not None else math.inf
        if bad_range is None:
            if d_bad <= bad_clear_px:
                continue
        elif not (bad_range[0] < d_bad <= bad_range[1]):
            continue
        if t_src is not None and t_src.query([x, y])[0] < source_clear_px:
            continue
        if any(math.hypot(x - ox, y - oy) < min_sep for ox, oy in out):
            continue
        out.append((x, y))
    return out


# ---------------------------------------------------------------------------------------------- injection

def unit_stamp(profile: str, shape, x: float, y: float, epsf: dict | None = None, fwhm_px: float = 1.5) -> np.ndarray:
    """A source of unit total flux on the native grid: 'epsf' (the exposure's own ePSF) or 'gaussian' (stated FWHM)."""
    if profile == "epsf":
        if epsf is None:
            raise ValueError("profile 'epsf' needs an ePSF dict from psf_photometry.load_epsf")
        return V.epsf_unit_stamp(epsf["psf"], epsf["ovs"], shape, x, y)
    if profile == "gaussian":
        g = V.gaussian_star(shape, x, y, fwhm_px, 1.0)
        # A Gaussian sampled at pixel centres sums to 1 only approximately (about 1% at this width); we make it exact.
        return g / g.sum()
    raise ValueError(f"unknown profile {profile!r}")


def inject_psf(image, variance, bad, x, y, unit, snr: float, shot_k: float, rng, n_iter: int = 3,
               bad_for_scaling=None) -> dict | None:
    """SYNTHETIC: add `unit` scaled to an expected aperture S/N of `snr`, with source shot noise. Inputs are not modified.

    The aperture flux is snr * err where err is the error the production photometry reports AFTER the source's own
    variance (shot_k * signal) has been added to the variance map. That error depends weakly on the flux, so we iterate
    (the same convention as validation.matched_snr_injection). Returns None when the aperture cannot be measured here.

    bad_for_scaling: flag map used ONLY to set the flux. We pass an empty map for sources placed next to flagged pixels,
    because production photometry refuses an aperture that holds a flagged pixel and we still want to inject there; the
    S/N label is then the S/N a clean aperture would have had. The measurements later use the real flags.
    """
    bad_s = bad if bad_for_scaling is None else bad_for_scaling
    ap = _rings(image.shape, x, y)[0]
    err = photometry(image, variance, bad_s, x, y)["flux_err"]
    if not np.isfinite(err):
        return None
    # We iterate because the reported error grows with the source's own shot variance, which depends on the flux we set.
    ap_sum = float(unit[ap].sum())
    for _ in range(n_iter if shot_k > 0 else 0):
        sig = unit * (snr * err / ap_sum)
        err = photometry(image + sig, variance + shot_k * np.clip(sig, 0.0, None), bad_s, x, y)["flux_err"]
    a_ap = snr * err
    signal = unit * (a_ap / ap_sum)
    # We add the source's shot noise to the image and the same variance to the variance map, so the reported error stays consistent.
    noise, var_add = V.add_shot_noise(signal, shot_k, rng) if shot_k > 0 else (0.0, 0.0)
    img, var = image + signal + noise, variance + var_add
    err_final = photometry(img, var, bad_s, x, y)["flux_err"]
    return {"image": img, "variance": var, "signal": signal, "aperture_flux": float(a_ap),
            "total_flux": float(signal.sum()), "err_baseline": float(photometry(image, variance, bad_s, x, y)["flux_err"]),
            "err_final": float(err_final), "snr_achieved": float(a_ap / err_final)}


def inject_spike(image, variance, bad, x, y, snr: float, var_factor: float | None = None) -> dict | None:
    """SYNTHETIC single-pixel artifact: all the flux in ONE pixel, no PSF neighbours, no shot noise.

    The position is rounded to the pixel centre. The flux is set so that the production aperture S/N equals snr, the
    same label as a PSF injection; the pixel S/N is much larger (reported).

    var_factor None: the variance map is left untouched (the "clean-variance" spike: the pipeline's variance knows nothing
    about the hit). var_factor f: the pixel's variance is first set to f times the median variance of its 5x5 block, the
    variance signature that candidate 1 (hc-6f2e8ca680bf) has in the real data (about 200x). Candidate 1 is NOT the
    clean-variance spike: see the revision log of the M1 injection-recovery notes. The S/N label then uses the
    modified variance, as production would report it.
    """
    px, py = int(round(x)), int(round(y))
    if not (0 <= px < image.shape[1] and 0 <= py < image.shape[0]):
        return None
    var = variance.copy()
    if var_factor is not None:
        var[py, px] = var_factor * float(np.median(var[max(py - 2, 0):py + 3, max(px - 2, 0):px + 3]))
    err = photometry(image, var, bad, px, py)["flux_err"]
    if not np.isfinite(err):
        return None
    amp = float(snr * err)
    img = image.copy()
    img[py, px] += amp
    signal = np.zeros(image.shape)
    signal[py, px] = amp
    return {"image": img, "variance": var, "signal": signal, "aperture_flux": amp, "total_flux": amp,
            "err_baseline": float(err), "err_final": float(err), "snr_achieved": amp / float(err),
            "pixel_snr": amp / float(np.sqrt(var[py, px])), "x": float(px), "y": float(py)}


# ---------------------------------------------------------------------------------------------- measurement

def detect_pair(image, bad, variance, nsigma: float = 5.0) -> dict:
    """The production detector run both ways: with the variance map and without it."""
    return {"var": D.detect_sources(image, bad, nsigma=nsigma, variance=variance),
            "novar": D.detect_sources(image, bad, nsigma=nsigma)}


def match_nearest(detections: list[dict], x: float, y: float, radius: float = MATCH_PX) -> dict | None:
    """The detection closest to (x, y) within radius, or None."""
    best, bd = None, radius
    for s in detections:
        d = math.hypot(s["x"] - x, s["y"] - y)
        if d <= bd:
            best, bd = s, d
    return best


def measure(image, variance, bad, x: float, y: float, epsf: dict | None, free_position: bool = True) -> dict:
    """Every photometric measurement we have for a source at (x, y): production aperture, photometry_v2, ePSF forced fit.

    The ePSF is fitted with normalise_native=True so the amplitude is the total flux independent of the sub-pixel phase
    (the default of psf_photometry.fit leaves a phase-dependent 0.983-1.018 factor in; see its docstring). Failed
    measurements are recorded with their reason, never dropped.
    """
    p = photometry(image, variance, bad, x, y)
    out = {"ap": {"flux": p["flux"], "err": p["flux_err"], "n_bad": p["n_bad"]}}
    c = gaussian_centroid(image, variance, bad, x, y)
    v2 = photometry_v2(image, variance, bad, c["x"], c["y"])
    out["v2"] = {"flux": v2["flux"], "err": v2["flux_err"], "cx": c["x"], "cy": c["y"], "centroid_ok": bool(c["ok"]),
                 "neighbour_in_aperture": bool(v2["neighbour_in_aperture"]), "n_neighbours": v2["n_neighbours"]}
    if epsf is not None:
        # We record a numerical failure of a fit (singular normal matrix, e.g. on a spike or at a flagged core) as a refusal,
        # like every other failed measurement, instead of letting one row stop the run.
        try:
            f = P.fit(image, variance, bad, x, y, epsf, normalise_native=True)
        except np.linalg.LinAlgError:
            f = {"ok": False, "reason": "singular normal matrix", "warnings": []}
        e = {"ok": bool(f["ok"])}
        if f["ok"]:
            e.update(flux=f["amp"], err=f["amp_err"], chi2_red=f["chi2_red"], warnings=len(f["warnings"]))
        else:
            e["reason"] = f["reason"]
        if free_position and f["ok"]:
            try:
                g = P.fit(image, variance, bad, x, y, epsf, fit_position=True, normalise_native=True)
            except np.linalg.LinAlgError:
                g = {"ok": False}
            if g["ok"]:
                e.update(fx=g["x"], fy=g["y"])
        out["epsf"] = e
    return out


def truths(signal, x: float, y: float) -> dict:
    """The injected flux each method should return, from the noise-free signal: whole-pixel aperture, fractional
    aperture (photometry_v2's weights) and total, all centred on the TRUE position."""
    ap = _rings(signal.shape, x, y)[0]
    w = aperture_weights(signal.shape, x, y)
    return {"ap": float(signal[ap].sum()), "v2": float((w * signal).sum()), "epsf": float(signal.sum())}


# Features of the detection matched to an injected position, or a not-detected marker.
def _feat(s: dict | None, x: float, y: float) -> dict:
    if s is None:
        return {"det": False}
    return {"det": True, "dx": s["x"] - x, "dy": s["y"] - y, "peak_snr": s["peak_snr"], "sharpness": s["sharpness"],
            "n_pix": s["n_pix"], "n_nb": s["n_neighbours_6px"]}


def error_decomposition(image, variance, bad, x: float, y: float) -> dict:
    """The two terms under the square root of compare.photometry's error, and the sky term with a robust variance.

    photometry() adds n_ap^2 * var(annulus pixels) / n_sky to the sum of the aperture variances. The annulus variance is
    the plain np.var, so a star or a hot pixel in the annulus inflates it; we record that term next to the same term
    with 1.4826 * MAD, to show how much of the formal error comes from the sky term.
    """
    ap, sky = _rings(image.shape, x, y)
    ok = sky & ~bad & np.isfinite(image)
    n_ok = int(ok.sum())
    if n_ok < 2:
        return {"var_term": float("nan"), "sky_term": float("nan"), "sky_term_robust": float("nan"), "n_ap": int(ap.sum())}
    n = int(ap.sum())
    v = image[ok]
    mad = 1.4826 * float(np.median(np.abs(v - np.median(v))))
    return {"var_term": float(variance[ap].sum()), "sky_term": float(n ** 2 * np.var(v) / n_ok),
            "sky_term_robust": float(n ** 2 * mad ** 2 / n_ok), "n_ap": n}


def matched_filter_snr(signal, variance, bad, x: float, y: float, half: int = P.FIT_HALF) -> float:
    """Total injected flux over the noise-only matched-filter error of a source of this shape, from the variance map.

    sigma = (sum P^2 / var)^(-1/2) over the clean pixels of the (2 half + 1)^2 box, P the signal scaled to unit total flux.
    No sky term, no background parameter, no source shot variance: it is the S/N the variance map alone gives to this
    profile, independent of the aperture error whose sky term is inflated by stars in the annulus (see error_decomposition).
    """
    total = float(signal.sum())
    ny, nx = signal.shape
    i0, i1, j0, j1 = max(int(round(y)) - half, 0), min(int(round(y)) + half + 1, ny), max(int(round(x)) - half, 0), min(int(round(x)) + half + 1, nx)
    p = signal[i0:i1, j0:j1] / total
    v, b = variance[i0:i1, j0:j1], bad[i0:i1, j0:j1]
    ok = ~b & np.isfinite(v) & (v > 0)
    return float(total * math.sqrt(np.sum(p[ok] ** 2 / v[ok])))


def free_sharpness(signal, x: float, y: float) -> float:
    """Sharpness (peak pixel over the sum of the positive pixels of its 3 x 3 box) of the NOISE-FREE injected signal."""
    py, px = np.unravel_index(int(np.argmax(signal)), signal.shape)
    box = np.clip(signal[max(py - 1, 0):py + 2, max(px - 1, 0):px + 2], 0.0, None)
    return float(signal[py, px] / box.sum())


def placement_fraction(shape, bad, real_xy, *, edge: float = D.EDGE_PX + 0.5, source_clear_px: float = SOURCE_CLEAR_PX,
                       bad_clear_px: float = APERTURE_PX + 1.0) -> dict:
    """Fraction of the usable pixel area on which an injection can be placed (the area we sample).

    Completeness measured at these sites is for the quietest part of the field: it is an upper bound for a source population
    spread over the whole area.
    """
    ny, nx = shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    use = (xx >= edge) & (xx <= nx - 1 - edge) & (yy >= edge) & (yy <= ny - 1 - edge)
    pts = np.c_[xx[use], yy[use]].astype(float)
    t_src = _tree(real_xy)
    t_bad = _tree(np.c_[np.nonzero(bad)[1], np.nonzero(bad)[0]])
    ok_src = np.ones(len(pts), bool) if t_src is None else t_src.query(pts)[0] >= source_clear_px
    ok_bad = np.ones(len(pts), bool) if t_bad is None else t_bad.query(pts)[0] > bad_clear_px
    return {"n_usable_px": int(use.sum()), "n_real_catalogue": len(real_xy), "fraction_source_rule": float(ok_src.mean()),
            "fraction_flag_rule": float(ok_bad.mean()), "fraction_both": float((ok_src & ok_bad).mean())}


def epsf_properties(epsf: dict, shape, centre=(29.0, 29.0), n_phase: int = 11) -> dict:
    """Noise-free properties of the ePSF stamp over sub-pixel phases: truncation, aperture fractions, sharpness."""
    cx, cy = centre
    yy, xx = np.indices(shape).astype(float)
    res = []
    for dx in np.linspace(-0.5, 0.5, n_phase):
        for dy in np.linspace(-0.5, 0.5, n_phase):
            x, y = cx + dx, cy + dy
            u = V.epsf_unit_stamp(epsf["psf"], epsf["ovs"], shape, x, y)
            ap, sky = _rings(shape, x, y)
            w = aperture_weights(shape, x, y)
            r2 = (xx - x) ** 2 + (yy - y) ** 2
            res.append((u[ap].sum(), (w * u).sum(), u[sky].sum(), u[r2 > 3.3 ** 2].sum(), free_sharpness(u, x, y), math.hypot(dx, dy)))
    a = np.array(res)
    q = lambda c: [float(a[:, c].min()), float(np.median(a[:, c])), float(a[:, c].max())]
    return {"table_shape": list(epsf["psf"].shape), "oversampling": int(epsf["ovs"]),
            "table_half_width_native_px": float(epsf["psf"].shape[0] / 2 / epsf["ovs"]),
            "aperture_fraction_whole_pixel_min_med_max": q(0), "aperture_fraction_fractional_min_med_max": q(1),
            "flux_fraction_in_sky_annulus_min_med_max": q(2), "flux_fraction_beyond_3.3px_min_med_max": q(3),
            "noise_free_sharpness_min_med_max": q(4),
            "noise_free_sharpness_pixel_centred": float(a[np.argmin(a[:, 5]), 4]),
            "noise_free_sharpness_pixel_corner": float(a[np.argmax(a[:, 5]), 4])}


def smoothed_sigma(image, bad, variance) -> float:
    """The detector's own noise scale: robust sigma of the smoothed, variance-normalised residual (see detect_sources)."""
    from scipy import ndimage
    good = np.isfinite(image) & ~bad & np.isfinite(variance) & (variance > 0)
    resid = D.background_residual(image, bad, 21)
    rn = np.where(good, resid / np.sqrt(np.where(good, variance, 1.0)), 0.0)
    return float(D._robust_sigma(ndimage.gaussian_filter(rn, 1.0)[good]))


def noise_null(variance, bad, rng, n_sim: int, nsigmas=(5.0, 4.0, 3.0, 2.5)) -> dict:
    """Detector on pure Gaussian noise with the host's variance map (flagged pixels as in the host).

    Returns per threshold the detections found in n_sim simulated images, with and without the variance map, and the
    ratio of the detector noise scale on the host image to the same scale on pure noise (set by the caller).
    """
    good = np.isfinite(variance) & (variance > 0)
    sd = np.sqrt(np.where(good, variance, np.nanmedian(variance[good])))
    out = {str(n): {"var": 0, "novar": 0} for n in nsigmas}
    scales = []
    for _ in range(n_sim):
        img = rng.normal(0.0, sd)
        scales.append(smoothed_sigma(img, bad, variance))
        for n in nsigmas:
            d = detect_pair(img, bad, variance, n)
            out[str(n)]["var"] += len(d["var"])
            out[str(n)]["novar"] += len(d["novar"])
    return {"n_sim": n_sim, "detections": out, "smoothed_sigma_mean": float(np.mean(scales))}


def run_kind(image, variance, bad, real_xy, epsf_at, shot_k: float, rng, *, kind: str, levels=LEVELS, k_per_image: int = 5,
             profile: str = "epsf", fwhm_px: float = 1.5, bad_range=None, nsigma: float = 5.0,
             var_factor: float | None = None) -> list[dict]:
    """One host epoch, one kind of injection, every level. Returns rows (all SYNTHETIC).

    kind: 'psf' (profile 'epsf' or 'gaussian'), 'spike' (one pixel) or 'psf_flag' (a PSF source with a flagged pixel at a
    distance in bad_range). At each level we draw fresh positions, inject them all in one copy of the image (they are
    MIN_SEP_PX apart, so they do not touch each other's apertures), run the detectors once on that image and measure
    every source. The un-injected image is measured at the same positions: that gives the host noise with no source
    ("null") against which the injected scatter is compared.
    """
    rows = []
    for lvl in levels:
        # Half a pixel inside the detector's own edge rule, so a position rounded to a pixel centre (spikes) is never dropped by it.
        pos = draw_positions(rng, image.shape, bad, real_xy, k_per_image, bad_range=bad_range, edge=D.EDGE_PX + 0.5)
        img, var, recs = image, variance, []
        for x, y in pos:
            epsf = epsf_at(x, y) if profile == "epsf" else None
            if kind == "spike":
                inj = inject_spike(img, var, bad, x, y, lvl, var_factor)
                if inj is not None:
                    x, y = inj["x"], inj["y"]
            else:
                if profile == "epsf" and epsf is None:
                    continue
                inj = inject_psf(img, var, bad, x, y, unit_stamp(profile, image.shape, x, y, epsf, fwhm_px), lvl, shot_k, rng,
                                 bad_for_scaling=np.zeros_like(bad) if kind == "psf_flag" else None)
            if inj is None:
                continue
            img, var = inj["image"], inj["variance"]
            recs.append((x, y, epsf, inj))
        dets = detect_pair(img, bad, var, nsigma)
        t_bad = _tree(np.c_[np.nonzero(bad)[1], np.nonzero(bad)[0]])
        t_src = _tree(real_xy)
        for x, y, epsf, inj in recs:
            m = measure(img, var, bad, x, y, epsf)
            m0 = measure(image, variance, bad, x, y, epsf, free_position=False)
            md = None
            dv = match_nearest(dets["var"], x, y)
            if dv is not None:
                md = photometry(img, var, bad, dv["x"], dv["y"])
            rows.append({
                "kind": kind, "profile": profile if kind != "spike" else "single_pixel", "level": lvl, "x": x, "y": y,
                "snr_achieved": inj["snr_achieved"], "aperture_flux": inj["aperture_flux"], "total_flux": inj["total_flux"],
                "pixel_snr": inj.get("pixel_snr"),
                "d_flag": float(t_bad.query([x, y])[0]) if t_bad is not None else math.inf,
                "det_var": _feat(dv, x, y), "det_novar": _feat(match_nearest(dets["novar"], x, y), x, y),
                "ap_at_detection": None if md is None else {"flux": md["flux"], "err": md["flux_err"]},
                "meas": m, "null": m0, "truth": truths(inj["signal"], x, y),
                # Extra fields (revision 2): what the label hides, and what the geometry was.
                "mf_snr_base": matched_filter_snr(inj["signal"], variance, bad, x, y),
                "decomposition": error_decomposition(img, var, bad, x, y),
                "phase_dist": math.hypot(x - round(x), y - round(y)), "sharp_free": free_sharpness(inj["signal"], x, y),
                "d_src": float(t_src.query([x, y])[0]) if t_src is not None else math.inf, "var_factor": var_factor})
    return rows


# ---------------------------------------------------------------------------------------------- summaries

def _z(rows, method, null=False):
    """(flux - truth) / formal error for one method; the null version uses the un-injected measurement (truth 0)."""
    out = []
    for r in rows:
        m = (r["null"] if null else r["meas"]).get(method)
        if not m or not m.get("err") or not np.isfinite(m.get("flux", np.nan)) or not m["err"] > 0:
            continue
        out.append((m["flux"] - (0.0 if null else r["truth"][method])) / m["err"])
    return out


def summarize_level(rows: list[dict], hosts: list | None = None, n_boot: int = 2000, seed: int = 0) -> dict:
    """Completeness (both detector variants), flux recovery, error ratio and astrometry of the rows of one (kind, level).

    `hosts` (one label per row) enables the bootstrap over host epochs; Clopper-Pearson treats injections as independent.
    """
    n = len(rows)
    out: dict = {"n_injected": n}
    if n == 0:
        return out
    out["snr_achieved_median"] = float(np.median([r["snr_achieved"] for r in rows]))
    for key in ("det_var", "det_novar"):
        det = np.array([r[key]["det"] for r in rows], float)
        k = int(det.sum())
        lo, hi = clopper_pearson(k, n)
        c = {"k": k, "n": n, "fraction": k / n, "clopper_pearson95_assuming_independence": [lo, hi]}
        if hosts is not None and len(set(hosts)) > 1:
            c["bootstrap95_over_host_epochs"] = V.cluster_bootstrap(det, hosts, n_boot, seed)
        out[f"completeness_{key[4:]}"] = c
    rec = [r for r in rows if r["det_var"]["det"]]
    if rec:
        rad = np.hypot([r["det_var"]["dx"] for r in rec], [r["det_var"]["dy"] for r in rec])
        out["astrometry_detector_px"] = {"n": len(rec), "median": float(np.median(rad)), "p68": float(np.percentile(rad, 68)),
                                         "p95": float(np.percentile(rad, 95)),
                                         "median_arcsec": float(np.median(rad) * PIXEL_ARCSEC)}
        out["detector_features"] = {k: robust([r["det_var"][k] for r in rec]) for k in ("peak_snr", "sharpness", "n_pix", "n_nb")}
    meth = {}
    for name in ("ap", "v2", "epsf"):
        ok = [r for r in rows if r["meas"].get(name, {}).get("flux") is not None and np.isfinite(r["meas"][name]["flux"])
              and r["truth"][name] > 0]
        d = {"n_valid": len(ok), "n_failed": n - len(ok) if name != "epsf" else sum(1 for r in rows if name in r["meas"]) - len(ok)}
        if ok:
            rel = [r["meas"][name]["flux"] / r["truth"][name] - 1.0 for r in ok]
            z, z0 = _z(ok, name), _z(ok, name, null=True)
            d.update(relative_bias_robust=robust(rel), z_injected=robust(z), z_null_no_source=robust(z0))
            s, s0 = d["z_injected"]["scatter"], d["z_null_no_source"]["scatter"]
            d["measured_over_formal_error"] = s
            d["measured_over_formal_error_null"] = s0
        meth[name] = d
    ok = [r for r in rows if r["ap_at_detection"] and np.isfinite(r["ap_at_detection"]["flux"]) and r["truth"]["ap"] > 0]
    meth["ap_at_detected_position"] = {"n_valid": len(ok), "relative_bias_robust": robust(
        [r["ap_at_detection"]["flux"] / r["truth"]["ap"] - 1.0 for r in ok]) if ok else None}
    out["flux"] = meth
    v2c = [math.hypot(r["meas"]["v2"]["cx"] - r["x"], r["meas"]["v2"]["cy"] - r["y"]) for r in rows if r["meas"]["v2"]["centroid_ok"]]
    ef = [math.hypot(r["meas"]["epsf"]["fx"] - r["x"], r["meas"]["epsf"]["fy"] - r["y"]) for r in rows
          if "epsf" in r["meas"] and "fx" in r["meas"]["epsf"]]
    out["astrometry_forced_fits_px"] = {
        "v2_gaussian_centroid": {"n": len(v2c), "median": float(np.median(v2c)) if v2c else None, "p68": float(np.percentile(v2c, 68)) if v2c else None},
        "epsf_free_position": {"n": len(ef), "median": float(np.median(ef)) if ef else None, "p68": float(np.percentile(ef, 68)) if ef else None}}
    return out


def separation(psf_rows: list[dict], other_rows: list[dict], min_level: float = 5.0, det: str = "det_var") -> dict:
    """How well do the detector's own measurements separate `other_rows` (e.g. spikes) from PSF-like injections?

    Rows are the flat rows of the JSON. Only detections of the detector variant `det` ("det_var" with the variance map, "det_novar" without) at level >= min_level
    are used. The counts n_psf_above_other_min / n_other_below_psf_max measure the overlap of the sharpness ranges. For every feature we report the
    two distributions (quantiles), the AUC of the feature as a separator and, as a measurement, the range overlap. We
    do NOT choose a threshold here; hypothesis_rule() does that, and labels it.
    """
    a = [r for r in psf_rows if r["level"] >= min_level and r[det]["det"]]
    b = [r for r in other_rows if r["level"] >= min_level and r[det]["det"]]
    out = {"detector": det, "min_level": min_level, "n_psf_detected": len(a), "n_other_detected": len(b), "features": {}}
    feats = {"sharpness": lambda r: r[det]["sharpness"], "n_pix": lambda r: r[det]["n_pix"],
             "n_nb": lambda r: r[det]["n_nb"],
             "epsf_chi2_red": lambda r: (r["epsf"][3] if r.get("epsf") and r["epsf"][3] is not None else np.nan)}
    for name, f in feats.items():
        x, y = np.array([f(r) for r in a], float), np.array([f(r) for r in b], float)
        q = lambda v: {"n": int(np.isfinite(v).sum()), **{f"q{p}": float(np.nanpercentile(v, p)) for p in (0, 25, 50, 75, 100)}} if np.isfinite(v).any() else {"n": 0}
        out["features"][name] = {"psf": q(x), "other": q(y), "auc_other_greater_than_psf": auc(y, x)}
    sa = np.array([r[det]["sharpness"] for r in a], float)
    sb = np.array([r[det]["sharpness"] for r in b], float)
    if sa.size and sb.size:
        out["sharpness_overlap"] = {"n_psf_above_other_min": int((sa > sb.min()).sum()), "n_other_below_psf_max": int((sb < sa.max()).sum()),
                                    "psf_max": float(sa.max()), "other_min": float(sb.min())}
    return out


def hypothesis_rule(  # WITHDRAWN as a rule (see docs); kept only so the first release can be reproduced
        psf_rows: list[dict], spike_rows: list[dict], min_level: float = 5.0) -> dict:
    """HYPOTHESIS, derived on these injections, NOT validated: a sharpness cut that none of the PSF detections exceed.

    cut = the largest sharpness among variance-detector PSF detections at level >= min_level. We report what fraction of
    spike detections lies above it. It depends on the ePSF, the sub-pixel phase and the host noise of THESE epochs;
    it has not been tested on real sources or on other fields, and the PSF maximum moves with every added injection.
    """
    a = [r["det_var"]["sharpness"] for r in psf_rows if r["level"] >= min_level and r["det_var"]["det"]]
    b = [r["det_var"]["sharpness"] for r in spike_rows if r["level"] >= min_level and r["det_var"]["det"]]
    if not a or not b:
        return {"label": "HYPOTHESIS, not validated", "available": False}
    cut = float(max(a))
    return {"label": "HYPOTHESIS, derived on the synthetic injections, not validated", "available": True,
            "rule": "flag as single-pixel-like when detection sharpness > cut", "cut": cut, "n_psf": len(a), "n_spike": len(b),
            "fraction_psf_above_cut": float(np.mean(np.array(a) > cut)), "fraction_spike_above_cut": float(np.mean(np.array(b) > cut)),
            "psf_sharpness_max": cut, "spike_sharpness_min": float(min(b))}


# ---------------------------------------------------------------------------------------------- analysis of stored rows
# These work on the flat rows written by run_injection_recovery.py, so every table can be rebuilt from the JSON alone.

def mf_snr(row: dict) -> float:
    """Matched-filter S/N of a stored row: total flux over the ePSF forced fit's formal error when the fit ran, else the
    noise-only matched filter (mf_snr_base). The two agree for ePSF rows to within the background term of the fit."""
    e = row.get("epsf")
    if e and e[0] is not None and e[1]:
        return float(e[2] / e[1])
    return float(row["mf_snr_base"])


def design_effect(detected, clusters) -> float:
    """Variance of the cluster-total estimator of a proportion over the binomial variance (clusters = host epochs).

    Above 1 the injections of a cluster are positively correlated and the Clopper-Pearson interval is too narrow.
    """
    d, c = np.asarray(detected, float), np.asarray(clusters)
    labs = sorted(set(c.tolist()))
    tot = np.array([d[c == u].sum() for u in labs])
    nn = np.array([(c == u).sum() for u in labs], float)
    m, n = len(labs), nn.sum()
    pbar = tot.sum() / n
    if m < 2 or not 0 < pbar < 1:
        return float("nan")
    v = m / (m - 1) * float(((tot - pbar * nn) ** 2).sum()) / n ** 2
    return float(v / (pbar * (1 - pbar) / n))


def effective_cp(k: int, n: int, deff: float, conf: float = 0.95) -> tuple[float, float]:
    """Clopper-Pearson on the effective sample n / max(deff, 1), keeping the observed proportion."""
    if n <= 0:
        return float("nan"), float("nan")
    f = 1.0 / max(deff if np.isfinite(deff) else 1.0, 1.0)
    n_e, k_e = n * f, k * f
    a = (1 - conf) / 2
    lo = 0.0 if k_e <= 0 else float(stats.beta.ppf(a, k_e, n_e - k_e + 1))
    hi = 1.0 if k_e >= n_e else float(stats.beta.ppf(1 - a, k_e + 1, n_e - k_e))
    return lo, hi


def completeness_cell(rows: list[dict], det: str, n_boot: int = 2000, seed: int = 0) -> dict:
    """Completeness of one set of rows with the three intervals (CP assuming independence, host bootstrap, design-effect CP)."""
    n = len(rows)
    if n == 0:
        return {"n": 0}
    d = np.array([r[det]["det"] for r in rows], float)
    h = [r["host"] for r in rows]
    k = int(d.sum())
    out = {"n": n, "k": k, "fraction": k / n, "cp95_assuming_independence": list(clopper_pearson(k, n))}
    if len(set(h)) > 1:
        out["bootstrap95_over_host_epochs"] = V.cluster_bootstrap(d, h, n_boot, seed)
        de = design_effect(d, h)
        out["design_effect_host"] = de
        out["cp95_design_effect_corrected"] = list(effective_cp(k, n, de))
    return out


MF_EDGES = (0, 5, 7, 10, 13, 16, 20, 25, 30, 40, 60, 100, 1000)


def completeness_vs_mf(rows: list[dict], edges=MF_EDGES) -> dict:
    """Completeness (both detector variants) in bins of matched-filter S/N; bins pool all labels."""
    mf = np.array([mf_snr(r) for r in rows])
    out = {}
    for a, b in zip(edges[:-1], edges[1:]):
        sel = [r for r, m in zip(rows, mf) if a <= m < b]
        if sel:
            out[f"{a}-{b}"] = {"var": completeness_cell(sel, "det_var"), "novar": completeness_cell(sel, "det_novar")}
    return out


def label_ratio_quartiles(rows: list[dict], levels) -> dict:
    """Per label: completeness in the lowest quartile, the middle half and the top quartile of mf_snr / label."""
    out = {}
    for L in levels:
        sub = [r for r in rows if r["level"] == L]
        if not sub:
            continue
        ratio = np.array([mf_snr(r) / L for r in sub])
        q1, q3 = np.percentile(ratio, [25, 75])
        det = np.array([r["det_var"]["det"] for r in sub], float)
        out[str(L)] = {"ratio_q25": float(q1), "ratio_q75": float(q3),
                       "lowest_quartile": float(det[ratio <= q1].mean()), "middle_half": float(det[(ratio > q1) & (ratio < q3)].mean()),
                       "top_quartile": float(det[ratio >= q3].mean())}
    return out


# Standardised deviation of one method's result in a row, or NaN if it is missing.
def _z_row(r, method, null=False):
    a = (r.get("null") or {}).get(method) if null else r.get(method)
    if not a or a[0] is None or not a[1]:
        return float("nan")
    return float((a[0] - (0.0 if null else a[2])) / a[1])


def error_ratio_strata(rows: list[dict], method: str, min_level: float = 8, edges=(0, 1.7, 2.0, 3.0, 1000)) -> dict:
    """Robust SD of (flux - truth) / formal error, pooled, by host, and by strata of mf_snr / label (the S/N inflation of the label)."""
    sub = [r for r in rows if r["level"] >= min_level]
    z = np.array([_z_row(r, method) for r in sub])
    ratio = np.array([mf_snr(r) / r["level"] for r in sub])
    out = {"pooled": robust(z), "plain_sd": float(np.nanstd(z)), "strata_mf_over_label": {}}
    for a, b in zip(edges[:-1], edges[1:]):
        m = (ratio >= a) & (ratio < b)
        out["strata_mf_over_label"][f"{a}-{b}"] = robust(z[m])
    hosts = sorted({r["host"] for r in sub})
    ph = [robust(z[np.array([r["host"] == h for r in sub])])["scatter"] for h in hosts]
    ph = [v for v in ph if v is not None]
    out["per_host_robust_sd"] = {"min": float(min(ph)), "median": float(np.median(ph)), "max": float(max(ph))}
    return out


def additive_offset(rows: list[dict], method: str) -> dict:
    """Median z = (flux - truth) / error per label, with and without the source: separates an additive from a scale error."""
    out = {}
    for L in sorted({r["level"] for r in rows}):
        sub = [r for r in rows if r["level"] == L]
        out[str(L)] = {"median_z_injected": robust([_z_row(r, method) for r in sub])["median"],
                       "median_z_no_source": robust([_z_row(r, method, null=True) for r in sub])["median"]}
    allz = [_z_row(r, method) for r in rows]
    allz0 = [_z_row(r, method, null=True) for r in rows]
    out["pooled"] = {"median_z_injected": robust(allz)["median"], "median_z_no_source": robust(allz0)["median"]}
    return out


def sharpness_by_phase(rows: list[dict], det: str, min_level: float = 5.0, edges=(0, 0.15, 0.3, 0.45, 0.75)) -> dict:
    """Detector sharpness of the PSF detections in bins of distance of the true position from the nearest pixel centre."""
    sub = [r for r in rows if r["level"] >= min_level and r[det]["det"]]
    ph = np.array([r["phase_dist"] for r in sub])
    sh = np.array([r[det]["sharpness"] for r in sub])
    out = {"n": len(sub), "correlation_with_phase_distance": float(np.corrcoef(ph, sh)[0, 1]) if len(sub) > 2 else None, "bins": {}}
    for a, b in zip(edges[:-1], edges[1:]):
        m = (ph >= a) & (ph < b)
        if m.any():
            out["bins"][f"{a}-{b}"] = {"n": int(m.sum()), **{f"q{p}": float(np.percentile(sh[m], p)) for p in (5, 50, 95, 100)},
                                        "noise_free_median": float(np.median([r["sharp_free"] for r, k in zip(sub, m) if k]))}
    return out

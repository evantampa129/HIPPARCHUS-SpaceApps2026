"""Checks of the method itself: are the error bars right, and what can it detect?

Pipeline stage: CHALLENGE/VERIFY (checks of the method itself).
Inputs : The reprojected image pairs of a finished analysis.
Outputs: Null-test statistics (blank apertures) and detectability estimates.

Both checks reuse the real reprojected image pairs of a finished analysis.

* Null test (blank apertures): we run the same photometry at many places in
  the field away from the target. Almost everything there (sky, or ordinary
  constant stars) should not change, so the significances should scatter like
  a standard normal: mean near 0, spread near 1. A spread well above 1 means
  our error bars are too small and our "5 sigma" is not really 5 sigma.

* Injection-recovery: we add an artificial star of known brightness to the
  later epoch and ask whether the comparison finds it. These injected sources
  are SIMULATED; we label them as such everywhere they appear and never mix
  them with the real measurements.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from hipparchus.compare import DETECTION_SIGMA, SKY_OUTER, compare, photometry
from hipparchus.quality import APERTURE_PX

# Pixel scale of SPHEREx, used only to turn the header PSF width into pixels.
PIXEL_ARCSEC = 6.15
# Fallback PSF width (pixels) when the header has none.
DEFAULT_FWHM_PX = 1.5
# Distance between test apertures, so neighbouring apertures barely overlap.
GRID_STEP_PX = 5


def test_positions(shape, x, y, min_sep=APERTURE_PX + SKY_OUTER, edge=APERTURE_PX + 1):
    """A regular grid of aperture centres, away from the target and the edges."""
    ny, nx = shape
    out = []
    for yy in np.arange(edge, ny - edge, GRID_STEP_PX):
        for xx in np.arange(edge, nx - edge, GRID_STEP_PX):
            if (xx - x) ** 2 + (yy - y) ** 2 >= min_sep ** 2:
                out.append((float(xx), float(yy)))
    return out


# Significance and error of the flux difference between the two epochs at a position.
def _pair_sig(arr, x, y, extra=None):
    pa = photometry(arr["a"], arr["a_var"], arr["a_bad"], x, y)
    b = arr["b"] if extra is None else arr["b"] + extra
    pb = photometry(b, arr["b_var"], arr["bad"], x, y)
    err = float(np.hypot(pa["flux_err"], pb["flux_err"]))
    return (pb["flux"] - pa["flux"]) / err if err > 0 else float("nan"), err


def _clean(arr, x, y, r=APERTURE_PX + 1):
    """True when no masked or missing pixel touches the test aperture."""
    ny, nx = arr["bad"].shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    near = (xx - x) ** 2 + (yy - y) ** 2 <= r ** 2
    return not (arr["bad"][near].any() or arr["a_bad"][near].any()
                or not np.isfinite(arr["b"][near]).all())


def null_test(pair: dict, x: float, y: float) -> list[float]:
    """Significances of 'change' at blank positions of one compared pair."""
    arr = pair["_arrays"]
    return [s for px, py in test_positions(arr["a"].shape, x, y) if _clean(arr, px, py)
            for s, _ in [_pair_sig(arr, px, py)] if np.isfinite(s)]


# Summary of null z-scores: count, mean, spread, and a spread from the middle 68%.
def null_summary(z: list[float]) -> dict:
    z = np.asarray(z, float)
    if z.size == 0:
        return {"n": 0}
    # The spread from the middle 68% is less sensitive to the odd real variable
    # star than the plain standard deviation, so we report both.
    q16, q84 = np.percentile(z, [16, 84])
    return {"n": int(z.size), "mean": float(z.mean()), "std": float(z.std()),
            "robust_std": float((q84 - q16) / 2),
            "frac_abs_over_3": float(np.mean(np.abs(z) > 3)),
            "frac_abs_over_5": float(np.mean(np.abs(z) > DETECTION_SIGMA))}


# Image of a Gaussian star with the given FWHM and total flux.
def gaussian_star(shape, x, y, fwhm_px, total):
    # We convert FWHM to Gaussian sigma with FWHM = 2*sqrt(2 ln 2)*sigma = 2.3548*sigma.
    s = fwhm_px / 2.3548
    ny, nx = shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    return total * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s)) / (2 * np.pi * s * s)


def injection_recovery(pair: dict, x: float, y: float, fwhm_px: float,
                       snr_levels=(1, 2, 3, 4, 5, 6, 7, 8, 10, 15)) -> list[dict]:
    """SIMULATED: add a star of known S/N to epoch b at blank positions.

    We define the injected S/N as the flux that falls inside our aperture
    divided by the noise of the aperture difference, so a perfect method
    detects it half of the time at S/N = 5. We don't add the photon noise of
    the injected star itself, which makes bright injections slightly easier.
    """
    arr = pair["_arrays"]
    shape = arr["a"].shape
    out = []
    for px, py in test_positions(shape, x, y):
        if not _clean(arr, px, py):
            continue
        base, err = _pair_sig(arr, px, py)
        if not np.isfinite(base):
            continue
        unit = gaussian_star(shape, px, py, fwhm_px, 1.0)
        yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
        in_ap = unit[(xx - px) ** 2 + (yy - py) ** 2 <= APERTURE_PX ** 2].sum()
        for k in snr_levels:
            total = k * err / in_ap
            sig, _ = _pair_sig(arr, px, py, gaussian_star(shape, px, py, fwhm_px, total))
            out.append({"snr_injected": k, "x": px, "y": py, "significance": sig,
                        "recovered": bool(sig >= DETECTION_SIGMA), "simulated": True})
    return out


# Fraction recovered at each injected significance level.
def recovery_curve(trials: list[dict]) -> list[dict]:
    levels = sorted({t["snr_injected"] for t in trials})
    return [{"snr_injected": k,
             "n": sum(t["snr_injected"] == k for t in trials),
             "recovered_fraction": float(np.mean([t["recovered"] for t in trials if t["snr_injected"] == k]))}
            for k in levels]


# PSF width of an epoch in pixels, with a default when it is unknown.
def fwhm_px(epoch) -> float:
    f = epoch.psf_fwhm_arcsec
    return f / PIXEL_ARCSEC if np.isfinite(f) and f > 0 else DEFAULT_FWHM_PX


def native_injection_recovery(a, b, snr_levels=(3, 5, 8, 12)) -> list[dict]:
    """Inject a Gaussian in a calibrated native cutout before running compare().

    The nominal S/N uses the native b aperture flux and the unmodified
    comparison's noise. Reprojection can change the recovered flux. Input
    masks and variance maps are retained; source shot noise is not simulated.
    """
    yy, xx = np.indices(b.image.shape)
    out = []
    for x, y in test_positions(a.image.shape, a.x, a.y):
        bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(x, y)))
        if not (APERTURE_PX <= bx <= b.image.shape[1] - 1 - APERTURE_PX
                and APERTURE_PX <= by <= b.image.shape[0] - 1 - APERTURE_PX):
            continue
        earlier, later = replace(a, x=x, y=y), replace(b, x=bx, y=by)
        baseline = compare(earlier, later)
        if not baseline["verdict"]["comparable"] or not np.isfinite(baseline["significance"]):
            continue
        unit = gaussian_star(b.image.shape, bx, by, fwhm_px(b), 1)
        aperture = (xx - bx) ** 2 + (yy - by) ** 2 <= APERTURE_PX ** 2
        for snr in snr_levels:
            scale = snr * baseline["delta_flux_err"] / unit[aperture].sum()
            result = compare(earlier, replace(later, image=b.image + unit * scale))
            significance = result.get("significance")
            out.append({"snr_injected": snr, "x": x, "y": y, "significance": significance,
                        "recovered": significance is not None and significance >= DETECTION_SIGMA,
                        "simulated": True})
    return out


# ---------------------------------------------------------------------------
# EXPERIMENTAL: ePSF injection with source shot noise (all rows SIMULATED).
# ---------------------------------------------------------------------------

def estimate_shot_scale(path_or_hdul) -> dict:
    """Variance added per unit of signal, read from the file's own VARIANCE plane.

    We have no gain keyword in the cutouts. What we do see is that the VARIANCE
    plane is close to  a + k * IMAGE  (IMAGE with the zodiacal light still in,
    MJy/sr): a constant read-noise-like term plus a Poisson-like term. The
    slope k (MJy/sr, since variance is MJy^2/sr^2) is the variance per unit of
    signal, which is what a Poisson source adds. We fit it by least squares over
    unflagged pixels; the fit is only trusted when the two planes correlate.
    """
    from astropy.io import fits
    own = not isinstance(path_or_hdul, fits.HDUList)
    h = fits.open(path_or_hdul) if own else path_or_hdul
    try:
        im = h["IMAGE"].data.astype(float)
        var = h["VARIANCE"].data.astype(float)
        ok = (h["FLAGS"].data == 0) & np.isfinite(im) & np.isfinite(var) & (var > 0)
    finally:
        if own:
            h.close()
    if ok.sum() < 200:
        return {"k": float("nan"), "intercept": float("nan"), "corr": float("nan"), "n": int(ok.sum())}
    x, y = im[ok], var[ok]
    k, c = np.polyfit(x, y, 1)
    return {"k": float(k), "intercept": float(c), "corr": float(np.corrcoef(x, y)[0, 1]), "n": int(ok.sum())}


def epsf_unit_stamp(psf: np.ndarray, ovs: int, shape, x: float, y: float) -> np.ndarray:
    """The ePSF sampled on a native grid, scaled so that its total flux is 1.

    We divide by native_sum (the sum over every pixel the table touches at this
    sub-pixel phase), not by the sum inside the image, so a star near the edge
    keeps its true total and simply loses the part that falls off the cutout.
    """
    from hipparchus import psf_photometry as P
    yy, xx = np.indices(shape).astype(float)
    return P.render(psf, ovs, x, y, xx, yy) / P.native_sum(psf, ovs, x, y)


def add_shot_noise(signal: np.ndarray, scale: float, rng: np.random.Generator):
    """Gaussian noise with variance = scale * signal (Poisson-like), returned with that variance.

    The input is never modified. Negative signal (cubic-interpolation ringing) gets no noise.
    """
    # We clip negative values first because a variance cannot be negative.
    var = scale * np.clip(signal, 0.0, None)
    return rng.normal(0.0, np.sqrt(var)), var


def cluster_bootstrap(values, clusters, n_boot: int = 2000, seed: int = 0, level: float = 95.0):
    """Percentile interval of the mean, resampling whole clusters with replacement.

    `clusters` has one label per value (a star, or an exposure); every value of
    a drawn cluster comes along, so values that share a cluster stay together.
    """
    v = np.asarray(values, float)
    lab = np.asarray(clusters)
    uniq = np.unique(lab)
    groups = [v[lab == u] for u in uniq]
    rng = np.random.default_rng(seed)
    # We resample whole clusters so that correlated values (one star, one exposure) are not treated as independent.
    sums = np.array([g.sum() for g in groups])
    cnt = np.array([g.size for g in groups], float)
    idx = rng.integers(0, len(groups), (n_boot, len(groups)))
    means = sums[idx].sum(1) / cnt[idx].sum(1)
    lo, hi = np.percentile(means, [(100 - level) / 2, 100 - (100 - level) / 2])
    return [float(lo), float(hi)]


def epsf_injection_recovery(a, b, snr_levels, rng, b_path=None, shot_scale: float = 0.0,
                            update_variance: bool = True, positions=None) -> list[dict]:
    """SIMULATED: inject the SPHEREx ePSF of epoch b, with source shot noise, then run compare().

    * the ePSF is read from epoch b's file (b_path) at the injection position
      and normalised to unit total flux;
    * the flux is set so that the aperture sum equals snr * (formal difference
      error of the unmodified comparison), as in native_injection_recovery;
    * shot noise: per-pixel Gaussian with variance = shot_scale * signal
      (shot_scale in MJy/sr, see estimate_shot_scale); 0 switches it off;
    * update_variance: also add that variance to the variance map, because the
      real VARIANCE plane carries the Poisson term of whatever is in the pixel.
      With False the pipeline is blind to the injected source's own noise.

    positions: iterable of grid positions in a's frame (default: test_positions).
    Inputs are not modified. Every row has simulated=True.
    """
    from hipparchus import psf_photometry as P
    from hipparchus.compare import SKY_INNER
    if b_path is None:
        raise ValueError("b_path is needed to read the ePSF")
    yy, xx = np.indices(b.image.shape)
    out = []
    pos = test_positions(a.image.shape, a.x, a.y) if positions is None else list(positions)
    for x, y in pos:
        bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(x, y)))
        if not (APERTURE_PX <= bx <= b.image.shape[1] - 1 - APERTURE_PX
                and APERTURE_PX <= by <= b.image.shape[0] - 1 - APERTURE_PX):
            continue
        epsf = P.load_epsf(b_path, bx, by)
        if epsf is None:
            continue
        earlier, later = replace(a, x=x, y=y), replace(b, x=bx, y=by)
        baseline = compare(earlier, later)
        if not baseline["verdict"]["comparable"] or not np.isfinite(baseline["significance"]):
            continue
        unit = epsf_unit_stamp(epsf["psf"], epsf["ovs"], b.image.shape, bx, by)
        r2 = (xx - bx) ** 2 + (yy - by) ** 2
        aperture = r2 <= APERTURE_PX ** 2
        ring = (r2 >= SKY_INNER ** 2) & (r2 <= SKY_OUTER ** 2) & np.isfinite(b.image) & ~b.bad
        # We use the median of the sky ring, which resists contaminating neighbours, and require 5 pixels for a stable estimate.
        sky = float(np.median(b.image[ring])) if ring.sum() >= 5 else float("nan")
        for snr in snr_levels:
            # We scale the unit-flux ePSF so the injected aperture flux equals snr times the measured flux error.
            signal = unit * (snr * baseline["delta_flux_err"] / unit[aperture].sum())
            noise, var = add_shot_noise(signal, shot_scale, rng) if shot_scale > 0 else (0.0, 0.0)
            img = b.image + signal + noise
            var_map = b.variance + var if update_variance else b.variance
            result = compare(earlier, replace(later, image=img, variance=var_map))
            sig = result.get("significance")
            out.append({"snr_injected": snr, "x": x, "y": y, "bx": bx, "by": by,
                        "significance": sig, "recovered": sig is not None and sig >= DETECTION_SIGMA,
                        "baseline_significance": float(baseline["significance"]), "local_sky": sky,
                        "epsf_zone": epsf["zone"], "shot_scale": float(shot_scale), "simulated": True})
    return out


def gaussian_injection_at(a, b, snr_levels, positions) -> list[dict]:
    """native_injection_recovery restricted to the given grid positions (same logic, same rows).

    A separate function so the published one stays untouched; the Gaussian
    and ePSF runs of run_epsf_injection.py then use exactly the same positions.
    """
    yy, xx = np.indices(b.image.shape)
    out = []
    for x, y in positions:
        bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(x, y)))
        if not (APERTURE_PX <= bx <= b.image.shape[1] - 1 - APERTURE_PX
                and APERTURE_PX <= by <= b.image.shape[0] - 1 - APERTURE_PX):
            continue
        earlier, later = replace(a, x=x, y=y), replace(b, x=bx, y=by)
        baseline = compare(earlier, later)
        if not baseline["verdict"]["comparable"] or not np.isfinite(baseline["significance"]):
            continue
        unit = gaussian_star(b.image.shape, bx, by, fwhm_px(b), 1)
        aperture = (xx - bx) ** 2 + (yy - by) ** 2 <= APERTURE_PX ** 2
        for snr in snr_levels:
            scale = snr * baseline["delta_flux_err"] / unit[aperture].sum()
            result = compare(earlier, replace(later, image=b.image + unit * scale))
            significance = result.get("significance")
            out.append({"snr_injected": snr, "x": x, "y": y, "significance": significance,
                        "recovered": significance is not None and significance >= DETECTION_SIGMA,
                        "simulated": True})
    return out


# ---------------------------------------------------------------------------
# EXPERIMENTAL, SIMULATED: injections at an equal expected S/N under the updated variance.
# epsf_injection_recovery() sets the aperture flux from the error of the unmodified
# comparison and then adds the source's shot variance to the variance map, so its
# expected S/N is lower than the label. Here the aperture flux is set from the
# error the comparison will use, so the label is the expected S/N. Nothing above
# this line uses these functions.
# ---------------------------------------------------------------------------


def matched_snr_injection(a, b, b_path, snr_levels, positions, variants, shot_scale, rngs, n_iter: int = 3) -> dict:
    """SIMULATED: inject at an equal expected S/N, for several source models on the same positions.

    variants maps a name to (profile, shot): profile is "gaussian" (the file's
    PSF FWHM) or "epsf" (the later epoch's SPHEREx ePSF), shot says whether the
    source carries shot noise of variance shot_scale * signal in the image AND
    in the variance map. rngs maps each name to its own generator.

    Every source has unit total flux before scaling. For a target S/N s we set
        aperture flux = s * err,   err = error of compare() with the updated variance,
    by n_iter fixed-point steps (err depends weakly on the flux). Without shot
    noise err does not change and this is the published convention.
    Each row records: the injected aperture flux and total flux, the aperture
    fraction, the baseline error, the error after the variance update, the
    expected S/N (aperture flux / that error), the measured significance and
    the baseline significance. All rows have simulated=True.
    """
    from hipparchus import psf_photometry as P
    yy, xx = np.indices(b.image.shape)
    out = {name: [] for name in variants}
    for x, y in positions:
        bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(x, y)))
        if not (APERTURE_PX <= bx <= b.image.shape[1] - 1 - APERTURE_PX
                and APERTURE_PX <= by <= b.image.shape[0] - 1 - APERTURE_PX):
            continue
        earlier, later = replace(a, x=x, y=y), replace(b, x=bx, y=by)
        baseline = compare(earlier, later)
        if not baseline["verdict"]["comparable"] or not np.isfinite(baseline["significance"]):
            continue
        e0 = float(baseline["delta_flux_err"])
        aperture = (xx - bx) ** 2 + (yy - by) ** 2 <= APERTURE_PX ** 2
        epsf = P.load_epsf(b_path, bx, by) if any(v[0] == "epsf" for v in variants.values()) else None
        units = {"gaussian": gaussian_star(b.image.shape, bx, by, fwhm_px(b), 1)}
        if epsf is not None:
            units["epsf"] = epsf_unit_stamp(epsf["psf"], epsf["ovs"], b.image.shape, bx, by)
        elif any(v[0] == "epsf" for v in variants.values()):
            continue  # no ePSF here: no variant is run, so the positions stay identical across variants
        for name, (profile, shot) in variants.items():
            unit = units[profile]
            frac = float(unit[aperture].sum() / unit.sum())
            k = float(shot_scale) if shot else 0.0
            for snr in snr_levels:
                err = e0
                for _ in range(n_iter if k > 0 else 0):
                    sig = unit * (snr * err / unit[aperture].sum())
                    trial = compare(earlier, replace(later, image=b.image + sig,
                                                     variance=b.variance + k * np.clip(sig, 0.0, None)))
                    err = float(trial["delta_flux_err"])
                a_ap = snr * err
                signal = unit * (a_ap / unit[aperture].sum())
                noise, var = add_shot_noise(signal, k, rngs[name]) if k > 0 else (0.0, 0.0)
                result = compare(earlier, replace(later, image=b.image + signal + noise, variance=b.variance + var))
                err_final = float(result["delta_flux_err"])
                sig_val = result.get("significance")
                out[name].append({
                    "snr_expected_target": snr, "x": x, "y": y, "profile": profile, "shot_noise": bool(k > 0),
                    "injected_aperture_flux": float(a_ap), "injected_total_flux": float(a_ap / frac),
                    "aperture_fraction": frac, "err_baseline": e0, "err_updated": err_final,
                    "snr_expected_achieved": float(a_ap / err_final),
                    "significance": sig_val, "recovered": sig_val is not None and sig_val >= DETECTION_SIGMA,
                    "baseline_significance": float(baseline["significance"]), "simulated": True})
    return out

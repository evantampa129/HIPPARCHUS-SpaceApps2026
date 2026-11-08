"""EXPERIMENTAL: false-positive diagnostics on PURE-NOISE synthetic images.

Pipeline stage: CHALLENGE (false-positive check on pure-noise images).
Inputs : a detector callable (image, sigma) and a seed.
Outputs: counts and rates of false detections on white-noise images, not a real-sky rate.

WHITE-NOISE NULL, NOT A REAL-SKY FALSE-POSITIVE RATE. The images here are independent Gaussian noise with a known sigma. Real
SPHEREx images have correlated noise, cosmic rays, real faint sources and structured backgrounds, so a rate measured on this
null says only how the detector behaves on the idealised null, never what its false-positive rate on the sky is.

The detector under test is passed in as a callable (image, sigma) -> iterable of (x, y, snr); this module imports no
detector. Stdlib/numpy/scipy only.
"""

from __future__ import annotations

import numpy as np

from hipparchus import m1_evaluation as E

LABEL = "white-noise null, not a real-sky false-positive rate"


def white_noise_images(n_images: int, shape=(64, 64), sigma: float = 1.0, seed: int = 0) -> list[np.ndarray]:
    """Deterministic list of independent N(0, sigma^2) images (one child stream per image, so adding images keeps earlier ones)."""
    if n_images < 1 or sigma <= 0:
        raise ValueError("need n_images >= 1 and sigma > 0")
    # We spawn one child stream per image so that adding images never changes the earlier ones.
    ss = np.random.SeedSequence(seed)
    return [np.random.default_rng(c).normal(0.0, sigma, shape) for c in ss.spawn(n_images)]


def pixel_threshold_detector(nsigma: float):
    """Reference detector for tests: every pixel above nsigma * sigma. Its expected count per pixel is the Gaussian survival
    function, which gives an analytic check of the diagnostics below."""
    # Plain detector: every pixel above nsigma times the noise level counts as a detection.
    def detect(image, sigma):
        ys, xs = np.nonzero(image > nsigma * sigma)
        return [(float(x), float(y), float(image[y, x] / sigma)) for y, x in zip(ys, xs)]
    return detect


def false_positive_diagnostics(detector, images, sigma: float, *, conf: float = 0.95) -> dict:
    """Run the callable on every noise image and summarise: counts per image, a rate per pixel with an exact Poisson interval,
    the dispersion of the counts (variance / mean; ~1 for independent Poisson counts, above 1 for clustering) and the S/N
    histogram of the detections. Every detection on a noise image is a false positive by construction."""
    # We treat every detection on a pure-noise image as a false positive by construction.
    counts, snrs = [], []
    npix = 0
    for im in images:
        im = np.asarray(im, float)
        if not np.all(np.isfinite(im)):
            raise ValueError("noise image contains NaN or inf")
        dets = list(detector(im, sigma))
        counts.append(len(dets))
        snrs += [float(d[2]) for d in dets]
        npix += im.size
    c = np.asarray(counts, float)
    tot = int(c.sum())
    # We give the pixel rate an exact Poisson interval instead of a normal approximation, because the counts are small.
    lo, hi = E.poisson_interval(tot, float(npix), conf)
    return {
        "label": LABEL,
        "n_images": len(counts),
        "pixels_total": int(npix),
        "counts_per_image": counts,
        "total": tot,
        "rate_per_pixel": tot / npix,
        "rate_per_pixel_poisson95": [lo, hi],
        "dispersion_var_over_mean": (float(c.var(ddof=1) / c.mean()) if len(c) > 1 and c.mean() > 0 else None),
        "snr_quantiles": ({q: float(np.quantile(snrs, q)) for q in (0.05, 0.5, 0.95)} if snrs else {}),
    }

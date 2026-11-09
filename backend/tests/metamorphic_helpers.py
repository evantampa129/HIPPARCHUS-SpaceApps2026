"""Synthetic stamps, epochs and layers shared by the test_metamorphic_*.py files. Every array is SIMULATED (seeded numpy.random.default_rng)."""

import numpy as np
from astropy.wcs import WCS
from hipparchus import quality


def star_profile(n, x, y, radius=3.5):
    """A compact star with EXACTLY zero light beyond `radius` pixels: (1 - (r / radius)^2)^2 inside, 0 outside (so a flat sky stays flat in the annulus)."""
    yy, xx = np.mgrid[0:n, 0:n].astype(float)
    r2 = ((xx - x) ** 2 + (yy - y) ** 2) / radius ** 2
    return np.where(r2 < 1.0, (1.0 - r2) ** 2, 0.0)


def noisy_stamp(seed, n=41, x=20.3, y=19.6, amp=300.0, sky=12.0, sigma=1.0, with_neighbour=True):
    """image, variance, bad: Gaussian noise of standard deviation `sigma` (variance = sigma^2) around a flat sky, a compact star at (x, y) and optionally
    a second, fainter star 6 px away (it lies in the sky annulus, which is where the neighbour mask has work to do)."""
    rng = np.random.default_rng(seed)
    img = sky + rng.normal(0.0, sigma, (n, n)) + amp * star_profile(n, x, y)
    if with_neighbour:
        img = img + 40.0 * star_profile(n, x + 6.2, y + 1.1, 1.8)
    return img, np.full((n, n), sigma ** 2), np.zeros((n, n), bool)


def dihedral(arrays, x, y, k, flip):
    """Apply one of the 8 symmetries of the square to every array of a square stamp and to the target position (x, y); returns (arrays, x, y).
    rot90 (numpy, counter-clockwise): old (row, col) -> new (row, col) = (n - 1 - col, row), so x' = y and y' = n - 1 - x per quarter turn."""
    n = arrays[0].shape[0]
    out = list(arrays)
    if flip:
        out = [a[:, ::-1] for a in out]
        x = n - 1 - x
    for _ in range(k % 4):
        out = [np.rot90(a) for a in out]
        x, y = y, n - 1 - x
    return [np.ascontiguousarray(a) for a in out], x, y


def embed(arrays, dx, dy, big=61, fill_seed=0):
    """Place square stamps into a larger canvas at integer offset (dx, dy); the rest of the canvas is garbage (large random numbers, so any dependence
    on pixels outside the stamp shows)."""
    rng = np.random.default_rng(fill_seed)
    out = []
    for a in arrays:
        canvas = rng.normal(1e3, 1e3, (big, big)) if a.dtype != bool else rng.random((big, big)) < 0.5
        if a.dtype != bool and a.min() > 0 and a.max() == a.min():
            canvas = np.abs(canvas) + 1.0
        n = a.shape[0]
        canvas[dy:dy + n, dx:dx + n] = a
        out.append(canvas)
    return out


# Build a small tangent-plane sky projection, optionally shifted or rotated.
def make_wcs(ra, dec, n, shift=(0.0, 0.0), rot_deg=0.0, scale=6.15):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [ra, dec]
    w.wcs.crpix = [(n + 1) / 2 + shift[0], (n + 1) / 2 + shift[1]]
    c, s = np.cos(np.radians(rot_deg)), np.sin(np.radians(rot_deg))
    w.wcs.pc = [[c, -s], [s, c]]
    w.wcs.cdelt = [-scale / 3600, scale / 3600]
    return w


# Build a quality.Epoch from a stamp, its variance and a default sky projection.
def make_epoch(obs_id, mjd, image, variance, bad=None, wcs=None, wl=1.10, bw=0.04, det=1, issues=None, n=None):
    n = image.shape[0]
    wcs = wcs or make_wcs(76.956, 30.401, n)
    return quality.Epoch(obs_id=obs_id, detector=det, mjd=mjd, date_obs="2026-01-01T00:00:00", image=image, variance=variance,
                         bad=np.zeros(image.shape, bool) if bad is None else bad, wcs=wcs, x=(n - 1) / 2, y=(n - 1) / 2,
                         wavelength_um=wl, bandwidth_um=bw, psf_fwhm_arcsec=6.0, issues=list(issues or []))

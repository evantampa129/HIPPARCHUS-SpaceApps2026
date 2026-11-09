"""Native-grid photometry v2. Images are SIMULATED unless a test says it needs data/cache."""

import numpy as np
from hipparchus.compare import (
    aperture_weights,
    gaussian_centroid,
    native_photometry_v2,
    neighbour_mask,
    photometry,
    photometry_v2,
)
from hipparchus.quality import APERTURE_PX
from scipy.special import erf

N = 41


# Pixel-integrated circular Gaussian on a constant sky, without noise.
def _star(x, y, flux, sigma, n=N, sky=5.0):
    """Pixel-integrated circular Gaussian plus a constant sky, noise free."""
    g = np.arange(n)
    t = 1 / (np.sqrt(2) * sigma)
    ix = 0.5 * (erf((g + 0.5 - x) * t) - erf((g - 0.5 - x) * t))
    iy = 0.5 * (erf((g + 0.5 - y) * t) - erf((g - 0.5 - y) * t))
    return sky + flux * iy[:, None] * ix[None, :]


def test_subpixel_aperture_area_matches_pi_r2():
    rng = np.random.default_rng(1)
    for _ in range(100):
        x, y = rng.uniform(15, 25, 2)
        area = aperture_weights((N, N), x, y).sum()
        # 20 x 20 cells per pixel: the area is within 0.2% of pi r^2 (0.19% at worst).
        assert abs(area / (np.pi * APERTURE_PX ** 2) - 1) < 0.003
    # a constant image of ones sums to the same area
    ones = np.ones((N, N))
    w = aperture_weights((N, N), 20.3, 19.6)
    assert abs((w * ones).sum() / (np.pi * 4) - 1) < 0.003


def test_exact_aperture_has_less_phase_scatter_than_whole_pixels():
    flux, sigma = 1000.0, 0.7
    exact, whole = [], []
    var = np.ones((N, N))
    bad = np.zeros((N, N), bool)
    for fx in np.linspace(0, 0.9, 7):
        for fy in (0.0, 0.35, 0.7):
            x, y = 20 + fx, 20 + fy
            img = _star(x, y, flux, sigma)
            exact.append(photometry_v2(img, var, bad, x, y)["flux"] / flux)
            whole.append(photometry(img, var, bad, x, y)["flux"] / flux)
    # both recover the flux, but the whole-pixel aperture changes its pixel count with the phase
    assert 0.9 < np.mean(exact) < 1.0  # r = 2 px encloses roughly 95-97% of this star (PSF plus pixel)
    assert np.std(exact) < np.std(whole)


def test_centroid_recovers_a_known_offset():
    x, y = 20.37, 19.71
    img = _star(x, y, 500.0, 0.5)
    rng = np.random.default_rng(2)
    img = img + rng.normal(0, 0.3, img.shape)
    c = gaussian_centroid(img, np.full(img.shape, 0.09), np.zeros(img.shape, bool), 20.0, 20.0)
    assert c["ok"]
    assert abs(c["x"] - x) < 0.05 and abs(c["y"] - y) < 0.05


def test_centroid_falls_back_without_a_star():
    rng = np.random.default_rng(3)
    img = rng.normal(5, 1, (N, N))
    c = gaussian_centroid(img - 1000, np.ones((N, N)), np.ones((N, N), bool), 20.0, 20.0)
    assert not c["ok"] and (c["x"], c["y"]) == (20.0, 20.0)


def test_neighbour_is_masked_out_of_the_sky_and_flagged_in_the_aperture():
    var = np.ones((N, N))
    bad = np.zeros((N, N), bool)
    noise = np.random.default_rng(5).normal(0, 0.3, (N, N))   # a noise-free sky has no sigma to threshold on; this keeps the wings unlinked
    img = noise + _star(20.0, 20.0, 800.0, 0.6) + (_star(25.5, 20.0, 3000.0, 0.6) - 5.0)   # neighbour in the annulus
    mask, n = neighbour_mask(img, bad, 20.0, 20.0)
    assert n == 1 and (mask[20, 25] or mask[20, 26]) and not mask[20, 20]
    p = photometry_v2(img, var, bad, 20.0, 20.0)
    assert p["n_neighbour_masked"] > 0 and not p["neighbour_in_aperture"]
    assert abs(p["sky"] - 5.0) < 0.1
    # a neighbour whose wing reaches into the aperture is flagged
    img2 = noise + _star(20.0, 20.0, 800.0, 0.6) + (_star(23.8, 20.0, 3e5, 0.6) - 5.0)
    assert photometry_v2(img2, var, bad, 20.0, 20.0)["neighbour_in_aperture"]


def test_error_estimate_matches_scatter_on_pure_noise():
    rng = np.random.default_rng(4)
    sig2 = 4.0
    var = np.full((N, N), sig2)
    bad = np.zeros((N, N), bool)
    z = []
    for _ in range(2000):
        a = 7.0 + rng.normal(0, np.sqrt(sig2), (N, N))
        b = 3.0 + rng.normal(0, np.sqrt(sig2), (N, N))
        x, y = 20 + rng.uniform(-0.5, 0.5, 2)
        pa, pb = photometry_v2(a, var, bad, x, y), photometry_v2(b, var, bad, x, y)
        z.append((pb["flux"] - pa["flux"]) / np.hypot(pa["flux_err"], pb["flux_err"]))
    assert 0.9 < np.std(z) < 1.1


def test_native_v2_runs_on_a_simulated_pair():
    from test_native_photometry import _epoch
    a, b = _epoch("a", 0.0, [20.3, 20.7]), _epoch("b", 37.0, [21.6, 19.2])
    out = native_photometry_v2(a, b)
    assert out["verdict"]["comparable"] and abs(out["flux_ratio"] - 1) < 0.02
    assert "centroid_fallback" in out and "neighbour_flag" in out

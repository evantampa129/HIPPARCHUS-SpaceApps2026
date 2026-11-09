"""Metamorphic tests of the aperture photometry (compare.photometry, compare.photometry_v2), the PSF fit (psf_photometry.fit), the centroids and the
aperture weights, on SIMULATED stamps (no file, no network).

The invariants follow from what a flux measurement is:
  * LINEARITY. The aperture sum minus a sky level is linear in the pixel values and the sky estimators (median, clipped median, MAD) are
    equivariant under positive scaling: image x s, variance x s^2 give flux x s, error x s, sky x s. A constant added to every pixel moves
    the sky by that constant and leaves the flux and the error unchanged (the sky is subtracted). The error part due to the pixel variances is
    quadratic in the variance scale (err^2 = k^2 A + B with B fixed by the image).
  * SYMMETRY. The measurement has no preferred direction or place: the same stamp translated by whole pixels inside a larger frame (the target moving
    with it), flipped or turned by multiples of 90 degrees (the target position transformed with it) is the same measurement. Pixels beyond the
    outermost radius the algorithm uses (annulus 7 px, +2 px neighbour search, +1 px dilation) can have any value.
  * MASKS. A flagged pixel is excluded: what is stored under it must not change the result.
  * SUPERPOSITION. With a flat noise-free sky, the flux of the sum of two compact stars is the sum of the fluxes.
Existing tests: test_native_photometry.py (reprojected versus native flux ratio), test_psf_photometry.py, test_epsf_options.py (real fixture), and
test_robustness.py; none exercises scale, offset, translation, rotation, mask-value or superposition invariants of photometry / photometry_v2.
"""

import numpy as np
import pytest
from hipparchus import compare, psf_photometry
from metamorphic_helpers import dihedral, embed, noisy_stamp, star_profile

X0, Y0 = 20.3, 19.6
KEYS = ("flux", "flux_err", "sky")


# Run a photometry function on a stamp at the default position.
def _phot(fn, img, var, bad, x=X0, y=Y0):
    return fn(img, var, bad, x, y)


# True where two values agree within the tolerances.
def _close(a, b, rtol=1e-9, atol=1e-9):
    return np.isclose(a, b, rtol=rtol, atol=atol)


PHOTOMETRY = [pytest.param(compare.photometry, id="photometry"), pytest.param(compare.photometry_v2, id="photometry_v2")]


# ---------------------------------------------------------------- scale and offset

@pytest.mark.parametrize("fn", PHOTOMETRY)
@pytest.mark.parametrize("s", [0.37, 2.0, 13.0, 1e-3, 1e6])
@pytest.mark.parametrize("seed", [7301, 7302])
def test_flux_error_and_sky_scale_with_the_image_and_the_variance_with_its_square(fn, s, seed):
    """Image x s with variance x s^2 (a change of flux unit) gives flux, error and sky x s: flux is linear, the variance quadratic."""
    img, var, bad = noisy_stamp(seed)
    ref = _phot(fn, img, var, bad)
    got = _phot(fn, s * img, s * s * var, bad)
    assert np.isfinite(ref["flux"])
    for k in KEYS:
        assert _close(got[k], s * ref[k], rtol=1e-9, atol=1e-9 * s), (k, got[k], s * ref[k])
    assert got["n_sky"] == ref["n_sky"]


@pytest.mark.parametrize("fn", PHOTOMETRY)
@pytest.mark.parametrize("c", [-250.0, -3.5, 0.0, 17.0, 5e4])
def test_adding_a_constant_changes_the_sky_but_not_the_flux_or_the_error(fn, c):
    """The flux is the aperture sum MINUS the sky, so a constant added to every pixel moves the sky by c and leaves flux and error alone. (Noise
    variance and the sigma-clipping are unchanged by an offset.)"""
    img, var, bad = noisy_stamp(7303)
    ref = _phot(fn, img, var, bad)
    got = _phot(fn, img + c, var, bad)
    assert _close(got["sky"], ref["sky"] + c, atol=1e-9 * (1 + abs(c)))
    assert _close(got["flux"], ref["flux"], atol=1e-8 * (1 + abs(c))) and _close(got["flux_err"], ref["flux_err"], rtol=1e-8)


@pytest.mark.parametrize("k", [0.25, 2.0, 9.0])
def test_photometry_v2_error_squared_is_affine_in_the_square_of_the_variance_scale(k):
    """err^2 = sum w_i^2 var_i + (sum w)^2 sigma_sky^2 / n_eff. The second term comes from the image alone; scaling the variance plane by k^2
    (image unchanged) therefore changes err^2 by (k^2 - 1) * sum w^2 var, where w are the fractional aperture weights, computed here independently."""
    img, var, bad = noisy_stamp(7304, sigma=1.7)
    w = compare.aperture_weights(img.shape, X0, Y0)
    a_term = float(np.sum(w ** 2 * var))
    e1 = _phot(compare.photometry_v2, img, var, bad)["flux_err"]
    ek = _phot(compare.photometry_v2, img, var * k * k, bad)["flux_err"]
    assert ek ** 2 - e1 ** 2 == pytest.approx((k * k - 1.0) * a_term, rel=1e-9)
    assert _phot(compare.photometry_v2, img, var * k * k, bad)["flux"] == _phot(compare.photometry_v2, img, var, bad)["flux"]       # the variance never moves the flux


@pytest.mark.parametrize("fn", PHOTOMETRY)
def test_flux_is_linear_in_the_star_amplitude_and_additive_for_two_stars(fn):
    """On a flat noise-free sky with compact stars (zero beyond 3.5 px, inside the 4 px sky radius) the flux is sum w * amplitude * profile:
    linear in the amplitude, and the flux of the sum of two stars is the sum of the fluxes. Stars centred 1 px apart overlap on purpose."""
    n = 41
    p1, p2 = star_profile(n, X0, Y0), star_profile(n, X0 + 1.0, Y0 - 0.7)
    var, bad = np.full((n, n), 4.0), np.zeros((n, n), bool)
    f = lambda img: _phot(fn, 5.0 + img, var, bad)["flux"]
    assert f(0 * p1) == pytest.approx(0.0, abs=1e-9)
    assert f(3.0 * p1) == pytest.approx(3.0 * f(p1), rel=1e-9) and f(250.0 * p1) == pytest.approx(250.0 * f(p1), rel=1e-9)
    assert f(70.0 * p1 + 30.0 * p2) == pytest.approx(70.0 * f(p1) + 30.0 * f(p2), rel=1e-9)
    assert f(p1) > 0


# ---------------------------------------------------------------- translation and dihedral symmetry

@pytest.mark.parametrize("fn", PHOTOMETRY)
@pytest.mark.parametrize("dx,dy", [(0, 0), (11, 3), (3, 19), (19, 19), (14, 0)])
def test_translating_the_whole_stamp_with_the_target_leaves_the_measurement_unchanged(fn, dx, dy):
    """The same stamp placed at an integer offset in a larger frame filled with garbage (huge random values) and the target moved by the same offset
    gives the same flux, error, sky and counts: the measurement depends on pixels within 10 px of the target only (the stamp is 41 px wide and
    the frame is 61 px, so the stamp covers every pixel the algorithm can read)."""
    img, var, bad = noisy_stamp(7305)
    ref = _phot(fn, img, var, bad)
    bi, bv, bb = embed([img, var, bad], dx, dy, fill_seed=dx * 31 + dy)
    bv = np.where(bv > 0, bv, 1.0)
    got = _phot(fn, bi, bv, bb, X0 + dx, Y0 + dy)
    for k in KEYS:
        assert _close(got[k], ref[k], rtol=1e-9, atol=1e-9), k
    assert got["n_sky"] == ref["n_sky"] and got["n_pix"] == ref["n_pix"]


@pytest.mark.parametrize("fn", PHOTOMETRY)
@pytest.mark.parametrize("k,flip", [(k, f) for f in (False, True) for k in range(4)])
def test_the_eight_symmetries_of_the_square_leave_the_measurement_unchanged(fn, k, flip):
    """Rotating by k x 90 degrees (optionally after a mirror) a square stamp and transforming the target position the same way is the same
    measurement: flux, error, sky and the counts are invariant (apertures and annuli are discs, the neighbour search is isotropic)."""
    img, var, bad = noisy_stamp(7306)
    ref = _phot(fn, img, var, bad)
    (ti, tv, tb), x, y = dihedral([img, var, bad], X0, Y0, k, flip)
    got = _phot(fn, ti, tv, tb, x, y)
    for key in KEYS:
        assert _close(got[key], ref[key], rtol=1e-8, atol=1e-8), key
    assert got["n_sky"] == ref["n_sky"]


def test_dihedral_helper_moves_a_marked_pixel_where_it_says():
    """Guard for the test helper itself: a single marked pixel ends up at the transformed position for all eight symmetries."""
    for flip in (False, True):
        for k in range(4):
            a = np.zeros((9, 9))
            a[2, 6] = 1.0                                              # row (y) 2, column (x) 6
            (t,), x, y = dihedral([a], 6, 2, k, flip)
            assert t[int(y), int(x)] == 1.0 and t.sum() == 1.0


# ---------------------------------------------------------------- masks

@pytest.mark.parametrize("fn", PHOTOMETRY)
@pytest.mark.parametrize("garbage", [0.0, -1e9, 1e30, np.nan, np.inf, -np.inf])
def test_what_is_stored_under_a_masked_sky_pixel_never_matters(fn, garbage):
    """Seed 7307. We flag 40 random pixels of the sky annulus (outside the aperture) and write different values under them: image, and variance.
    The measurement must be BIT-IDENTICAL, because a flagged pixel is excluded (both the sky median/MAD and the neighbour search)."""
    img, var, bad = noisy_stamp(7307)
    yy, xx = np.mgrid[0:41, 0:41]
    d = np.hypot(xx - X0, yy - Y0)
    ring = np.argwhere((d >= 4.0) & (d <= 7.0))
    rng = np.random.default_rng(7307)
    sel = ring[rng.choice(len(ring), 40, replace=False)]
    mask = np.zeros_like(bad)
    mask[sel[:, 0], sel[:, 1]] = True
    base_img, base_var = img.copy(), var.copy()
    base_img[mask] = 12.0
    base_var[mask] = 1.0
    ref = _phot(fn, base_img, base_var, mask)
    alt_img, alt_var = img.copy(), var.copy()
    alt_img[mask] = garbage
    alt_var[mask] = garbage if np.isfinite(garbage) and garbage > 0 else 1.0
    got = _phot(fn, alt_img, alt_var, mask)
    assert np.isfinite(ref["flux"])
    for key in KEYS + ("n_sky",):
        assert got[key] == ref[key] or (np.isnan(got[key]) and np.isnan(ref[key])), key


@pytest.mark.parametrize("fn", PHOTOMETRY)
@pytest.mark.parametrize("value", [0.0, 1e6, -1e6, np.nan])
def test_a_masked_pixel_in_the_aperture_makes_the_flux_missing_whatever_it_holds(fn, value):
    """The rule 'no bad data in the flux without anyone knowing': a flagged pixel on the target refuses the measurement (NaN), whatever value is stored
    there, and the count of bad pixels says why."""
    img, var, bad = noisy_stamp(7308)
    img, bad = img.copy(), bad.copy()
    img[20, 20] = value
    bad[20, 20] = True
    out = _phot(fn, img, var, bad)
    assert np.isnan(out["flux"]) and np.isnan(out["flux_err"]) and out["n_bad"] >= 1


@pytest.mark.parametrize("fn", PHOTOMETRY)
def test_unmasked_nonfinite_pixels_on_the_target_also_refuse_the_measurement(fn):
    img, var, bad = noisy_stamp(7309)
    for arr_name in ("image", "variance"):
        i2, v2 = img.copy(), var.copy()
        (i2 if arr_name == "image" else v2)[19, 20] = np.nan
        assert np.isnan(_phot(fn, i2, v2, bad)["flux"])


def test_flagging_a_bright_sky_pixel_equals_replacing_it_by_the_median_free_neighbours():
    """Flagging an outlier in the annulus gives the flux of a stamp where that pixel never existed: removing the pixel (mask) and removing its effect
    by a third route (setting the pixel to the annulus' own median does not change the median much) must agree to the sky level of one pixel. We
    assert the weaker, justified statement: the flux with the bright pixel flagged equals the flux of the stamp without the bright pixel."""
    img, var, bad = noisy_stamp(7310, with_neighbour=False)
    clean = img.copy()
    spiked = img.copy()
    spiked[20 + 4, 20] = 1e5                                           # inside the annulus (about 4.3 px from the target)
    masked = bad.copy()
    masked[24, 20] = True
    a = _phot(compare.photometry_v2, spiked, var, masked)
    b = _phot(compare.photometry_v2, clean, var, masked)
    assert a["flux"] == b["flux"] and a["flux_err"] == b["flux_err"] and a["sky"] == b["sky"]
    unmasked = _phot(compare.photometry_v2, spiked, var, bad)
    assert unmasked["flux"] != a["flux"] or unmasked["n_neighbours"] != 0


@pytest.mark.parametrize("fn", PHOTOMETRY)
@pytest.mark.parametrize("spike", [1e3, 1e5, -1e5])
def test_one_hot_or_cold_pixel_in_the_sky_annulus_does_not_move_the_flux(fn, spike):
    """The sky is a MEDIAN (module comment: stars in the annulus must not pull the sky up). Replacing one unflagged annulus pixel by +-1e3 .. 1e5
    changes the median by at most the spacing of the order statistics (a fraction of the noise), so the flux moves by far less than 13 pixels x
    1 sigma; a mean-based sky would move it by about 13 x spike / n_sky. We use a stamp without the extra neighbour so only the spike is added."""
    img, var, bad = noisy_stamp(7317, with_neighbour=False)
    ref = _phot(fn, img, var, bad)
    spiked = img.copy()
    spiked[int(Y0), int(X0) + 5] = spike                       # about 5 px east of the target: inside the 4-7 px annulus
    got = _phot(fn, spiked, var, bad)
    assert abs(got["flux"] - ref["flux"]) < 6.0 and abs(got["sky"] - ref["sky"]) < 0.5


# ---------------------------------------------------------------- aperture weights, centroids

def test_aperture_weights_total_the_disc_area_and_share_the_symmetries():
    """The weight of a pixel is the fraction of it inside the disc: the total is pi r^2 (to the sub-sampling accuracy, 0.5%), every weight is in
    [0, 1], and integer translation / mirror / quarter turn move the weights with the pixels."""
    n = 31
    w = compare.aperture_weights((n, n), 15.37, 14.81, 2.0)
    assert w.sum() == pytest.approx(np.pi * 4.0, rel=5e-3) and w.min() >= 0.0 and w.max() <= 1.0
    w2 = compare.aperture_weights((n + 10, n + 10), 15.37 + 5, 14.81 + 3, 2.0)
    assert np.allclose(w2[3:3 + n, 5:5 + n], w, atol=1e-12) and np.isclose(w2.sum(), w.sum())
    for k, flip in ((1, False), (2, False), (3, False), (0, True), (1, True)):
        (tw,), x, y = dihedral([w], 15.37, 14.81, k, flip)
        assert np.allclose(compare.aperture_weights((n, n), x, y, 2.0), tw, atol=1e-12)


@pytest.mark.parametrize("dx,dy", [(0, 0), (1, 0), (0, -2), (3, 2)])
def test_centroids_follow_an_integer_translation_of_the_star(dx, dy):
    """Moving the star by whole pixels moves both centroids by exactly those pixels (compare.centroid, light-weighted; compare.gaussian_centroid,
    the pixel-integrated Gaussian fit), on a stamp with noise that moves with the star (the noise is added after the shift of the window)."""
    n = 41
    rng = np.random.default_rng(7311)
    noise = rng.normal(0.0, 0.5, (n, n))
    yy, xx = np.mgrid[0:n, 0:n].astype(float)

    # Gaussian star on a fixed noise background, centred at (cx, cy).
    def stamp(cx, cy):
        s = 1.3
        return 10.0 + noise + 400.0 * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * s * s)) / (2 * np.pi * s * s)

    bad, var = np.zeros((n, n), bool), np.full((n, n), 0.25)
    cx, cy = 20.2, 19.7
    a = compare.centroid(stamp(cx, cy), bad, 20.0, 20.0)
    b = compare.centroid(stamp(cx + dx, cy + dy), bad, 20.0 + dx, 20.0 + dy)
    assert b[0] - a[0] == pytest.approx(dx, abs=0.05) and b[1] - a[1] == pytest.approx(dy, abs=0.05)
    ga = compare.gaussian_centroid(stamp(cx, cy), var, bad, 20.0, 20.0, sigma=1.3)
    gb = compare.gaussian_centroid(stamp(cx + dx, cy + dy), var, bad, 20.0 + dx, 20.0 + dy, sigma=1.3)
    assert ga["ok"] and gb["ok"]
    assert gb["x"] - ga["x"] == pytest.approx(dx, abs=0.05) and gb["y"] - ga["y"] == pytest.approx(dy, abs=0.05)
    assert abs(ga["x"] - cx) < 0.1 and abs(ga["y"] - cy) < 0.1                      # and the fit finds the injected centre


# ---------------------------------------------------------------- PSF fit

# Gaussian PSF model sampled at the given oversampling.
def _gaussian_epsf(ovs=5, size=33, sigma_native=1.0):
    c = (size - 1) / 2
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    g = np.exp(-((xx - c) ** 2 + (yy - c) ** 2) / (2 * (sigma_native * ovs) ** 2))
    return {"psf": g / g.sum(), "ovs": ovs}


# Simulated star stamp built from the Gaussian PSF model plus noise.
def _fit_stamp(seed, n=31, x=15.4, y=14.7, amp=500.0, bkg=8.0, sigma=1.0):
    epsf = _gaussian_epsf()
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:n, 0:n].astype(float)
    model = amp * psf_photometry.render(epsf["psf"], epsf["ovs"], x, y, xx, yy) + bkg
    return model + rng.normal(0.0, sigma, (n, n)), np.full((n, n), sigma ** 2), np.zeros((n, n), bool), epsf


def test_psf_fit_scales_with_the_image_and_is_offset_free_for_the_amplitude():
    """Weighted linear least squares: image x s, variance x s^2 give amplitude, its error and the background x s and the same chi2; adding a constant to
    the image moves only the fitted background; scaling only the variance (var_scale = k) leaves the amplitude and multiplies its error by sqrt(k)."""
    img, var, bad, epsf = _fit_stamp(7312)
    ref = psf_photometry.fit(img, var, bad, 15.4, 14.7, epsf)
    assert ref["ok"] and ref["amp"] == pytest.approx(500.0, rel=0.05)
    for s in (0.01, 3.0, 1e4):
        g = psf_photometry.fit(s * img, s * s * var, bad, 15.4, 14.7, epsf)
        assert g["amp"] == pytest.approx(s * ref["amp"], rel=1e-9) and g["amp_err"] == pytest.approx(s * ref["amp_err"], rel=1e-9)
        assert g["bkg"] == pytest.approx(s * ref["bkg"], rel=1e-9, abs=1e-9) and g["chi2_red"] == pytest.approx(ref["chi2_red"], rel=1e-9)
    g = psf_photometry.fit(img + 77.0, var, bad, 15.4, 14.7, epsf)
    assert g["amp"] == pytest.approx(ref["amp"], rel=1e-9) and g["bkg"] == pytest.approx(ref["bkg"] + 77.0, abs=1e-8)
    g = psf_photometry.fit(img, var, bad, 15.4, 14.7, epsf, var_scale=4.0)
    assert g["amp"] == pytest.approx(ref["amp"], rel=1e-12) and g["amp_err"] == pytest.approx(2.0 * ref["amp_err"], rel=1e-9)


def test_psf_fit_is_linear_in_the_data():
    """For a fixed position and fixed variance the fitted amplitude is a linear functional of the pixels: amp(a + b) = amp(a) + amp(b) and
    amp(c a) = c amp(a), also with a different seed for the second image."""
    i1, var, bad, epsf = _fit_stamp(7313)
    i2, _, _, _ = _fit_stamp(7314, amp=120.0, bkg=3.0)
    f = lambda im: psf_photometry.fit(im, var, bad, 15.4, 14.7, epsf)["amp"]
    assert f(i1 + i2) == pytest.approx(f(i1) + f(i2), rel=1e-9) and f(-2.5 * i1) == pytest.approx(-2.5 * f(i1), rel=1e-9)


def test_psf_fit_translation_and_masks():
    """Translating the stamp inside a larger frame with the star leaves the fit unchanged; what is stored under flagged pixels outside the PSF core
    does not matter; a flagged pixel in the core refuses the fit."""
    img, var, bad, epsf = _fit_stamp(7315)
    ref = psf_photometry.fit(img, var, bad, 15.4, 14.7, epsf)
    bi, bv, bb = embed([img, var, bad], 7, 5, big=47, fill_seed=3)
    got = psf_photometry.fit(bi, bv, bb, 15.4 + 7, 14.7 + 5, epsf)
    assert got["amp"] == pytest.approx(ref["amp"], rel=1e-9) and got["amp_err"] == pytest.approx(ref["amp_err"], rel=1e-9)
    m = bad.copy()
    m[10, 10] = m[11, 20] = m[19, 9] = True                                        # all more than 1.5 px from (15.4, 14.7)
    a = psf_photometry.fit(np.where(m, 5.0, img), var, m, 15.4, 14.7, epsf)
    b = psf_photometry.fit(np.where(m, -1e9, img), np.where(m, np.nan, var), m, 15.4, 14.7, epsf)
    assert a["amp"] == b["amp"] and a["amp_err"] == b["amp_err"] and a["dof"] == b["dof"]
    core = bad.copy()
    core[15, 15] = True
    assert psf_photometry.fit(img, var, core, 15.4, 14.7, epsf)["ok"] is False


def test_psf_fit_symmetries_of_the_square():
    """A circular ePSF is symmetric, so the 8 symmetries of the stamp with the target moved give the same amplitude (the cubic spline of the table is
    symmetric to ~1e-6 relative)."""
    img, var, bad, epsf = _fit_stamp(7316)
    ref = psf_photometry.fit(img, var, bad, 15.4, 14.7, epsf)["amp"]
    for k in range(4):
        for flip in (False, True):
            (ti, tv, tb), x, y = dihedral([img, var, bad], 15.4, 14.7, k, flip)
            assert psf_photometry.fit(ti, tv, tb, x, y, epsf)["amp"] == pytest.approx(ref, rel=1e-5)


def test_psf_compare_swap_inverts_the_ratio_and_negates_the_significance():
    """psf_photometry.compare(fa, fb): swapping the epochs negates the significance, keeps the error and inverts the ratio (for positive amplitudes)."""
    fa, fb = {"amp": 10.0, "amp_err": 1.0}, {"amp": 14.0, "amp_err": 2.0}
    ab, ba = psf_photometry.compare(fa, fb), psf_photometry.compare(fb, fa)
    assert ab["sig"] == pytest.approx(-ba["sig"]) and ab["err"] == ba["err"] and ab["ratio"] * ba["ratio"] == pytest.approx(1.0)

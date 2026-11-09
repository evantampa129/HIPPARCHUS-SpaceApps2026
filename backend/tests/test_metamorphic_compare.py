"""Metamorphic tests of compare.compare and compare.compatibility on SIMULATED epochs.

Direction convention of the pipeline (read from compare.compare and verified numerically before asserting): compare(a, b) puts b on a's pixel grid
and reports delta_flux = flux_b - flux_a, significance = delta_flux / hypot(err_a, err_b), flux_ratio = flux_b / flux_a, dt_days = mjd_b - mjd_a and
the centroid shift of b relative to a. Therefore, when a and b share ONE pixel grid (the reprojection is then the identity), swapping a and b
  * negates delta_flux, significance, dt_days and the centroid shift, exactly (to float round-off);
  * keeps delta_flux_err, |significance|, `changed` and the verdict;
  * inverts flux_ratio.
When the two grids differ the swap is NOT an exact symmetry, because b is resampled onto a's grid with a bilinear kernel that smooths the stars (the
aperture flux of the resampled image is lower, see test_native_photometry.py); we therefore do not assert antisymmetry there, only that both
directions agree on the SIGN of a large real change and on the verdict.
Flux-unit changes: image x s and variance x s^2 leave the significance, `changed` and the ratio unchanged and scale delta_flux by s. A rescaling of
the wavelength unit (um -> nm) leaves the compatibility verdict unchanged because the rule |dlambda| <= 0.5 min(bandwidth) is scale-free.
Existing tests (test_compare.py, test_compat.py) use two real fixtures and the stacked-reprojection identity; they do not exercise the swap, the unit
rescaling, or randomised compatibility inputs.
"""

import numpy as np
import pytest
from hipparchus import compare, quality
from metamorphic_helpers import make_epoch, make_wcs, noisy_stamp

N = 41


# Build a pair of noisy stamps, on the same grid or on a shifted and rotated one.
def _pair(seed=8101, amp_a=300.0, amp_b=420.0, same_grid=True, **kw):
    ia, va, _ = noisy_stamp(seed, n=N, x=20.0, y=20.0, amp=amp_a, with_neighbour=False)
    ib, vb, _ = noisy_stamp(seed + 1, n=N, x=20.0, y=20.0, amp=amp_b, with_neighbour=False)
    wb = make_wcs(76.956, 30.401, N) if same_grid else make_wcs(76.956, 30.401, N, shift=(0.4, -0.3), rot_deg=5.0)
    return make_epoch("A", 60000.0, ia, va, **kw), make_epoch("B", 60100.0, ib, vb, wcs=wb, **kw)


def test_swapping_the_epochs_negates_the_difference_and_keeps_the_significance_magnitude():
    a, b = _pair()
    ab, ba = compare.compare(a, b), compare.compare(b, a)
    assert ab["verdict"]["comparable"] and ba["verdict"]["comparable"]
    assert ab["delta_flux"] == pytest.approx(ab["flux_b"]["flux"] - ab["flux_a"]["flux"], rel=1e-12) and ab["delta_flux"] > 0     # the convention: b minus a
    assert ab["significance"] > 5 and ba["significance"] < -5
    assert ba["delta_flux"] == pytest.approx(-ab["delta_flux"], rel=1e-8)
    assert ba["significance"] == pytest.approx(-ab["significance"], rel=1e-8)
    assert ba["delta_flux_err"] == pytest.approx(ab["delta_flux_err"], rel=1e-10) and ab["changed"] == ba["changed"] is True
    assert ba["dt_days"] == -ab["dt_days"] == -100.0
    assert ab["flux_ratio"] * ba["flux_ratio"] == pytest.approx(1.0, rel=1e-8)
    for k in ("dra", "ddec"):
        assert ba["centroid_shift_arcsec"][k] == pytest.approx(-ab["centroid_shift_arcsec"][k], abs=1e-6)
    assert ba["centroid_shift_arcsec"]["total"] == pytest.approx(ab["centroid_shift_arcsec"]["total"], abs=1e-6)
    assert (ab["lambda_a_um"], ab["lambda_b_um"]) == (ba["lambda_b_um"], ba["lambda_a_um"])


@pytest.mark.parametrize("seed", [8110, 8111, 8112, 8113])
def test_swap_antisymmetry_on_random_noise_realisations(seed):
    """Seeds 8110-8113: the same statements on four independent noise realisations with the amplitude of b drawn from the seed (a brightening, no
    change and a fading are all covered)."""
    amp_b = [150.0, 300.0, 330.0, 600.0][seed - 8110]
    a, b = _pair(seed, 300.0, amp_b)
    ab, ba = compare.compare(a, b), compare.compare(b, a)
    assert ba["significance"] == pytest.approx(-ab["significance"], rel=1e-8, abs=1e-10)
    assert abs(ba["significance"]) == pytest.approx(abs(ab["significance"]), rel=1e-8, abs=1e-10)
    assert ab["changed"] == ba["changed"]
    assert ab["max_abs_z"] == pytest.approx(ba["max_abs_z"], rel=1e-6)


def test_an_epoch_against_itself_shows_exactly_no_change():
    a, _ = _pair()
    r = compare.compare(a, a)
    assert abs(r["delta_flux"]) < 1e-9 and abs(r["significance"]) < 1e-9 and r["changed"] is False and r["flux_ratio"] == pytest.approx(1.0, abs=1e-12)


def test_with_different_grids_both_directions_agree_on_the_sign_and_the_verdict():
    """Different pointings and rotation: the swap is not exactly antisymmetric (resampling loss), but a 40% brightening is a positive change from a to
    b and a negative one from b to a, flagged in both, and the comparison is not refused either way."""
    a, b = _pair(same_grid=False, amp_b=420.0)
    ab, ba = compare.compare(a, b), compare.compare(b, a)
    assert ab["verdict"]["comparable"] and ba["verdict"]["comparable"]
    assert ab["significance"] > 5 > -5 > ba["significance"] and ab["changed"] and ba["changed"]


@pytest.mark.parametrize("s", [0.01, 7.0, 1e5])
def test_a_flux_unit_change_leaves_the_significance_and_the_ratio_alone(s):
    """Image x s and variance x s^2 (MJy/sr -> another unit): significance, ratio, `changed`, max |z| invariant; delta_flux and its error scale with s."""
    a, b = _pair()
    sa = make_epoch("A", a.mjd, s * a.image, s * s * a.variance)
    sb = make_epoch("B", b.mjd, s * b.image, s * s * b.variance, wcs=b.wcs)
    r, q = compare.compare(a, b), compare.compare(sa, sb)
    assert q["significance"] == pytest.approx(r["significance"], rel=1e-7) and q["flux_ratio"] == pytest.approx(r["flux_ratio"], rel=1e-9)
    assert q["delta_flux"] == pytest.approx(s * r["delta_flux"], rel=1e-8) and q["delta_flux_err"] == pytest.approx(s * r["delta_flux_err"], rel=1e-8)
    assert q["changed"] == r["changed"] and q["max_abs_z"] == pytest.approx(r["max_abs_z"], rel=1e-6)


def test_adding_a_constant_sky_to_one_epoch_changes_nothing():
    """Each flux has its own local sky removed, so a different zodiacal residual in b (a constant) is not a change."""
    a, b = _pair()
    r = compare.compare(a, b)
    q = compare.compare(a, make_epoch("B", b.mjd, b.image + 123.0, b.variance, wcs=b.wcs))
    assert q["delta_flux"] == pytest.approx(r["delta_flux"], abs=1e-6) and q["significance"] == pytest.approx(r["significance"], rel=1e-8)


def test_a_flagged_aperture_pixel_refuses_in_both_directions_whatever_it_holds():
    """Refusal is symmetric: a bad pixel on the target in either epoch gives 'aperture_invalid' for compare(a, b) and compare(b, a), and the values
    under the flag do not matter."""
    for which in (0, 1):
        for value in (0.0, 1e9, np.nan):
            a, b = _pair()
            e = (a, b)[which]
            e.bad[20, 20] = True
            e.image[20, 20] = value
            for x, y in ((a, b), (b, a)):
                r = compare.compare(x, y)
                assert r["verdict"]["comparable"] is False and r["verdict"]["codes"] == ["aperture_invalid"] and "delta_flux" not in r


# ---------------------------------------------------------------- compatibility

# Epoch with random wavelength, detector and date unless they are given; can carry a reject issue.
def _random_epoch(rng, obs, det=None, wl=None, bw=None, mjd=None, reject=False):
    n = 5
    issues = [quality.Issue("flagged_pixels", "reject", "pixels flagged")] if reject else []
    return make_epoch(obs, float(mjd if mjd is not None else rng.uniform(60000, 60400)), np.zeros((n, n)), np.ones((n, n)), wl=float(wl if wl is not None else rng.uniform(0.8, 4.9)),
                      bw=float(bw if bw is not None else rng.uniform(0.01, 0.2)), det=int(det if det is not None else rng.integers(1, 7)), issues=issues)


# Yield random epoch pairs, mostly on the same detector and sometimes far apart in time.
def _random_pairs(seed, count):
    rng = np.random.default_rng(seed)
    for _ in range(count):
        a = _random_epoch(rng, "A", det=int(rng.integers(1, 3)))
        b = _random_epoch(rng, "B", det=a.detector if rng.random() < 0.8 else None, wl=a.wavelength_um + rng.normal(0, 0.03),
                          mjd=a.mjd + (rng.uniform(-0.8, 0.8) if rng.random() < 0.3 else rng.uniform(-300, 300)), reject=rng.random() < 0.1)
        yield a, b


def test_compatibility_is_symmetric_in_the_two_epochs():
    """Seed 8120, 1500 random pairs. The question 'may these two exposures be compared?' does not depend on which is called a: the verdict, its kind and
    the set of reason codes are symmetric (the order of reasons follows the order of the epochs, so we compare sets)."""
    kinds = set()
    for a, b in _random_pairs(8120, 1500):
        v, w = compare.compatibility(a, b), compare.compatibility(b, a)
        assert (v.comparable, v.kind) == (w.comparable, w.kind) and sorted(v.codes) == sorted(w.codes) and len(v.reasons) == len(w.reasons)
        kinds.add(v.kind)
    assert kinds == {"comparison", "null_test", "refused"}                  # the random draw covers every outcome


def test_refused_pairs_stay_refused_under_a_change_of_wavelength_unit_and_of_time_origin():
    """Seed 8121. Wavelengths and bandwidths x k (um -> nm, k = 1000; or x 0.001) leave the rule dlambda <= 0.5 min(bandwidth) unchanged, and moving
    both MJDs by a constant leaves the 'same visit' test (|dt| < 0.5 d) unchanged: verdict kind and codes are invariant. (The pairs are drawn such that
    no |dlambda| lies within 1e-9 relative of the limit, where the float rounding of the product could matter; the boundary is tested separately.)"""
    refused = 0
    for a, b in _random_pairs(8121, 800):
        v = compare.compatibility(a, b)
        limit = compare.MAX_DLAMBDA_FRACTION * min(a.bandwidth_um, b.bandwidth_um)
        if abs(abs(a.wavelength_um - b.wavelength_um) - limit) < 1e-9 * limit:
            continue
        for k in (1000.0, 1e-3):
            a2 = make_epoch("A", a.mjd + 777.0, a.image, a.variance, wl=a.wavelength_um * k, bw=a.bandwidth_um * k, det=a.detector, issues=a.issues)
            b2 = make_epoch("B", b.mjd + 777.0, b.image, b.variance, wl=b.wavelength_um * k, bw=b.bandwidth_um * k, det=b.detector, issues=b.issues)
            w = compare.compatibility(a2, b2)
            assert (w.comparable, w.kind, sorted(w.codes)) == (v.comparable, v.kind, sorted(v.codes))
        refused += not v.comparable
    assert refused > 100


@pytest.mark.parametrize("bw_a,bw_b", [(0.0625, 0.0625), (0.0625, 0.125), (0.125, 0.0625)])
def test_the_half_channel_boundary_uses_the_narrower_channel_and_is_inclusive(bw_a, bw_b):
    """The limit is 0.5 x the NARROWER bandwidth, and a shift exactly at the limit is allowed (the rule refuses only dlambda > limit). All numbers
    are dyadic (exact in binary), so 'exactly at the limit' is exact: compatible at the limit, refused 2^-45 beyond it, in either order and sign."""
    limit = 0.5 * min(bw_a, bw_b)
    eps = 2.0 ** -45
    rng = np.random.default_rng(8122)
    a = _random_epoch(rng, "A", det=1, wl=2.0, bw=bw_a, mjd=60000.0)
    for dl, ok in ((limit, True), (limit + eps, False), (-limit, True), (-(limit + eps), False), (0.0, True)):
        b = _random_epoch(rng, "B", det=1, wl=2.0 + dl, bw=bw_b, mjd=60100.0)
        assert abs(b.wavelength_um - a.wavelength_um) == abs(dl)                      # exact in binary: the draw is the intended shift
        for x, y in ((a, b), (b, a)):
            assert compare.compatibility(x, y).comparable is ok


def test_compatibility_kind_depends_on_the_time_separation_only_through_its_magnitude():
    """|dt| < 0.5 d is a null test, otherwise a comparison, whichever epoch is later; a rejected epoch or different detectors refuse regardless."""
    rng = np.random.default_rng(8123)
    a = _random_epoch(rng, "A", det=1, wl=1.5, bw=0.05, mjd=60000.0)
    for dt, kind in ((0.0, "null_test"), (0.49, "null_test"), (-0.49, "null_test"), (0.5, "comparison"), (-0.5, "comparison"), (200.0, "comparison")):
        b = _random_epoch(rng, "B", det=1, wl=1.5, bw=0.05, mjd=60000.0 + dt)
        assert compare.compatibility(a, b).kind == kind == compare.compatibility(b, a).kind
    c = _random_epoch(rng, "C", det=2, wl=1.5, bw=0.05, mjd=60100.0)
    assert not compare.compatibility(a, c).comparable and "different_detector" in compare.compatibility(c, a).codes
    r = _random_epoch(rng, "R", det=1, wl=1.5, bw=0.05, mjd=60100.0, reject=True)
    assert not compare.compatibility(a, r).comparable and not compare.compatibility(r, a).comparable and "flagged_pixels" in compare.compatibility(r, a).codes

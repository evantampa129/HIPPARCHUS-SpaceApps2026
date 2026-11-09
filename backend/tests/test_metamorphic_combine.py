"""Metamorphic tests of combine_ops.combine, of the /combine router built on it, and of spectrum_coadd.coadd. Everything is SIMULATED.

Invariants and their justification:
  * Sum/mean over a SET of epochs does not depend on the order in which they are listed (commutativity and associativity of addition; the float
    sum order changes, so equality is to 1e-12 relative).
  * The inverse-variance co-add is the maximum-likelihood weighted mean: c = sum(v_i / s_i) / sum(1 / s_i), var = 1 / sum(1 / s_i). Scaling every
    variance by k > 0 leaves c unchanged and scales var by k (the weights are only RELATIVE). An affine change v -> a v + b of every image gives
    a c + b with variance a^2 var.
  * A masked pixel contributes nothing: its stored values are irrelevant, and the result equals the co-add of the other layers at that pixel.
  * Differences are antisymmetric: A - B = -(B - A), with the same variance; adding the same image C to both leaves A - B unchanged.
  * The binned spectrum is a weighted mean per bin: invariant under the order of the points, the position of a point INSIDE its bin, a joint unit
    change of wavelength and bin width, and scales as expected with flux and error (flux x s, error x s, chi2_red unchanged; errors x k: flux
    unchanged, error x k, chi2_red / k^2; n identical copies of a point: same mean, error / sqrt(n)).
Existing tests (test_combine_ops.py, test_spectrum_coadd.py, test_api_combine*.py) check hand-computed examples, the refusals, determinism and the
router contract; they do not check permutation, variance/affine scaling, mask-value independence, antisymmetry, or the bin invariances.
"""

import itertools
import math

import numpy as np
import pytest
from hipparchus import combine_ops as co
from hipparchus import spectrum_coadd as sc

SHAPE = (9, 11)


# Random image layers with noise, some NaN pixels and some flagged pixels.
def _layers(seed, n=4, nan_frac=0.05, bad_frac=0.1, shape=SHAPE):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        img = rng.normal(50.0, 10.0, shape)
        var = rng.uniform(0.5, 6.0, shape)
        bad = rng.random(shape) < bad_frac
        img[rng.random(shape) < nan_frac] = np.nan
        out.append(co.Layer(img, var, bad))
    return out


# Check that two combine results agree in result, variance and pixel counts.
def _same(c1, c2, rtol=1e-12):
    np.testing.assert_allclose(c1.result, c2.result, rtol=rtol, atol=1e-12, equal_nan=True)
    np.testing.assert_allclose(c1.variance, c2.variance, rtol=rtol, atol=1e-12, equal_nan=True)
    assert (c1.n_used == c2.n_used).all()


# ---------------------------------------------------------------- permutation

@pytest.mark.parametrize("op,weights", [("sum", "ivar"), ("sum", "none"), ("sum", "auto"), ("mean", "auto")])
def test_the_combination_does_not_depend_on_the_order_of_the_epochs(op, weights):
    """Seed 9101, all 24 orderings of 4 layers with random masks and NaNs: same result, variance and n_used."""
    layers = _layers(9101)
    ref = co.combine(layers, op, weights, "none")
    for perm in itertools.permutations(range(4)):
        _same(co.combine([layers[i] for i in perm], op, weights, "none"), ref)


def test_permutation_invariance_with_three_to_six_epochs_and_min_valid():
    """Seeds 9102-9105: more layers and the min_valid threshold (a pixel with fewer valid layers is NaN, and which pixels they are does not depend on
    the order)."""
    for seed, n in zip(range(9102, 9106), (3, 4, 5, 6)):
        layers = _layers(seed, n=n, bad_frac=0.3)
        rng = np.random.default_rng(seed)
        order = list(rng.permutation(n))
        for op in ("sum", "mean"):
            for mv in (1, 2, n):
                _same(co.combine([layers[i] for i in order], op, "auto", "none", min_valid=mv), co.combine(layers, op, "auto", "none", min_valid=mv))


# ---------------------------------------------------------------- analytic weighted mean

def test_the_inverse_variance_coadd_is_the_analytic_weighted_mean():
    """Seed 9106. c = sum(v/s) / sum(1/s) and var = 1/sum(1/s), computed here with plain loops over valid layers (NOT with the vectorised code of the
    module), on random layers with masks and NaNs; pixels with no valid layer are NaN."""
    layers = _layers(9106, n=5, bad_frac=0.25)
    c = co.combine(layers, "sum", "ivar", "none")
    for iy, ix in itertools.product(range(SHAPE[0]), range(SHAPE[1])):
        num = den = 0.0
        n = 0
        for L in layers:
            if not L.bad[iy, ix] and math.isfinite(L.image[iy, ix]):
                num += L.image[iy, ix] / L.variance[iy, ix]
                den += 1.0 / L.variance[iy, ix]
                n += 1
        assert c.n_used[iy, ix] == n
        if n:
            assert c.result[iy, ix] == pytest.approx(num / den, rel=1e-12) and c.variance[iy, ix] == pytest.approx(1.0 / den, rel=1e-12)
        else:
            assert math.isnan(c.result[iy, ix])


@pytest.mark.parametrize("k", [1e-6, 0.37, 2.0, 1e4])
def test_scaling_all_variances_by_k_keeps_the_mean_and_scales_its_variance(k):
    """Weights are relative: variance x k leaves the weighted mean unchanged (1e-12) and multiplies the co-added variance by k."""
    layers = _layers(9107, n=4)
    ref = co.combine(layers, "sum", "ivar", "none")
    scaled = [co.Layer(L.image, L.variance * k, L.bad) for L in layers]
    got = co.combine(scaled, "sum", "ivar", "none")
    np.testing.assert_allclose(got.result, ref.result, rtol=1e-12, equal_nan=True)
    np.testing.assert_allclose(got.variance, k * ref.variance, rtol=1e-12, equal_nan=True)
    m, m2 = co.combine(layers, "mean", "auto", "none"), co.combine(scaled, "mean", "auto", "none")
    np.testing.assert_allclose(m2.result, m.result, rtol=1e-12, equal_nan=True)
    np.testing.assert_allclose(m2.variance, k * m.variance, rtol=1e-12, equal_nan=True)


@pytest.mark.parametrize("a,b", [(2.5, 0.0), (1.0, -300.0), (-1.0, 12.0), (1e-3, 1e3)])
def test_an_affine_change_of_every_image_changes_the_coadd_the_same_way(a, b):
    """v -> a v + b with variance a^2 s (a change of unit and zero point) maps the co-add to a c + b and its variance to a^2 var (weights unchanged)."""
    layers = _layers(9108)
    ref = co.combine(layers, "sum", "ivar", "none")
    mapped = [co.Layer(a * L.image + b, a * a * L.variance, L.bad) for L in layers]
    got = co.combine(mapped, "sum", "ivar", "none")
    np.testing.assert_allclose(got.result, a * ref.result + b, rtol=1e-9, atol=1e-9 * (1 + abs(b)), equal_nan=True)
    np.testing.assert_allclose(got.variance, a * a * ref.variance, rtol=1e-12, equal_nan=True)


def test_equal_variances_make_the_weighted_coadd_the_mean():
    layers = _layers(9109, n=4, nan_frac=0.0, bad_frac=0.0)
    flat = [co.Layer(L.image, np.full(SHAPE, 3.0), L.bad) for L in layers]
    s, m = co.combine(flat, "sum", "ivar", "none"), co.combine(flat, "mean", "auto", "none")
    np.testing.assert_allclose(s.result, m.result, rtol=1e-12)
    np.testing.assert_allclose(s.variance, m.variance, rtol=1e-12)
    np.testing.assert_allclose(s.variance, 3.0 / 4, rtol=1e-12)


def test_plain_sum_is_the_sum_of_pixels_and_of_variances():
    layers = _layers(9110, nan_frac=0.0, bad_frac=0.0)
    c = co.combine(layers, "sum", "none", "none")
    np.testing.assert_allclose(c.result, sum(L.image for L in layers), rtol=1e-12)
    np.testing.assert_allclose(c.variance, sum(L.variance for L in layers), rtol=1e-12)


# ---------------------------------------------------------------- masks

@pytest.mark.parametrize("op,weights", [("sum", "ivar"), ("sum", "none"), ("mean", "auto"), ("difference", "auto"), ("significance", "auto")])
@pytest.mark.filterwarnings("ignore:invalid value encountered")
@pytest.mark.parametrize("garbage", [0.0, -1e30, np.nan, np.inf])
def test_values_under_the_mask_never_matter(op, weights, garbage):
    """Seed 9111. Every pixel flagged in a layer is excluded: replacing the stored image there by anything (even NaN/inf) and the variance by anything
    positive or NaN gives bit-identical output, for every operation (including the median background, which is taken over valid pixels only)."""
    n = 2 if op in ("difference", "significance") else 4
    layers = _layers(9111, n=n, nan_frac=0.0, bad_frac=0.2)
    alt = []
    for L in layers:
        img, var = L.image.copy(), L.variance.copy()
        img[L.bad] = garbage
        var[L.bad] = np.nan if not np.isfinite(garbage) else 7.0
        alt.append(co.Layer(img, var, L.bad))
    a, b = co.combine(layers, op, weights, "median"), co.combine(alt, op, weights, "median")
    np.testing.assert_array_equal(a.result, b.result)
    np.testing.assert_array_equal(a.variance, b.variance)
    assert (a.n_used == b.n_used).all() and a.background_levels == b.background_levels


def test_masking_a_layer_at_a_pixel_equals_dropping_that_layer_there():
    """The result at a masked pixel is the co-add of the remaining layers at that pixel (checked layer by layer)."""
    layers = _layers(9112, n=4, nan_frac=0.0, bad_frac=0.0)
    full = co.combine(layers, "sum", "ivar", "none")
    for drop in range(4):
        masked = [co.Layer(L.image, L.variance, L.bad.copy()) for L in layers]
        masked[drop].bad[3, 4] = True
        rest = co.combine([L for i, L in enumerate(layers) if i != drop], "sum", "ivar", "none")
        got = co.combine(masked, "sum", "ivar", "none")
        assert got.result[3, 4] == pytest.approx(rest.result[3, 4], rel=1e-12) and got.variance[3, 4] == pytest.approx(rest.variance[3, 4], rel=1e-12)
        assert got.n_used[3, 4] == 3 and full.n_used[3, 4] == 4
        np.testing.assert_allclose(np.delete(got.result.ravel(), 3 * SHAPE[1] + 4), np.delete(full.result.ravel(), 3 * SHAPE[1] + 4), rtol=1e-12)


def test_min_valid_makes_exactly_the_pixels_with_too_few_layers_missing():
    layers = _layers(9113, n=4, bad_frac=0.35)
    base = co.combine(layers, "mean", "auto", "none")
    for mv in (1, 2, 3, 4):
        c = co.combine(layers, "mean", "auto", "none", min_valid=mv)
        assert (np.isnan(c.result) == (base.n_used < mv)).all()


# ---------------------------------------------------------------- difference and significance

def test_difference_and_significance_are_antisymmetric_under_swapping_the_layers():
    """Seed 9114. d = (A - bA) - (B - bB): swapping gives -d with the same variance, background levels swapped, significance negated."""
    A, B = _layers(9114, n=2, bad_frac=0.15)
    for bg in ("none", "median"):
        d, e = co.combine([A, B], "difference", "auto", bg), co.combine([B, A], "difference", "auto", bg)
        np.testing.assert_allclose(e.result, -d.result, rtol=1e-12, equal_nan=True)
        np.testing.assert_allclose(e.variance, d.variance, rtol=1e-12, equal_nan=True)
        assert e.background_levels == d.background_levels[::-1]
        z, y = co.combine([A, B], "significance", "auto", bg), co.combine([B, A], "significance", "auto", bg)
        np.testing.assert_allclose(y.result, -z.result, rtol=1e-12, equal_nan=True)


def test_adding_the_same_image_to_both_layers_leaves_the_difference_unchanged():
    A, B = _layers(9115, n=2, nan_frac=0.0, bad_frac=0.0)
    C = np.random.default_rng(9115).normal(0, 30, SHAPE)
    d = co.combine([A, B], "difference", "auto", "none")
    d2 = co.combine([co.Layer(A.image + C, A.variance, A.bad), co.Layer(B.image + C, B.variance, B.bad)], "difference", "auto", "none")
    np.testing.assert_allclose(d2.result, d.result, atol=1e-10)


def test_robust_sigma_is_equivariant_and_blind_to_outliers():
    """1.4826 MAD: sigma(a x + b) = |a| sigma(x), invariant to order and to NaN/inf entries, near the standard deviation of a large normal sample (seed
    9116, 1%), and not moved by a few huge outliers."""
    x = np.random.default_rng(9116).normal(3.0, 2.0, 20001)
    s = co.robust_sigma(x)
    assert s == pytest.approx(2.0, rel=0.02)
    for a, b in ((3.0, 0.0), (-2.0, 99.0), (1e-4, -1.0)):
        assert co.robust_sigma(a * x + b) == pytest.approx(abs(a) * s, rel=1e-9)
    assert co.robust_sigma(np.random.default_rng(1).permutation(x)) == pytest.approx(s, rel=1e-12)
    assert co.robust_sigma(np.concatenate([x, [np.nan, np.inf, -np.inf]])) == s
    y = x.copy()
    y[:5] = 1e9
    assert co.robust_sigma(y) == pytest.approx(s, rel=1e-3)
    assert co.robust_sigma([np.nan]) is None


# ---------------------------------------------------------------- spectrum co-add

# Build one spectrum point with matching flux and flux in mJy.
def pt(obs, lam, f, e, mjd=60000.0, det="SPHEREx-D1", bw=0.02, n_pix=13, sr=1e-11):
    return {"obs_id": obs, "detector": det, "mjd": mjd, "wavelength_um": lam, "bandwidth_um": bw, "usable": True, "measured": True, "reasons": [],
            "flux": f, "flux_err": e, "n_pix": n_pix, "flux_mjy": f * sr * 1e9, "flux_err_mjy": e * sr * 1e9}


# Random points whose wavelengths sit well inside their bins.
def _points(seed, n=60, bin_um=0.05, dets=("SPHEREx-D1", "SPHEREx-D2")):
    """Points whose wavelengths sit well inside their bins (fraction 0.1-0.9 of the bin), so no point is near an edge."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        k = int(rng.integers(20, 40))
        lam = (k + float(rng.uniform(0.1, 0.9))) * bin_um
        out.append(pt(f"p{i}", lam, float(rng.normal(10, 3)), float(rng.uniform(0.5, 2.5)), mjd=60000.0 + i, det=dets[i % len(dets)]))
    return out


# Index the result's bins by detector and lower wavelength edge.
def _bins(res):
    return {(b["detector"], round(b["lambda_lo_um"], 9)): b for b in res["bins"]}


# Check that two results have the same bins and numerically close values in every listed field.
def _bins_close(r1, r2, keys=("flux", "flux_err", "chi2_red", "flux_mjy", "flux_err_mjy", "chi2_red_mjy", "lambda_um"), rtol=1e-10):
    b1, b2 = _bins(r1), _bins(r2)
    assert b1.keys() == b2.keys()
    for k in b1:
        assert b1[k]["n"] == b2[k]["n"] and sorted(b1[k]["obs_ids"]) == sorted(b2[k]["obs_ids"])
        for key in keys:
            x, y = b1[k][key], b2[k][key]
            assert (x is None and y is None) or x == pytest.approx(y, rel=rtol, abs=1e-12), (k, key, x, y)


def test_spectrum_coadd_does_not_depend_on_the_order_of_the_points():
    """Seed 9120: five random shuffles of 60 points over two detectors give the same bins (the order of obs_ids inside a bin follows the input)."""
    pts = _points(9120)
    ref = sc.coadd(pts, bin_um=0.05)
    rng = np.random.default_rng(9120)
    for _ in range(5):
        _bins_close(sc.coadd([pts[i] for i in rng.permutation(len(pts))], bin_um=0.05), ref)


def test_a_point_moving_inside_its_bin_changes_only_the_mean_wavelength():
    """Bins are [k w, (k + 1) w): the flux and error of a bin depend on which points fall in it, not on where inside. Moving every point to another
    place inside its own bin keeps every flux, error and chi2; the bin edges and the mean wavelength stay inside the bin."""
    pts = _points(9121)
    rng = np.random.default_rng(9121)
    moved = []
    for p in pts:
        k = math.floor(p["wavelength_um"] / 0.05)
        moved.append({**p, "wavelength_um": (k + float(rng.uniform(0.05, 0.95))) * 0.05})
    ref, got = sc.coadd(pts, bin_um=0.05), sc.coadd(moved, bin_um=0.05)
    _bins_close(got, ref, keys=("flux", "flux_err", "chi2_red", "flux_mjy", "flux_err_mjy"))
    for b in got["bins"]:
        assert b["lambda_lo_um"] <= b["lambda_um"] < b["lambda_hi_um"] and b["lambda_hi_um"] - b["lambda_lo_um"] == pytest.approx(0.05)


def test_a_joint_change_of_wavelength_unit_and_bin_width_gives_the_same_bins():
    """um -> nm: wavelengths and the bin width x 1000 (or x 0.001): the same points fall in the same bins (no point is near an edge by construction),
    fluxes and errors are identical, the mean wavelength and the edges scale by the factor."""
    pts = _points(9122)
    ref = sc.coadd(pts, bin_um=0.05)
    for k in (1000.0, 1e-3):
        scaled = [{**p, "wavelength_um": p["wavelength_um"] * k} for p in pts]
        got = sc.coadd(scaled, bin_um=0.05 * k)
        assert len(got["bins"]) == len(ref["bins"]) and got["n_empty_bins"] == ref["n_empty_bins"]
        for a, b in zip(sorted(got["bins"], key=lambda r: (r["detector"], r["lambda_lo_um"])), sorted(ref["bins"], key=lambda r: (r["detector"], r["lambda_lo_um"]))):
            assert a["flux"] == pytest.approx(b["flux"], rel=1e-10) and a["flux_err"] == pytest.approx(b["flux_err"], rel=1e-10) and a["n"] == b["n"]
            assert a["lambda_um"] == pytest.approx(k * b["lambda_um"], rel=1e-9) and a["lambda_lo_um"] == pytest.approx(k * b["lambda_lo_um"], rel=1e-9)


@pytest.mark.parametrize("lam,k", [(1.0, 4), (1.2499999999, 4), (1.25, 5), (1.5, 6), (0.0, 0), (0.2499999999, 0), (0.25, 1)])
def test_bin_edges_are_closed_on_the_left_and_open_on_the_right(lam, k):
    """A point exactly on an edge belongs to the bin that STARTS there ([k w, (k+1) w)), with w = 0.25 (exact in binary): no off-by-one."""
    (b,) = sc.coadd([pt("x", lam, 1.0, 1.0)], bin_um=0.25)["bins"]
    assert (b["lambda_lo_um"], b["lambda_hi_um"]) == (k * 0.25, (k + 1) * 0.25)


def test_a_single_point_is_returned_unchanged():
    """One point in a bin: the weighted mean is the point, its error is its own error, its wavelength is its wavelength, there is no chi2."""
    for lam, f, e in ((1.234, 5.5, 0.25), (3.9, -2.0, 4.0), (0.8, 0.0, 1e-3)):
        (b,) = sc.coadd([pt("x", lam, f, e)], bin_um=0.1)["bins"]
        assert b["flux"] == pytest.approx(f, rel=1e-14, abs=1e-300) and b["flux_err"] == pytest.approx(e, rel=1e-14) and b["lambda_um"] == pytest.approx(lam, rel=1e-14)
        assert b["chi2_red"] is None and b["n"] == 1


def test_flux_and_error_scalings_of_the_binned_mean():
    """Flux x s and error x s: flux x s, error x s, chi2_red unchanged. Errors x k alone: flux unchanged, error x k, chi2_red / k^2. A constant added
    to every flux: mean + c, error and chi2_red unchanged (weights untouched)."""
    pts = _points(9123, dets=("SPHEREx-D1",))
    ref = sc.coadd(pts, bin_um=0.05)
    mod = lambda f: [pt(p["obs_id"], p["wavelength_um"], *f(p["flux"], p["flux_err"]), mjd=p["mjd"], det=p["detector"]) for p in pts]
    b1, b2, b3 = (_bins(sc.coadd(mod(f), bin_um=0.05)) for f in (lambda f, e: (3.0 * f, 3.0 * e), lambda f, e: (f, 2.0 * e), lambda f, e: (f + 100.0, e)))
    for key, r in _bins(ref).items():
        assert b1[key]["flux"] == pytest.approx(3 * r["flux"], rel=1e-9) and b1[key]["flux_err"] == pytest.approx(3 * r["flux_err"], rel=1e-9)
        assert b2[key]["flux"] == pytest.approx(r["flux"], rel=1e-10) and b2[key]["flux_err"] == pytest.approx(2 * r["flux_err"], rel=1e-10)
        assert b3[key]["flux"] == pytest.approx(r["flux"] + 100.0, rel=1e-10) and b3[key]["flux_err"] == pytest.approx(r["flux_err"], rel=1e-10)
        for c, (num, den) in ((b1, (1, 1)), (b2, (1, 4)), (b3, (1, 1))):
            if r["chi2_red"] is not None:
                assert c[key]["chi2_red"] == pytest.approx(r["chi2_red"] * num / den, rel=1e-8)


@pytest.mark.parametrize("n", [2, 3, 7])
def test_n_identical_exposures_give_the_same_mean_and_an_error_smaller_by_sqrt_n(n):
    """Averaging n copies of the same measurement (independent noise assumed by the formula): mean unchanged, error / sqrt(n), chi2_red = 0."""
    base = pt("a", 1.1, 7.0, 0.5)
    (b,) = sc.coadd([{**base, "obs_id": f"c{i}"} for i in range(n)], bin_um=0.1)["bins"]
    assert b["flux"] == pytest.approx(7.0, rel=1e-12) and b["flux_err"] == pytest.approx(0.5 / math.sqrt(n), rel=1e-12) and b["chi2_red"] == pytest.approx(0.0, abs=1e-20)


def test_detectors_do_not_mix_so_splitting_the_input_by_detector_gives_the_union_of_the_bins():
    pts = _points(9124)
    both = sc.coadd(pts, bin_um=0.05)
    d1 = sc.coadd([p for p in pts if p["detector"] == "SPHEREx-D1"], bin_um=0.05)
    d2 = sc.coadd([p for p in pts if p["detector"] == "SPHEREx-D2"], bin_um=0.05)
    assert len(both["bins"]) == len(d1["bins"]) + len(d2["bins"])
    _bins_close(both, {"bins": d1["bins"] + d2["bins"]})


def test_the_time_window_is_the_same_as_removing_the_points_outside_it():
    pts = _points(9125)
    win = sc.coadd(pts, bin_um=0.05, mjd_min=60010.0, mjd_max=60040.0)
    sub = sc.coadd([p for p in pts if 60010.0 <= p["mjd"] <= 60040.0], bin_um=0.05)
    _bins_close(win, sub)
    assert win["n_used"] == sub["n_used"] and len(win["excluded"]) == len(pts) - sub["n_used"]


@pytest.mark.parametrize("fluxes,errors", [([10.0, 14.0], [1.0, 2.0]), ([5.0, 5.0, 5.0], [1.0, 1.0, 1.0]), ([1.0, 2.0, 4.0, 8.0], [0.5, 0.5, 1.0, 2.0])])
def test_chi2_red_is_the_weighted_scatter_per_degree_of_freedom(fluxes, errors):
    """chi2_red = sum w (f - F)^2 / (n - 1) with w = 1/e^2 and F the weighted mean, evaluated here from the definition (n - 1 degrees of freedom: one
    parameter, the mean, is fitted). A set of identical fluxes has chi2_red = 0."""
    (b,) = sc.coadd([pt(f"p{i}", 1.101, f, e) for i, (f, e) in enumerate(zip(fluxes, errors))], bin_um=0.1)["bins"]
    w = [1.0 / e ** 2 for e in errors]
    mean = sum(wi * f for wi, f in zip(w, fluxes)) / sum(w)
    want = sum(wi * (f - mean) ** 2 for wi, f in zip(w, fluxes)) / (len(fluxes) - 1)
    assert b["chi2_red"] == pytest.approx(want, rel=1e-12, abs=1e-15)


@pytest.mark.parametrize("ca,cb", [(0.0, 50.0), (-30.0, 7.0), (1e3, -1e3)])
def test_the_median_background_removes_each_layers_own_constant_offset(ca, cb):
    """With background='median' every layer has its own sky level removed, so a constant added to either layer (a different zodiacal residual per epoch)
    does not change the difference or the significance: d(A + ca, B + cb) = d(A, B)."""
    A, B = _layers(9117, n=2, nan_frac=0.0, bad_frac=0.1)
    ref = co.combine([A, B], "difference", "auto", "median")
    got = co.combine([co.Layer(A.image + ca, A.variance, A.bad), co.Layer(B.image + cb, B.variance, B.bad)], "difference", "auto", "median")
    np.testing.assert_allclose(got.result, ref.result, atol=1e-9, equal_nan=True)
    assert got.background_levels[0] == pytest.approx(ref.background_levels[0] + ca, abs=1e-9) and got.background_levels[1] == pytest.approx(ref.background_levels[1] + cb, abs=1e-9)

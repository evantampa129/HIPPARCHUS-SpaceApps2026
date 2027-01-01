"""combine_ops against arrays computed by hand (no network, no files)."""

import numpy as np
import pytest
from hipparchus import combine_ops as co

A = np.array([[10.0, 20.0], [30.0, 40.0]])
B = np.array([[12.0, 18.0], [30.0, 44.0]])
SA = np.array([[1.0, 1.0], [4.0, 4.0]])
SB = np.array([[1.0, 4.0], [4.0, 1.0]])
NOBAD = np.zeros((2, 2), bool)


# Make a combine layer from image, variance and bad-pixel lists.
def L(img, var, bad=NOBAD):
    return co.Layer(np.array(img, float), np.array(var, float), np.array(bad, bool))


def test_inverse_variance_coadd_matches_hand_computation():
    # weights 1/s: (0,0) 1,1 -> 11, var 1/2; (0,1) 1,.25 -> (20+4.5)/1.25 = 19.6, var .8; (1,0) .25,.25 -> 30, var 2; (1,1) .25,1 -> (10+44)/1.25 = 43.2, var .8
    c = co.combine([L(A, SA), L(B, SB)], "sum")
    assert c.weights_used == "ivar"
    np.testing.assert_allclose(c.result, [[11.0, 19.6], [30.0, 43.2]], rtol=1e-12)
    np.testing.assert_allclose(c.variance, [[0.5, 0.8], [2.0, 0.8]], rtol=1e-12)
    assert (c.n_used == 2).all() and c.valid.all()


def test_mean_and_plain_sum():
    m = co.combine([L(A, SA), L(B, SB)], "mean")
    np.testing.assert_allclose(m.result, [[11.0, 19.0], [30.0, 42.0]])
    np.testing.assert_allclose(m.variance, [[0.5, 1.25], [2.0, 1.25]])            # (sA + sB) / 4
    s = co.combine([L(A, SA), L(B, SB)], "sum", weights="none")
    np.testing.assert_allclose(s.result, [[22.0, 38.0], [60.0, 84.0]])
    np.testing.assert_allclose(s.variance, [[2.0, 5.0], [8.0, 5.0]])
    assert s.weights_used == "none"


def test_difference_and_significance_without_background():
    d = co.combine([L(A, SA), L(B, SB)], "difference", background="none")
    np.testing.assert_allclose(d.result, [[-2.0, 2.0], [0.0, -4.0]])
    np.testing.assert_allclose(d.variance, [[2.0, 5.0], [8.0, 5.0]])
    z = co.combine([L(A, SA), L(B, SB)], "significance", background="none")
    np.testing.assert_allclose(z.result, [[-2 / np.sqrt(2), 2 / np.sqrt(5)], [0.0, -4 / np.sqrt(5)]])


def test_median_background_is_removed_from_each_layer():
    # median(A) = 25, median(B) = (18 + 30) / 2 = 24: d = (A - 25) - (B - 24) = A - B - 1
    d = co.combine([L(A, SA), L(B, SB)], "difference", background="median")
    np.testing.assert_allclose(d.result, [[-3.0, 1.0], [-1.0, -5.0]])
    assert d.background_levels == [25.0, 24.0]


def test_masks_and_nonfinite_pixels_are_excluded_and_counted():
    bad_a = np.array([[False, True], [False, False]])
    b = B.copy()
    b[1, 0] = np.nan
    la, lb = L(A, SA, bad_a), L(b, SB)
    d = co.combine([la, lb], "difference", background="none")
    assert np.isnan(d.result[0, 1]) and np.isnan(d.result[1, 0])
    assert d.result[0, 0] == -2.0 and d.result[1, 1] == -4.0
    np.testing.assert_array_equal(d.n_used, [[2, 1], [1, 2]])
    assert d.valid.sum() == 2
    # the mean keeps the pixels that one layer still covers: (0,1) is B alone (18, var 4), (1,0) is A alone (30, var 4)
    m = co.combine([la, lb], "mean")
    np.testing.assert_allclose(m.result, [[11.0, 18.0], [30.0, 42.0]])
    assert m.variance[0, 1] == 4.0 and m.variance[1, 0] == 4.0
    # requiring both layers turns those two pixels invalid
    both = co.combine([la, lb], "mean", min_valid=2)
    assert both.valid.sum() == 2
    # the median background of a masked layer uses its valid pixels only: A -> median(10, 30, 40) = 30, B -> median(12, 18, 44) = 18
    dm = co.combine([la, lb], "difference", background="median")
    assert dm.background_levels == [30.0, 18.0]


def test_inf_and_zero_variance():
    a = A.copy()
    a[0, 0] = np.inf
    c = co.combine([L(a, SA), L(B, SB)], "sum")
    assert c.result[0, 0] == 12.0 and c.n_used[0, 0] == 1             # only B contributes there
    v = SA.copy()
    v[0, 0] = 0.0                                                      # a zero variance would give an infinite weight
    c2 = co.combine([L(A, v), L(B, SB)], "sum", weights="ivar")
    assert c2.result[0, 0] == 12.0
    # auto falls back to the plain sum when a usable pixel has no usable variance, and says so
    c3 = co.combine([L(A, v), L(B, SB)], "sum")
    assert c3.weights_used == "none" and c3.notes and c3.result[0, 0] == 22.0


def test_unknown_variance_makes_the_result_variance_unknown_not_zero():
    v = SA.copy()
    v[1, 1] = np.nan
    m = co.combine([L(A, v), L(B, SB)], "mean")
    assert np.isnan(m.variance[1, 1]) and m.result[1, 1] == 42.0


def test_determinism():
    r1 = co.combine([L(A, SA), L(B, SB)], "sum")
    r2 = co.combine([L(A, SA), L(B, SB)], "sum")
    assert r1.result.tobytes() == r2.result.tobytes() and r1.variance.tobytes() == r2.variance.tobytes()


def test_refusals():
    two = [L(A, SA), L(B, SB)]
    with pytest.raises(co.CombineError, match="exactly two"):
        co.combine(two + [L(A, SA)], "difference")
    with pytest.raises(co.CombineError, match="at least two"):
        co.combine(two[:1], "sum")
    with pytest.raises(co.CombineError, match="unknown operation"):
        co.combine(two, "product")
    with pytest.raises(co.CombineError, match="one pixel grid"):
        co.combine([L(A, SA), L(np.zeros((3, 3)), np.ones((3, 3)), np.zeros((3, 3), bool))], "sum")
    with pytest.raises(co.CombineError, match="min_valid"):
        co.combine(two, "sum", min_valid=3)
    with pytest.raises(co.CombineError):
        co.combine([], "sum")


def test_stats_and_robust_sigma_ignore_a_bright_outlier():
    assert co.robust_sigma([1, 2, 3, 4, 1000, np.nan]) == pytest.approx(1.4826 * 1.0)   # median 3, |dev| = 2,1,0,1,997 -> MAD 1
    assert co.robust_sigma([np.nan]) is None
    c = co.combine([L(A, SA), L(B, SB)], "significance", background="none")
    s = co.summary_stats(c)
    assert s["n_pixels"] == 4 and s["n_valid"] == 4 and s["valid_fraction"] == 1.0 and s["max_abs_z"] == pytest.approx(4 / np.sqrt(5))


def test_noise_only_significance_has_unit_robust_scatter():
    rng = np.random.default_rng(7)
    n = 200
    sig = 2.0
    a = rng.normal(5.0, sig, (n, n))
    b = rng.normal(5.0, sig, (n, n))
    v = np.full((n, n), sig ** 2)
    z = co.combine([L(a, v, np.zeros((n, n), bool)), L(b, v, np.zeros((n, n), bool))], "significance", background="median")
    assert co.summary_stats(z)["robust_sigma"] == pytest.approx(1.0, abs=0.03)

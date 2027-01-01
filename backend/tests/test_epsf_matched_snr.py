"""Injections at an equal expected S/N (version 2 of the ePSF study): every source here is SIMULATED."""

import numpy as np
import pytest
from hipparchus import validation as V
from test_epsf_injection import _real_pair

K = 0.0013  # MJy/sr, the size of the fitted shot-noise slope


# Run the matched-S/N injection for four variants (Gaussian and ePSF, each with the flag off and on), one seeded generator per variant.
def _run(a, b, bp, levels, pos, seed=0):
    variants = {"g0": ("gaussian", False), "g1": ("gaussian", True), "e0": ("epsf", False), "e1": ("epsf", True)}
    rngs = {n: np.random.default_rng([seed, i]) for i, n in enumerate(variants)}
    return V.matched_snr_injection(a, b, bp, levels, pos, variants, K, rngs)


# The first six test positions on the image of the first epoch.
def _positions(a):
    return V.test_positions(a.image.shape, a.x, a.y)[:6]


def test_expected_snr_reaches_the_label_and_error_grows_with_shot_variance():
    a, b, bp = _real_pair()
    out = _run(a, b, bp, (5, 8), _positions(a))
    assert out["e1"], "no position produced a row"
    for name in out:
        assert all(r["simulated"] is True for r in out[name])
    for r in out["e1"] + out["g1"]:
        # after the fixed-point steps the ratio aperture flux / updated error equals the label
        assert r["snr_expected_achieved"] == pytest.approx(r["snr_expected_target"], rel=0.01)
        assert r["err_updated"] >= r["err_baseline"]
    for r in out["e0"] + out["g0"]:
        # Without source noise the variance plane is unchanged and the published convention applies. The
        # error still moves by about 1e-5 (relative) because the source leaks into the sky annulus.
        assert r["err_updated"] == pytest.approx(r["err_baseline"], rel=1e-3)
        assert r["snr_expected_achieved"] == pytest.approx(r["snr_expected_target"], rel=1e-3)
    # a brighter source adds more shot variance
    lo = [r["err_updated"] / r["err_baseline"] for r in out["e1"] if r["snr_expected_target"] == 5]
    hi = [r["err_updated"] / r["err_baseline"] for r in out["e1"] if r["snr_expected_target"] == 8]
    assert np.mean(hi) >= np.mean(lo)


def test_same_aperture_flux_but_ePSF_carries_more_total_flux_and_inputs_untouched():
    a, b, bp = _real_pair()
    img, var = b.image.copy(), b.variance.copy()
    out = _run(a, b, bp, (6,), _positions(a))
    assert np.array_equal(b.image, img) and np.array_equal(b.variance, var)
    g = {(r["x"], r["y"]): r for r in out["g0"]}
    e = {(r["x"], r["y"]): r for r in out["e0"]}
    common = set(g) & set(e)
    assert common
    for k in common:
        assert g[k]["injected_aperture_flux"] == pytest.approx(e[k]["injected_aperture_flux"], rel=1e-9)
        assert 0.9 < e[k]["aperture_fraction"] < 1.0
        assert e[k]["injected_total_flux"] >= e[k]["injected_aperture_flux"]


def test_deterministic_for_equal_seeds_and_different_for_different_seeds():
    a, b, bp = _real_pair()
    pos = _positions(a)
    s1 = [r["significance"] for r in _run(a, b, bp, (5,), pos, seed=3)["e1"]]
    s2 = [r["significance"] for r in _run(a, b, bp, (5,), pos, seed=3)["e1"]]
    s3 = [r["significance"] for r in _run(a, b, bp, (5,), pos, seed=4)["e1"]]
    assert s1 == s2 and s1 != s3

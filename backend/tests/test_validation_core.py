"""Core behaviour of hipparchus.validation on synthetic pairs (engineering checks only)."""
import numpy as np

from hipparchus import validation as V


def _pair(shape=(60, 60), seed=0, sigma=1.0):
    # We build a flat-sky pair with known Gaussian noise so the null spread is predictable.
    rng = np.random.default_rng(seed)
    var = np.full(shape, sigma ** 2)
    arr = {"a": rng.normal(0, sigma, shape), "a_var": var.copy(), "a_bad": np.zeros(shape, bool),
           "b": rng.normal(0, sigma, shape), "b_var": var.copy(), "bad": np.zeros(shape, bool)}
    return {"_arrays": arr}


def test_positions_respect_edges_and_separation():
    pos = V.test_positions((60, 60), 30, 30)
    assert pos
    for x, y in pos:
        assert (x - 30) ** 2 + (y - 30) ** 2 >= (V.APERTURE_PX + V.SKY_OUTER) ** 2
        assert V.APERTURE_PX + 1 <= x < 60 - (V.APERTURE_PX + 1)


def test_clean_flags_masked_and_nonfinite_pixels():
    arr = _pair()["_arrays"]
    assert V._clean(arr, 30, 30)
    arr["bad"][30, 30] = True
    assert not V._clean(arr, 30, 30)
    arr["bad"][30, 30] = False
    arr["b"][31, 30] = np.nan
    assert not V._clean(arr, 30, 30)


def test_null_summary_empty_and_values():
    assert V.null_summary([]) == {"n": 0}
    s = V.null_summary(np.random.default_rng(1).normal(size=2000))
    assert s["n"] == 2000 and abs(s["mean"]) < 0.1 and 0.9 < s["robust_std"] < 1.1
    assert 0 <= s["frac_abs_over_5"] <= s["frac_abs_over_3"] <= 1


def test_null_test_returns_finite_values():
    z = V.null_test(_pair(), 5, 5)
    assert len(z) > 10 and np.isfinite(z).all()


def test_gaussian_star_total_flux():
    img = V.gaussian_star((41, 41), 20, 20, 3.0, 100.0)
    assert abs(img.sum() - 100.0) < 0.5
    assert np.unravel_index(img.argmax(), img.shape) == (20, 20)


def test_injection_recovery_increases_with_snr_and_is_simulated():
    trials = V.injection_recovery(_pair(), 5, 5, 3.0, snr_levels=(1, 15))
    assert trials and all(t["simulated"] for t in trials)
    curve = V.recovery_curve(trials)
    assert [c["snr_injected"] for c in curve] == [1, 15]
    assert curve[1]["recovered_fraction"] > curve[0]["recovered_fraction"]


def test_fwhm_px_fallback():
    class E:  # minimal epoch stand-in
        psf_fwhm_arcsec = float("nan")
    assert V.fwhm_px(E()) == V.DEFAULT_FWHM_PX
    E.psf_fwhm_arcsec = 6.15 * 2
    assert abs(V.fwhm_px(E()) - 2.0) < 1e-9


def test_add_shot_noise_does_not_modify_input_and_ignores_negatives():
    sig = np.array([[-5.0, 0.0], [100.0, 400.0]])
    keep = sig.copy()
    noise, var = V.add_shot_noise(sig, 2.0, np.random.default_rng(0))
    assert (sig == keep).all()
    assert var[0, 0] == 0 and noise[0, 0] == 0 and var[1, 1] == 800.0


def test_cluster_bootstrap_interval_contains_mean_and_is_reproducible():
    v = np.r_[np.zeros(20), np.ones(20) * 2]
    c = np.r_[np.zeros(20, int), np.ones(20, int)]
    a = V.cluster_bootstrap(v, c, n_boot=500, seed=3)
    assert a == V.cluster_bootstrap(v, c, n_boot=500, seed=3)
    assert 0.0 <= a[0] <= a[1] <= 2.0

"""ePSF injection with shot noise: every injected source here is SIMULATED."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from hipparchus import validation as V

ROOT = Path(__file__).resolve().parents[2]


# A normalised oversampled Gaussian stamp, used as a stand-in for the ePSF.
def _gauss_epsf(fwhm_px=1.5, ovs=5, n=33):
    s = fwhm_px / 2.3548 * ovs
    y, x = np.mgrid[0:n, 0:n] - (n - 1) / 2
    g = np.exp(-(x ** 2 + y ** 2) / (2 * s ** 2))
    return g / g.sum()


@pytest.mark.parametrize("phase", [(0.0, 0.0), (0.3, -0.2), (-0.45, 0.4)])
def test_unit_stamp_integrates_to_one_and_scales(phase):
    psf = _gauss_epsf()
    x, y = 30.0 + phase[0], 31.0 + phase[1]
    stamp = V.epsf_unit_stamp(psf, 5, (61, 61), x, y)
    assert stamp.sum() == pytest.approx(1.0, abs=1e-3)  # normalised by native_sum, far from the edges
    assert (7.5 * stamp).sum() == pytest.approx(7.5, abs=1e-2)
    # the peak sits in the pixel that holds the star
    assert np.unravel_index(np.argmax(stamp), stamp.shape) == (int(round(y)), int(round(x)))


def test_shot_noise_variance_scales_with_signal_and_input_untouched():
    rng = np.random.default_rng(1)
    signal = np.full((200, 200), 4.0)
    signal[:, :100] = 1.0
    keep = signal.copy()
    noise, var = V.add_shot_noise(signal, 0.01, rng)
    assert np.array_equal(signal, keep)  # not mutated
    assert var[0, 0] == pytest.approx(0.01) and var[0, -1] == pytest.approx(0.04)
    lo, hi = noise[:, :100].var(), noise[:, 100:].var()
    assert lo == pytest.approx(0.01, rel=0.08) and hi == pytest.approx(0.04, rel=0.08)
    assert hi / lo == pytest.approx(4.0, rel=0.15)
    # zero scale: exactly no noise; negative signal gets none
    n0, v0 = V.add_shot_noise(signal, 0.0, rng)
    assert not n0.any() and not v0.any()
    n1, v1 = V.add_shot_noise(-signal, 0.5, rng)
    assert not n1.any() and not v1.any()


def test_cluster_bootstrap_toy():
    # Two clusters: all ones and all zeros. Resampling clusters gives means 0, 0.5 or 1,
    # so the interval must span the whole [0, 1]; a naive per-value bootstrap would not.
    vals = np.array([1] * 50 + [0] * 50, float)
    lab = np.array(["a"] * 50 + ["b"] * 50)
    lo, hi = V.cluster_bootstrap(vals, lab, n_boot=500, seed=3)
    assert (lo, hi) == (0.0, 1.0)
    # Many mixed clusters: interval brackets the mean and is narrower
    rng = np.random.default_rng(0)
    lab2 = np.repeat(np.arange(40), 5)
    v2 = (rng.random(200) < 0.4).astype(float)
    lo2, hi2 = V.cluster_bootstrap(v2, lab2, n_boot=500, seed=3)
    assert lo2 < v2.mean() < hi2 and hi2 - lo2 < 0.35
    # deterministic for a fixed seed
    assert V.cluster_bootstrap(v2, lab2, 500, 3) == [lo2, hi2]


def _real_pair():
    """A comparable real pair from the retained benchmark, or skip."""
    cache = ROOT / "data" / "cache" / "benchmark"
    if not (cache / "results" / "p330e.json").exists() or not (cache / "cutouts").exists():
        pytest.skip("benchmark cutout cache not present (needs data/cache/benchmark)")
    sys.path.insert(0, str(ROOT / "backend" / "scripts"))
    try:
        from run_epsf_injection import load_epochs_paths
    except Exception as e:  # pragma: no cover
        pytest.skip(f"script helpers unavailable: {e}")
    r = json.loads((cache / "results" / "p330e.json").read_text())
    eps = load_epochs_paths(r)
    for c in r["comparisons"]:
        if c["a"] in eps and c["b"] in eps:
            (a, _), (b, bp) = eps[c["a"]], eps[c["b"]]
            if V.epsf_injection_recovery(a, b, (5,), np.random.default_rng(0), b_path=bp, shot_scale=0.0013):
                return a, b, bp
    pytest.skip("no comparable cached pair")


def test_epsf_injection_flags_inputs_and_shot_noise_on_real_pair():
    a, b, bp = _real_pair()
    img, var, aimg = b.image.copy(), b.variance.copy(), a.image.copy()
    rows = V.epsf_injection_recovery(a, b, (5, 12), np.random.default_rng(5), b_path=bp, shot_scale=0.0013)
    assert rows and all(r["simulated"] is True for r in rows)
    assert np.array_equal(b.image, img) and np.array_equal(b.variance, var) and np.array_equal(a.image, aimg)
    # different shot-noise draws give different significances; no shot noise is deterministic
    r1 = V.epsf_injection_recovery(a, b, (12,), np.random.default_rng(6), b_path=bp, shot_scale=0.0013)
    r2 = V.epsf_injection_recovery(a, b, (12,), np.random.default_rng(7), b_path=bp, shot_scale=0.0013)
    assert [r["significance"] for r in r1] != [r["significance"] for r in r2]
    n1 = V.epsf_injection_recovery(a, b, (12,), np.random.default_rng(1), b_path=bp, shot_scale=0.0)
    n2 = V.epsf_injection_recovery(a, b, (12,), np.random.default_rng(2), b_path=bp, shot_scale=0.0)
    assert [r["significance"] for r in n1] == [r["significance"] for r in n2]
    assert all(r["simulated"] for r in n1 + r1 + r2)


def test_estimate_shot_scale_recovers_known_slope():
    from astropy.io import fits
    rng = np.random.default_rng(2)
    im = rng.uniform(0, 5, (40, 40))
    var = 1e-4 + 0.002 * im
    h = fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(im, name="IMAGE"), fits.ImageHDU(var, name="VARIANCE"),
                      fits.ImageHDU(np.zeros((40, 40), int), name="FLAGS")])
    f = V.estimate_shot_scale(h)
    assert f["k"] == pytest.approx(0.002, rel=1e-6) and f["corr"] > 0.99

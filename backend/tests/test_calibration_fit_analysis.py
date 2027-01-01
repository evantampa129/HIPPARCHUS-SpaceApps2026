"""The estimator behind the experimental uncertainty floor, checked on synthetic data with a known answer, and the holdout guard."""
import json

import numpy as np
import pytest
from scripts import analyze_calibration_fit as A


# Draw n synthetic flux pairs with a true extra scatter f_true.
def _sample(f_true, n=20000, seed=0):
    rng = np.random.default_rng(seed)
    fa = rng.uniform(5, 200, n)
    fb = fa * rng.normal(1, 0.01, n)
    e = np.sqrt(fa) * 0.3                                        # formal error of the pair
    d = rng.normal(0, np.sqrt(e ** 2 + f_true ** 2 * (fa ** 2 + fb ** 2)))
    return d, e, fa, fb


@pytest.mark.parametrize("f_true", [0.01, 0.03, 0.08])
def test_robust_floor_recovers_a_known_fractional_floor(f_true):
    d, e, fa, fb = _sample(f_true)
    assert A.robust_floor(d, e, fa, fb) == pytest.approx(f_true, rel=0.08)      # robust-scale estimator, 20,000 pairs


def test_robust_floor_is_zero_when_the_nominal_errors_are_already_large_enough():
    rng = np.random.default_rng(1)
    e = np.full(5000, 2.0)
    d = rng.normal(0, 1.0, 5000)                                 # nominal errors overstate the scatter: scale about 0.5
    assert A.robust_floor(d, e, np.full(5000, 50.0), np.full(5000, 50.0)) == 0.0


def test_robust_floor_ignores_a_few_wild_outliers():
    d, e, fa, fb = _sample(0.03, n=5000, seed=2)
    clean = A.robust_floor(d, e, fa, fb)
    d2 = d.copy(); d2[:25] = 1e6                                 # 0.5% outliers
    assert A.robust_floor(d2, e, fa, fb) == pytest.approx(clean, rel=0.05)


@pytest.mark.parametrize("names", [["fit", "reserved"], ["unregistered"]])
def test_fit_stars_refuses_invalid_membership(tmp_path, monkeypatch, names):
    monkeypatch.setattr(A, "BENCH", tmp_path)
    (tmp_path / "calibration_photometric_feasibility.json").write_text(json.dumps({"fit": {"feasible_names": names}}))
    (tmp_path / "calibration_coverage_v3.json").write_text(json.dumps({"proposed_split": {"fit": ["fit"], "holdout": ["reserved"]}}))
    with pytest.raises(ValueError, match="registered fit split"):
        A.fit_stars()


@pytest.mark.skipif(not (A.BENCH / "calibration_coverage_v3.json").exists(),
                    reason="calibration_coverage_v3.json is git-ignored (names protected stars); absent in a clean clone")
def test_the_fit_star_list_never_contains_a_protected_holdout_star():
    split = json.loads((A.BENCH / "calibration_coverage_v3.json").read_text())["proposed_split"]
    stars = A.fit_stars()
    assert len(stars) == 7 and not set(stars) & set(split["holdout"])
    assert set(stars) <= set(split["fit"])


FX = __import__("pathlib").Path(__file__).parent / "fixtures"


def test_reprojected_fields_match_the_real_compare_output_schema():
    """Regression for the first analysis run, which read the wrong keys and silently evaluated no reprojected comparison."""
    from hipparchus import compare, quality
    a = quality.load(str(FX / "rwaur_d1_2025.fits"), "2025W36_1A_0233_3", 76.956, 30.401)
    b = quality.load(str(FX / "rwaur_d1_2026.fits"), "2026W37_1A_0234_3", 76.956, 30.401)
    full = compare.compare(a, b)
    got = A.reprojected_fields(full)
    assert set(got) == {"dflux_reproj", "err_reproj", "flux_b_reproj"}
    assert got["dflux_reproj"] == full["delta_flux"] and got["err_reproj"] == full["delta_flux_err"] and got["flux_b_reproj"] == full["flux_b"]["flux"]
    assert all(np.isfinite(v) for v in got.values()) and got["err_reproj"] > 0
    # a refused pair has no reprojected comparison: the helper returns nothing instead of failing
    refused = compare.compare(a, __import__("dataclasses").replace(b, detector=a.detector + 1))
    assert A.reprojected_fields(refused) == {}

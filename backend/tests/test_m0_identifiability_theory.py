"""Tests of the structural / practical identifiability algebra (SYNTHETIC; no real calibration data)."""
import numpy as np
import pytest
from hipparchus import m0_identifiability_theory as T


# A synthetic design with stars at random positions whose wavelength follows the y position plus a small scatter.
def design(n_stars=3, n=24, seed=0, resid=0.00077):
    rng = np.random.default_rng(seed)
    star, lam, x, y = [], [], [], []
    for s in range(n_stars):
        yy = rng.uniform(0, 2000, n)
        star += [f"s{s}"] * n
        y += list(yy)
        x += list(rng.uniform(0, 2000, n))
        lam += list(1.12 + T.LAMBDA_PER_Y * yy + rng.normal(0, resid, n))
    return {"star": np.array(star), "lam": np.array(lam), "x": np.array(x), "y": np.array(y), "e_rel": np.full(n_stars * n, 0.01)}


def test_information_report_orthogonal_and_singular():
    ok = T.information_report(np.diag([4.0, 1.0, 9.0]), ["a", "b", "c"])
    assert ok["identifiable"] and ok["condition_number_scaled"] == pytest.approx(1.0)
    v = np.array([1.0, 1.0, 0.0])
    sing = T.information_report(np.outer(v, v) + np.diag([0, 0, 1.0]), ["a", "b", "c"])
    assert not sing["identifiable"] and sing["rank"] == 2
    assert sing["null_or_near_null_directions"][0]["loadings"].keys() == {"a", "b"}


def test_zero_information_parameter_is_reported_dead_not_divided_by_zero():
    r = T.information_report(np.diag([1.0, 0.0]), ["f_blue", "f_red"])
    assert r["dead_parameters"] == ["f_red"] and not r["identifiable"]


def test_reml_information_of_a_single_variance_is_n_minus_1_over_2_sigma4():
    n, s2 = 9, 0.7
    grp = np.zeros(n, dtype=int)
    I = T.reml_variance_information(grp, np.ones((1, n)), np.full(n, s2))
    assert I[0, 0] == pytest.approx((n - 1) / (2 * s2 ** 2))


def test_group_levels_remove_a_between_group_column_from_the_mean_information():
    grp = np.repeat([0, 1], 5)
    Z = grp.astype(float)[:, None]  # constant inside every group: absorbed by the free levels
    assert T.mean_information(grp, Z, np.ones(10))[0, 0] == pytest.approx(0.0, abs=1e-12)


def test_exact_linear_wavelength_makes_the_y_gradient_unidentifiable_with_free_star_slopes():
    d = design()
    ex = T.spectral_slope_alias_rank(d, exact_linear=True)
    assert ex["rank"] == ex["n_columns"] - 1 and ex["condition_number_scaled"] > 1e10
    real = T.spectral_slope_alias_rank(d)
    assert real["rank"] == real["n_columns"] and real["condition_number_scaled"] < 1e4


def test_noise_free_flat_likelihood_every_start_converges_to_a_different_parameter():
    r = T.flat_likelihood_demo(design())
    assert r["objective_spread"] < 1e-20 and r["gY_spread"] > 0.05
    assert all(x["gradient_norm"] < 1e-12 for x in r["runs"])


def test_step_equivalence_counts_discordant_exposures():
    y = np.arange(100.0)
    lam = 1.0 - 0.001 * y
    assert T.step_equivalence(lam, y, 0.95)["min_discordant_exposures"] == 0
    lam2 = lam.copy()
    lam2[10], lam2[90] = lam2[90], lam2[10]
    assert T.step_equivalence(lam2, y, 0.95)["min_discordant_exposures"] >= 1


def test_misspecification_bias_zero_without_slope_and_matches_regression_otherwise():
    d = design(seed=3)
    stars = sorted(set(d["star"]))
    zero = T.misspecification_bias(d, sed_slopes_per_um={s: 0.0 for s in stars})
    assert abs(zero["bias_per_1000px"][0]) < 1e-12
    slopes = dict(zip(stars, [0.5, -0.2, 0.3]))
    b = T.misspecification_bias(d, sed_slopes_per_um=slopes)
    # same number by direct weighted least squares on group-centred columns
    grp = T.group_index(d["star"], d["lam"], 0.0225)
    w = 1 / (d["e_rel"] ** 2 + 4e-4)
    Z = T._centre_by_group(((d["y"] - 1020) / 1000)[:, None], grp, w)
    t = T._centre_by_group(np.array([slopes[s] for s in d["star"]]) * (d["lam"] - 1.0), grp, w)
    assert b["bias_per_1000px"][0] == pytest.approx(float((Z[:, 0] @ (w * t)) / (Z[:, 0] @ (w * Z[:, 0]))))


def test_practical_identifiability_k_and_floor_are_correlated_but_identifiable_with_varying_errors():
    d = design(n_stars=4, n=40)
    d["e_rel"] = 0.01 * np.exp(0.3 * np.random.default_rng(1).standard_normal(len(d["lam"])))
    r = T.practical_identifiability(d, model="B2", floors=(2.25e-4,))
    assert r["variance"]["identifiable"] and r["variance"]["vif"]["k2"] > 1.5
    r5 = T.practical_identifiability(d, model="B5", split_um=0.85, fix_k=True, floors=(9e-4, 2.25e-4), gradient_terms=("y_lin", "x_lin"))
    assert r5["mean"]["crlb_se"]["y_lin"] > 5 * r5["mean"]["crlb_se"]["x_lin"]  # Y is confounded with lam, X is not
    with pytest.raises(ValueError):
        T.practical_identifiability(d, model="B2", gradient_terms=("z",))

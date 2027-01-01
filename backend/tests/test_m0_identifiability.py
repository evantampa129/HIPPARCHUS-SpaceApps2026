"""Tests of hipparchus.m0_identifiability against analytic values on SYNTHETIC matrices. No real data; no status change."""
import numpy as np
import pytest
from hipparchus import m0_identifiability as ID
from hipparchus import m0_identifiability_fixtures as F


def test_orthogonal_design_cond_one_and_vif_one():
    X, names, truth = F.orthogonal_design(60, 4, scales=[1, 10, 1000, 0.01])
    rep = ID.diagnose(X, names)
    assert rep["full_rank"] and rep["rank"] == 4
    assert rep["condition_number"] == pytest.approx(1.0, abs=1e-10)
    assert all(v == pytest.approx(1.0, abs=1e-8) for v in rep["vif"].values())
    assert rep["confusion"]["confused_pairs"] == []
    assert rep["column_norms"]["t2"] == pytest.approx(1000.0)
    assert rep["null_space"] == [] and rep["near_collinear_directions"] == []


def test_exact_collinearity_rank_and_null_direction():
    X, names, truth = F.exactly_collinear_design()
    rep = ID.diagnose(X, names, loading_cut=0.0)
    assert rep["rank"] == 2 and not rep["full_rank"]
    assert rep["condition_number"] == float("inf")
    assert len(rep["null_space"]) == 1
    nd = rep["null_space"][0]
    # The null combination in raw units is (2, -3, -1)/sqrt(14) up to sign: check that X @ v ~ 0.
    raw = np.array([nd["loadings_original_units_normalised"][n] for n in names])
    assert np.linalg.norm(X @ raw) < 1e-10 * np.linalg.norm(X)
    assert abs(abs(raw @ truth["null_raw"]) - 1.0) < 1e-9
    assert any(v is None or np.isinf(v) for v in rep["vif"].values()) or max(rep["vif"].values()) > 1e8
    assert rep["partial"]["matrix"][0][1] is None  # singular correlation matrix: no silent regularisation


@pytest.mark.parametrize("angle", [0.5, 1e-1, 1e-2, 1e-3])
def test_nearly_collinear_pair_matches_analytic_condition_number(angle):
    X, names, truth = F.nearly_collinear_pair(angle=angle)
    rep = ID.diagnose(X, names)
    assert rep["condition_number"] == pytest.approx(truth["condition_number"], rel=1e-6)
    pair = rep["confusion"]["pairs"][0]
    assert pair["pair_condition_number"] == pytest.approx(truth["condition_number"], rel=1e-6)
    assert pair["cosine_scaled"] == pytest.approx(truth["cosine"], abs=1e-12)
    assert pair["confused"] == (truth["condition_number"] > ID.DEFAULT_COND_LIMIT)


@pytest.mark.parametrize("rho", [0.0, 0.5, 0.95, -0.998])
def test_vif_and_correlations_of_a_built_correlation(rho):
    X, names, truth = F.correlated_pair_centred(rho=rho)
    rep = ID.diagnose(X, names)
    assert rep["vif"]["y"] == pytest.approx(1 / (1 - rho ** 2), rel=1e-9)
    assert rep["vif"]["z"] == pytest.approx(1 / (1 - rho ** 2), rel=1e-9)
    assert rep["pearson"]["matrix"][0][1] == pytest.approx(rho, abs=1e-12)
    assert rep["partial"]["matrix"][0][1] == pytest.approx(rho, abs=1e-9)


def test_partial_correlation_matches_regression_definition():
    rng = np.random.default_rng(7)
    a = rng.standard_normal(500)
    b = 0.8 * a + 0.6 * rng.standard_normal(500)
    c = 0.5 * a + 0.5 * b + rng.standard_normal(500)
    X = np.column_stack([a, b, c])
    pc = ID.diagnose(X, ["a", "b", "c"])["partial"]["matrix"]

    def resid(y, z):
        z1 = np.column_stack([np.ones(len(z)), z])
        return y - z1 @ np.linalg.lstsq(z1, y, rcond=None)[0]

    ra, rb = resid(a, c), resid(b, c)
    assert pc[0][1] == pytest.approx(np.corrcoef(ra, rb)[0, 1], abs=1e-9)


def test_wavelength_position_confound_is_reported():
    X, names, truth = F.wavelength_position_confound(rho=-0.998)
    rep = ID.diagnose(X, names)
    assert rep["vif"]["lam"] == pytest.approx(rep["vif"]["y_px"], rel=0.05) or rep["vif"]["lam"] > 100
    assert rep["vif"]["lam"] > 100  # 1 / (1 - 0.998^2) ~ 250 before the other terms
    assert rep["vif"]["x_px"] < 1.5  # the independent coordinate stays clean
    pairs = ID.confused_pair_names(rep)
    assert tuple(sorted(truth["confused_pair"])) in pairs
    assert all("x_px" not in p for p in pairs)
    # The pair Pearson correlation is the constructed one.
    i, j = names.index("lam"), names.index("y_px")
    assert rep["pearson"]["matrix"][i][j] == pytest.approx(-0.998, abs=1e-10)


def test_confound_vanishes_when_the_wavelength_is_decoupled():
    X, names, _ = F.wavelength_position_confound(rho=0.2)
    rep = ID.diagnose(X, names)
    assert rep["vif"]["lam"] < 2.0
    assert ("lam", "y_px") not in ID.confused_pair_names(rep)


def test_near_collinear_direction_loads_on_the_confounded_pair():
    X, names, _ = F.wavelength_position_confound(rho=-0.9999)
    rep = ID.diagnose(X, names, cond_limit=10.0)
    assert rep["near_collinear_directions"]
    load = rep["near_collinear_directions"][-1]["loadings_scaled"]
    assert "lam" in load and "y_px" in load


# ------------------------------------------------------------------ numerical robustness

def test_scale_invariance_of_scaled_quantities():
    X, names, _ = F.wavelength_position_confound(rho=-0.99)
    r1 = ID.diagnose(X, names)
    s = np.array([1e-6, 1e3, 1e-2, 7.0, 1e4, 3e-5])
    r2 = ID.diagnose(X * s, names)
    assert r2["condition_number"] == pytest.approx(r1["condition_number"], rel=1e-9)
    for n in names:
        if r1["vif"][n] is not None:
            assert r2["vif"][n] == pytest.approx(r1["vif"][n], rel=1e-8)
    assert ID.confused_pair_names(r1) == ID.confused_pair_names(r2)


def test_column_permutation_invariance():
    X, names, _ = F.wavelength_position_confound(rho=-0.99)
    r1 = ID.diagnose(X, names)
    perm = [4, 0, 5, 2, 1, 3]
    r2 = ID.diagnose(X[:, perm], [names[i] for i in perm])
    assert r2["condition_number"] == pytest.approx(r1["condition_number"], rel=1e-12)
    for n in names:
        assert r2["vif"][n] == pytest.approx(r1["vif"][n], rel=1e-9) if r1["vif"][n] is not None else r2["vif"][n] is None
    assert ID.confused_pair_names(r1) == ID.confused_pair_names(r2)
    assert r1["confusion"]["pairs"][0]["terms"] == r2["confusion"]["pairs"][0]["terms"]


def test_row_permutation_invariance_and_determinism():
    X, names, _ = F.wavelength_position_confound()
    a = ID.diagnose(X, names)
    b = ID.diagnose(X[np.random.default_rng(0).permutation(len(X))], names)
    assert a["condition_number"] == pytest.approx(b["condition_number"], rel=1e-10)
    assert ID.diagnose(X, names) == a  # same input, identical report


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_nonfinite_rejected(bad):
    X, names, _ = F.orthogonal_design()
    X[3, 1] = bad
    with pytest.raises(ValueError, match="NaN or inf"):
        ID.diagnose(X, names)


def test_structural_rejections():
    X, names, _ = F.orthogonal_design(20, 3)
    with pytest.raises(ValueError):
        ID.diagnose(X[:2], names)  # fewer rows than columns
    with pytest.raises(ValueError):
        ID.diagnose(X[:, :1], names[:1])
    with pytest.raises(ValueError):
        ID.diagnose(X, ["a", "a", "b"])
    Z = X.copy()
    Z[:, 1] = 0.0
    with pytest.raises(ValueError, match="zero"):
        ID.diagnose(Z, names)
    with pytest.raises(ValueError):
        ID.diagnose(X.ravel(), None)


def test_constant_column_gets_no_vif_but_is_not_an_error():
    X, names, _ = F.wavelength_position_confound()
    rep = ID.diagnose(X, names)
    assert rep["vif"]["const"] is None
    assert rep["pearson"]["matrix"][0][1] is None


def test_rank_tolerance_argument_changes_rank_explicitly():
    X, names, _ = F.nearly_collinear_pair(angle=1e-6)
    assert ID.diagnose(X, names)["full_rank"]
    rep = ID.diagnose(X, names, rank_tol=1e-3)
    assert rep["rank"] == 1 and rep["condition_number"] == float("inf")

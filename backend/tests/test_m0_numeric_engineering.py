# Tests that the identifiability diagnostics stay correct for degenerate designs and for very large or small column units.
import math

import numpy as np
import pytest
from hipparchus import m0_identifiability as ident


def test_nonzero_constant_columns_have_rank_one_and_undefined_correlation():
    design = np.tile([1.0, 2.0, 3.0], (5, 1))
    report = ident.diagnose(design, loading_cut=0)
    assert report["rank"] == 1
    assert math.isinf(report["condition_number"])
    assert report["pearson"]["matrix"] == [[None] * 3] * 3
    basis = np.array([[row["loadings_scaled"][name] for name in report["names"]]
                      for row in report["null_space"]])
    assert basis.shape == (2, 3)
    normalized, _ = ident.scale_columns(design)
    np.testing.assert_allclose(normalized @ basis.T, 0, atol=1e-14)
    np.testing.assert_allclose(basis @ basis.T, np.eye(2), atol=1e-14)


def test_units_scale_neither_condition_nor_correlation():
    design = np.array([[1, 1, 3], [1, 2, 1], [1, 3, 5], [1, 4, 2], [1, 5, 6]], float)
    ordinary = ident.diagnose(design)
    rescaled = ident.diagnose(design * np.array([1e-200, 1e200, 1e-190]))
    assert rescaled["rank"] == ordinary["rank"] == 3
    assert rescaled["condition_number"] == pytest.approx(ordinary["condition_number"], rel=1e-12)
    assert rescaled["pearson"]["matrix"][1][2] == pytest.approx(ordinary["pearson"]["matrix"][1][2])
    assert rescaled["vif"]["c1"] == pytest.approx(ordinary["vif"]["c1"])


def test_original_unit_null_loadings_normalize_across_extreme_scales():
    design = np.arange(1, 6)[:, None] * [1e-200, 1e200]
    direction, = ident.diagnose(design, loading_cut=0)["null_space"]
    loads = list(direction["loadings_original_units_normalised"].values())
    assert math.hypot(*loads) == pytest.approx(1)
    assert abs(loads[0]) == pytest.approx(1)

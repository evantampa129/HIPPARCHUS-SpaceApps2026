# Tests for the candidate trend score: edge cases and agreement with a dense reference and with the frozen score.
import math
from decimal import Decimal, localcontext

import numpy as np
import pytest
from hipparchus.bayes_baseline import PreparedPlace, event_terms
from hipparchus.bayes_baseline import trend_score as frozen_trend
from hipparchus.bayes_trend_candidate import trend_score


# A place of three pairs among exposures a, b and c, with the given time of each exposure.
def place(times):
    return PreparedPlace(["a", "b", "a"], ["b", "c", "c"], [0.5, 1, 1.5],
                         [1, 1, 1], [1, 1, 1], 2, mjd=times)


def test_rank_zero_time_axis_returns_no_slope():
    assert trend_score(place({"a": 61000, "b": 61000, "c": 61000})) is None
    assert trend_score(place({"a": 61000})) is None


def test_gls_agrees_with_dense_reference_and_time_origin_shift():
    p = place({"a": 0, "b": 0.25, "c": 0.75})
    got = trend_score(p, .1)
    assert got == trend_score(place({"a": 1e9, "b": 1e9+.25, "c": 1e9+.75}), .1)
    x = np.array([0.25, 0.5, 0.75])
    for label, c in (("under_C0", p.C0), ("under_fitted_extra_variance", p.C0 + .01 * p.B @ p.B.T)):
        precision = np.linalg.inv(c)
        assert got[label]["slope_per_day"] == pytest.approx(2.0)
        assert got[label]["z"] == pytest.approx(float(x @ precision @ p.d / math.sqrt(x @ precision @ x)))
        assert got[label] == pytest.approx(frozen_trend(p, .1)[label])


def test_single_pair_event_evidence_agrees_with_decimal_determinant_ratio():
    p = PreparedPlace(["a"], ["b"], [0.75], [1.0], [1.0], 2)
    with localcontext() as ctx:
        ctx.prec = 65
        v = Decimal(str(p.C0[0, 0]))
        alternative = v + Decimal(9)
        residual = Decimal("0.75")
        reference = ((v / alternative).ln() + residual**2 * (1 / v - 1 / alternative)) / 2
    lbf, *_ = event_terms(p, 3)
    np.testing.assert_allclose(lbf, float(reference), rtol=1e-14, atol=0)

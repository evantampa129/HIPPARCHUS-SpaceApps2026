"""Property tests of the linking geometry and bookkeeping helpers (hipparchus.linking).

We check invariants that follow from the definitions:
  * radec_to_unit gives unit vectors and unit_to_radec inverts it (round trip);
  * angle_arcsec is symmetric, zero on identical vectors and bounded by 180 degrees;
  * the chord of a separation and angle_arcsec agree (_chord is the inverse relation);
  * visit_ids is invariant under input order, non-decreasing in time and respects the gap;
  * the parallax round trip (geocentric -> observer -> geocentric) returns the input direction;
  * k_from_miss_prob is strictly decreasing in the miss probability.
"""
import math

import numpy as np
import pytest
from hipparchus import linking as LK
from hypothesis import given, settings
from hypothesis import strategies as st

ra_s = st.floats(min_value=0.0, max_value=359.999, allow_nan=False)
dec_s = st.floats(min_value=-89.0, max_value=89.0, allow_nan=False)


@settings(max_examples=200, deadline=None)
@given(ra_s, dec_s)
def test_unit_vector_round_trip(ra, dec):
    u = LK.radec_to_unit(ra, dec)
    assert np.linalg.norm(u) == pytest.approx(1.0, abs=1e-12)
    ra2, dec2 = LK.unit_to_radec(u)
    assert dec2 == pytest.approx(dec, abs=1e-9)
    assert (ra2 - ra + 180.0) % 360.0 - 180.0 == pytest.approx(0.0, abs=1e-9)


@settings(max_examples=200, deadline=None)
@given(ra_s, dec_s, ra_s, dec_s)
def test_angle_is_symmetric_bounded_and_matches_chord(ra1, dec1, ra2, dec2):
    u, v = LK.radec_to_unit(ra1, dec1), LK.radec_to_unit(ra2, dec2)
    a, b = LK.angle_arcsec(u, v), LK.angle_arcsec(v, u)
    assert a == pytest.approx(b, rel=1e-12, abs=1e-9)
    assert 0.0 <= a <= 180.0 * 3600.0 + 1e-6
    assert LK.angle_arcsec(u, u) == pytest.approx(0.0, abs=1e-9)
    # We compare the chord length of the separation with the vector difference directly.
    assert float(LK._chord(a)) == pytest.approx(float(np.linalg.norm(u - v)), abs=1e-9)


@settings(max_examples=100, deadline=None)
@given(st.lists(st.floats(min_value=0.0, max_value=5.0, allow_nan=False), min_size=1, max_size=30),
       st.floats(min_value=0.01, max_value=2.0), st.integers(min_value=0, max_value=10_000))
def test_visit_ids_order_invariant_and_gap_consistent(t_days, gap_h, seed):
    t = np.array(t_days)
    vid = LK.visit_ids(t, gap_h)
    perm = np.random.default_rng(seed).permutation(len(t))
    assert np.array_equal(LK.visit_ids(t[perm], gap_h), vid[perm])     # order of the input does not matter
    order = np.argsort(t, kind="stable")
    assert np.all(np.diff(vid[order]) >= 0)                              # visit number never decreases in time
    ts = np.unique(t) * 24.0
    for a, b in zip(ts[:-1], ts[1:]):                                    # a new visit starts exactly after a gap
        same = vid[np.argmax(t * 24.0 == b)] == vid[np.argmax(t * 24.0 == a)]
        assert same == (b - a <= gap_h)


@settings(max_examples=100, deadline=None)
@given(ra_s, dec_s, st.floats(min_value=0.05, max_value=50.0),
       st.tuples(*[st.floats(min_value=-7000.0, max_value=7000.0)] * 3))
def test_parallax_round_trip(ra, dec, d_au, xyz):
    # We keep the observer inside the Earth-centred sphere the module assumes (|r| < D).
    xyz = np.array(xyz)
    ro, do = LK.geocentric_to_observer(ra, dec, d_au, xyz)
    rg, dg = LK.observer_to_geocentric(ro, do, xyz, d_au)
    sep = LK.angle_arcsec(LK.radec_to_unit(rg, dg), LK.radec_to_unit(ra, dec))
    assert float(sep) < 1e-3


@settings(max_examples=100, deadline=None)
@given(st.floats(min_value=1e-9, max_value=0.99), st.floats(min_value=1e-9, max_value=0.99))
def test_k_decreases_with_miss_probability(p, q):
    if p < q:
        assert LK.k_from_miss_prob(p) > LK.k_from_miss_prob(q)
    assert LK.k_from_miss_prob(p) == pytest.approx(math.sqrt(-2.0 * math.log(p)))

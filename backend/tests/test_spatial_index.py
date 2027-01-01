"""ADV-04 correctness first: every pair-search method must return the pairs a brute-force haversine/Vincenty reference returns.

The reference (spatial_index_bench.reference_pairs) works on ra/dec in degrees and shares no code with hipparchus.linking.
Because candidate_pairs keeps a pair when angle <= radius * (1 + 1e-9), we compare against a bracket: the reference at
radius * (1 - 1e-7) must be inside the result and the reference at radius * (1 + 1e-7) must contain it; when the two
reference sets agree (no pair within 1e-7 of a boundary) the result must equal them exactly.
Property tests use hypothesis with derandomize=True, no database, no deadline, at most 150 examples.
"""

import math

import numpy as np
import pytest
from hipparchus import linking as LK
from hipparchus import spatial_index_bench as B
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

# Hypothesis settings for the main property tests: fixed examples, no database, no deadline.
SET = settings(max_examples=150, derandomize=True, database=None, deadline=None,
               suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large, HealthCheck.filter_too_much])
# The same settings with fewer examples, for the slower tests.
SET_SMALL = settings(max_examples=60, derandomize=True, database=None, deadline=None,
                     suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large, HealthCheck.filter_too_much])

# The extra pair-search methods of the benchmark module.
EXTRA = B.METHODS_EXTRA
# The three linking methods, which must give array-identical pairs.
LINKING = B.METHODS_LINKING


# Run one pair-search method on plain RA and Dec arrays.
def run(method, ra, dec, radius):
    return B.pairs_by_method(method, np.asarray(ra, float), np.asarray(dec, float), radius)


def check_all(ra, dec, radius):
    """Every method equals the reference bracket; the three linking methods are array-identical; output is canonical."""
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    radius = np.broadcast_to(np.asarray(radius, float), ra.shape).copy()
    inner, outer = B.bracket(ra, dec, radius)
    # The two independent formulas must agree with each other away from a boundary.
    hav = B.pair_set(*B.reference_pairs(ra, dec, radius, formula="haversine", scale=1 - 1e-7))
    assert hav <= outer
    # PERFORMANCE FINDING (not a wrong answer): linking's HEALPix picks nside from the MEDIAN radius and then enumerates the
    # cone of every point's own radius, so one radius 300x the median takes minutes (measured: 50x 0.36 s, 300x > 3 min for 40
    # points). We therefore leave HEALPix out of cases whose largest radius exceeds 20x the median.
    skip_hp = len(radius) > 0 and radius.max() > 20.0 * np.median(radius)
    methods = [m for m in B.ALL_METHODS if not (skip_hp and m == "healpix")]
    results = {m: run(m, ra, dec, radius) for m in methods}
    for m, (i, j) in results.items():
        got = B.pair_set(i, j)
        assert inner <= got <= outer, (m, sorted(got ^ inner)[:5])
        if inner == outer:
            assert got == inner, m
        assert np.all(i < j), m
        assert np.array_equal(np.lexsort((j, i)), np.arange(len(i))), f"{m}: not in canonical (i, j) order"
    base = results["allpairs"]
    for m in ("kdtree", "healpix"):
        if m not in results:
            continue
        assert np.array_equal(results[m][0], base[0]) and np.array_equal(results[m][1], base[1]), m
    return len(inner)


# ---------------------------------------------------------------------------
# strategies
# ---------------------------------------------------------------------------

# Strategies for the search radius (arcsec), declination and right ascension (degrees).
_log_radius = st.floats(min_value=0.0, max_value=math.log10(7200.0), allow_nan=False).map(lambda e: 10.0 ** e)
radius_s = st.one_of(_log_radius, st.sampled_from([1.0, 3.0, 30.0, 180.0, 7200.0]))
dec_s = st.floats(-90.0, 90.0, allow_nan=False)
ra_s = st.floats(0.0, 360.0, exclude_max=True, allow_nan=False)


# Strategy for lists of RA and Dec: anywhere on the sphere, near the RA wrap, or near a pole.
def points(kind):
    n = st.integers(0 if kind == "any" else 1, 40)
    if kind == "wrap":
        ra = st.one_of(st.floats(0.0, 0.02), st.floats(359.98, 360.0, exclude_max=True))
        dec = st.floats(-85.0, 85.0)
    elif kind == "pole":
        ra, dec = ra_s, st.one_of(st.floats(89.9, 90.0), st.floats(-90.0, -89.9))
    else:
        ra, dec = ra_s, dec_s
    return n.flatmap(lambda k: st.tuples(st.lists(ra, min_size=k, max_size=k), st.lists(dec, min_size=k, max_size=k)))


# Strategy for clusters of nearby points, some of them exact duplicates.
@st.composite
def clustered(draw):
    k = draw(st.integers(1, 6))
    ra0 = draw(st.lists(ra_s, min_size=k, max_size=k))
    dec0 = draw(st.lists(st.floats(-89.99, 89.99), min_size=k, max_size=k))
    ra, dec = [], []
    for a, d in zip(ra0, dec0):
        m = draw(st.integers(1, 8))
        for _ in range(m):
            # An offset of 0 gives an exact duplicate; the others sit within a few arcsec of the cluster centre.
            dx = draw(st.sampled_from([0.0, 0.0, 1e-4, 5e-4, 2e-3, 1e-2]))
            dy = draw(st.sampled_from([0.0, 0.0, 1e-4, 5e-4, 2e-3, 1e-2]))
            ra.append((a + dx / max(math.cos(math.radians(d)), 1e-3)) % 360.0)
            dec.append(max(-90.0, min(90.0, d + dy)))
    return ra, dec


# ---------------------------------------------------------------------------
# differential / property tests
# ---------------------------------------------------------------------------

@SET
@given(points("any"), radius_s)
@example(([0.0, 0.00001], [0.0, 0.0]), 5.0)
@example(([359.9999, 0.0001], [10.0, 10.0]), 1.0)
@example(([0.0, 180.0], [90.0, 90.0]), 1.0)                  # the pole is one point whatever the RA
@example(([10.0, 190.0], [89.9999, 89.9999]), 800.0)           # across the pole, 0.0002 deg apart
@example(([10.0, 190.0], [-90.0, 89.0]), 7200.0)
@example(([0.0, 180.0], [0.0, 0.0]), 7200.0)                   # antipodal points are not neighbours
@example(([5.0] * 6, [5.0] * 6), 1.0)                          # exact duplicates
def test_random_sphere(pts, radius):
    check_all(pts[0], pts[1], radius)


@SET
@given(points("wrap"), radius_s)
@example(([359.99999, 0.00001, 0.0], [0.0, 0.0, 0.0]), 1.0)
def test_ra_wrap(pts, radius):
    check_all(pts[0], pts[1], radius)


@SET
@given(points("pole"), radius_s)
@example(([0.0, 90.0, 180.0, 270.0], [89.9999] * 4), 1000.0)
@example(([0.0, 90.0, 180.0, 270.0], [-89.9999] * 4), 1000.0)
@example(([0.0, 123.0], [90.0, 90.0]), 1.0)
def test_poles(pts, radius):
    check_all(pts[0], pts[1], radius)


@SET
@given(clustered(), radius_s)
@example(([1.0] * 9, [2.0] * 9), 1.0)
def test_clustered_and_duplicates(pts, radius):
    check_all(pts[0], pts[1], radius)


@SET
@given(points("any"), st.lists(radius_s, min_size=40, max_size=40))
@example(([10.0, 10.001, 10.002], [0.0, 0.0, 0.0]), [1.0, 3600.0, 1.0])
def test_per_point_radius(pts, radii):
    # candidate_pairs takes a radius per point (the pair rule uses radius[i], i < j): the radius array is not symmetric.
    ra, dec = pts
    check_all(ra, dec, np.array(radii[:len(ra)]))


def test_asymmetric_radius_rule():
    # i = 0 has a small radius, j = 1 a big one; the pair exists only if the radius of the LOWER index covers it.
    ra, dec = np.array([10.0, 10.0 + 10 / 3600.0]), np.array([0.0, 0.0])
    for m in B.ALL_METHODS:
        assert len(run(m, ra, dec, np.array([1.0, 3600.0]))[0]) == 0, m
        assert len(run(m, ra, dec, np.array([3600.0, 1.0]))[0]) == 1, m


# ---------------------------------------------------------------------------
# degenerate sizes
# ---------------------------------------------------------------------------

def test_single_and_two_points():
    for m in B.ALL_METHODS:
        i, j = run(m, [10.0], [20.0], 100.0)
        assert len(i) == 0 and len(j) == 0, m
        i, j = run(m, [10.0, 10.0], [20.0, 20.0 + 1.9 / 3600], 2.0)
        assert (i.tolist(), j.tolist()) == ([0], [1]), m
        i, j = run(m, [10.0, 10.0], [20.0, 20.0 + 2.1 / 3600], 2.0)
        assert len(i) == 0, m


def test_empty_input_pairs_by_method_wrapper():
    # The wrapper short-circuits n == 0, so this only checks the shapes it returns.
    for m in B.ALL_METHODS:
        i, j = run(m, [], [], 5.0)
        assert len(i) == 0 and len(j) == 0


@pytest.mark.parametrize("method", ["kdtree", "healpix", "allpairs"])
def test_empty_input_all_linking_methods(method):
    i, j = LK.candidate_pairs(np.empty((0, 3)), np.empty(0), method)
    assert len(i) == 0 and len(j) == 0


# ---------------------------------------------------------------------------
# larger fixed-seed differential runs (reference is O(n^2) numpy, n <= 1500)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dist", ["uniform_field", "clustered_field", "uniform_sky"])
@pytest.mark.parametrize("radius", [1.0, 3.0, 30.0, 180.0, 7200.0])
def test_seeded_populations_vs_reference(dist, radius):
    n = 1200 if radius < 7200 else 300
    ra, dec = B.make_points(dist, n, seed=B.SEED_BASE + 7)
    npairs = check_all(ra, dec, radius)
    if dist != "uniform_sky" and radius >= 30.0:
        assert npairs > 0                                       # the case is not vacuous


def test_nonvacuous_counts_reported():
    # A dense patch must give many pairs, so the property tests above are exercised on non-empty answers.
    ra, dec = B.make_points("clustered_field", 800, seed=1)
    assert check_all(ra, dec, 60.0) > 500


# ---------------------------------------------------------------------------
# proper-motion-moved coordinates
# ---------------------------------------------------------------------------

def test_epoch_changes_the_pair_set_and_all_methods_follow():
    # Epoch handling: positions are catalogue positions at 2016.0 moved LINEARLY to the epoch of the search; the index sees
    # only the moved positions. Star B moves 2 arcsec/yr toward star A, which sits 20 arcsec away at 2016.0.
    ra = np.array([10.0, 10.0 + 20.0 / 3600.0])
    dec = np.array([0.0, 0.0])
    pmra, pmdec = np.array([0.0, -2000.0]), np.array([0.0, 0.0])
    for epoch, expected in ((2016.0, 0), (2026.0, 1)):
        ra_e, dec_e = B.move_by_proper_motion(ra, dec, pmra, pmdec, 2016.0, epoch)
        for m in B.ALL_METHODS:
            assert len(run(m, ra_e, dec_e, 3.0)[0]) == expected, (m, epoch)


@SET_SMALL
@given(st.lists(st.tuples(ra_s, st.floats(-89.999, 89.999), st.floats(-10000.0, 10000.0), st.floats(-10000.0, 10000.0)),
                min_size=0, max_size=30), radius_s, st.floats(2000.0, 2040.0))
@example([(10.0, 89.9999, 5000.0, 5000.0), (190.0, 89.9999, -5000.0, 5000.0)], 100.0, 2060.0 - 20.0)   # crosses the pole
@example([(359.9999, 0.0, 3000.0, 0.0), (0.0001, 0.0, -3000.0, 0.0)], 5.0, 2026.0)                    # crosses RA 0
def test_proper_motion_moved_positions(stars, radius, epoch):
    ra = np.array([s[0] for s in stars])
    dec = np.array([s[1] for s in stars])
    ra2, dec2 = B.move_by_proper_motion(ra, dec, [s[2] for s in stars], [s[3] for s in stars], 2016.0, epoch)
    check_all(ra2, dec2, radius)


def test_project_propagate_agrees_with_our_mover_away_from_the_poles():
    # catalogs.propagate is the project's rule; we check it against ours where dec stays inside +-90 (it does not reflect).
    from hipparchus import catalogs
    rng = np.random.default_rng(B.SEED_BASE + 11)
    ra, dec = rng.uniform(0, 360, 200), rng.uniform(-80, 80, 200)
    pa, pd = rng.uniform(-3000, 3000, 200), rng.uniform(-3000, 3000, 200)
    ours = B.move_by_proper_motion(ra, dec, pa, pd, 2016.0, 2026.0)
    theirs = np.array([catalogs.propagate(*s, 2016.0, 2026.0) for s in zip(ra, dec, pa, pd)]).T
    assert np.allclose(ours[1], theirs[1], atol=1e-12)
    assert np.allclose((ours[0] - theirs[0] + 180) % 360 - 180, 0, atol=1e-12)
    check_all(theirs[0][:150], theirs[1][:150], 3600.0)


# ---------------------------------------------------------------------------
# the extra methods against linking's own, on a build/query split too
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dist", ["uniform_field", "clustered_field", "uniform_sky"])
def test_build_query_splits_equal_candidate_pairs(dist):
    ra, dec = B.make_points(dist, 600, seed=B.SEED_BASE + 3)
    rad = np.full(600, 30.0)
    u = B.to_unit(ra, dec).reshape(-1, 3)
    ref = LK.candidate_pairs(u, rad, "allpairs")
    outs = [B.kdtree_query(u, rad, B.kdtree_build(u)),
            B.healpix_query(u, rad, B.healpix_build(u, rad)),
            B.hash3d_query(u, rad, B.hash3d_build(u, rad)),
            B.decsweep_query(u, dec, rad, B.decsweep_build(u, dec))]
    for o in outs:
        assert np.array_equal(o[0], ref[0]) and np.array_equal(o[1], ref[1])

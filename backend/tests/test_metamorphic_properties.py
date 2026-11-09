"""Property-based (hypothesis) versions of the central metamorphic invariants. Every test here is DETERMINISTIC (derandomize=True, no example database,
no deadline) and bounded (max_examples <= 200); explicit @example lines pin the edge cases (RA wrap, poles, -0 declination, the 59.9996 s carry).
Strategies are finite floats inside the documented domain (RA [0, 360), Dec [-90, 90], |mu| <= 2e5 mas/yr ...); NaN/inf appear only where a test is
about refusal. The justification of each invariant is in the docstring (and is the same as in the seeded-loop files test_metamorphic_*.py)."""

import json
import math
import tempfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from hipparchus import api, api_position, compare
from hipparchus import combine_ops as co
from hipparchus import spectrum_coadd as sc
from hipparchus.coords import (
    CoordinateError,
    format_dec,
    format_ra,
    parse_dec,
    parse_ra,
)
from hipparchus.position import propagate, separation_arcsec
from hypothesis import example, given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from metamorphic_helpers import dihedral, embed, noisy_stamp

# hypothesis keeps a cache of constants under .hypothesis even with database=None: we send it to a temporary directory so that nothing is written
# into the working tree (and so nothing can enter a patch).
set_hypothesis_home_dir(tempfile.mkdtemp(prefix="hypothesis-home-"))

PROP = dict(derandomize=True, database=None, deadline=None)
finite = dict(allow_nan=False, allow_infinity=False)
ARCSEC_RAD = math.pi / 180 / 3600


# Smallest angle between two directions in degrees, wrapping at 360.
def _angdiff(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


# ---------------------------------------------------------------- coordinates (200 + 200 + 150 examples)

@settings(max_examples=200, **PROP)
@given(ra=st.floats(0.0, 360.0, exclude_max=True, **finite), decimals=st.integers(0, 6))
@example(ra=0.0, decimals=3)
@example(ra=359.99999999, decimals=3)                          # rounds up to 24 h: must wrap to 0 h
@example(ra=15.0 * (23 + 59 / 60 + 59.9996 / 3600), decimals=3)    # 23h59m59.9996s: carry through every field and wrap
@example(ra=15.0 * (7 + 59 / 60 + 59.9996 / 3600), decimals=3)     # carry seconds -> minutes -> hours
@example(ra=1e-12, decimals=0)
def test_property_ra_format_parse_error_and_idempotence(ra, decimals):
    """For every RA in [0, 360) and 0..6 decimals: format -> parse lands in [0, 360), within half the last printed digit (x15 for time) of the input,
    and a second format reproduces the first text (rounding to the printed lattice is idempotent)."""
    text = format_ra(ra, decimals)
    back = parse_ra(text)
    assert 0.0 <= back < 360.0
    assert _angdiff(back, ra) <= 15.0 * 0.5 * 10.0 ** (-decimals) / 3600.0 * (1 + 1e-9) + 1e-12
    assert format_ra(back, decimals) == text


@settings(max_examples=200, **PROP)
@given(dec=st.floats(-90.0, 90.0, **finite), decimals=st.integers(0, 6))
@example(dec=-0.0, decimals=2)
@example(dec=90.0, decimals=2)
@example(dec=-90.0, decimals=2)
@example(dec=-1e-9, decimals=2)                                # rounds to zero: never '-00d00m00.00s'
@example(dec=29.99999999, decimals=2)                          # carry up to 30d00m00.00s
@example(dec=89.9999999999, decimals=2)                        # carry up to the pole
def test_property_dec_format_parse_error_and_idempotence(dec, decimals):
    """Same for Dec in [-90, 90]: round-trip error <= half the last printed digit, idempotent text, the sign of a printed zero is '+', and the sign of
    the text is the sign of the value."""
    text = format_dec(dec, decimals)
    back = parse_dec(text)
    assert -90.0 <= back <= 90.0 and abs(back - dec) <= 0.5 * 10.0 ** (-decimals) / 3600.0 * (1 + 1e-9) + 1e-12
    assert format_dec(back, decimals) == text
    assert (text[0] == "-") == (back < 0) and not (text[0] == "-" and back == 0.0)


@settings(max_examples=150, **PROP)
@given(ra=st.floats(0.0, 360.0, exclude_max=True, **finite), turns=st.integers(-3, 3))
@example(ra=0.0, turns=1)
@example(ra=359.9999999, turns=-1)
def test_property_format_ra_is_periodic(ra, turns):
    """RA is periodic with period 360 deg: x and x + 360 n print the same text (draws closer than 1e-9 deg to the 1e-3 s rounding lattice are
    discarded: adding 360 loses ~1e-14 deg and could legitimately tip a value that sits on a rounding boundary)."""
    lattice = ra / 15.0 * 3600.0 * 1000.0
    if abs(lattice - round(lattice) - 0.5) < 1e-6 or abs((lattice % 1.0) - 0.5) < 1e-6:
        return
    assert format_ra(ra + 360.0 * turns) == format_ra(ra)


@settings(max_examples=200, **PROP)
@given(d=st.integers(0, 89), m=st.integers(0, 59), s=st.integers(0, 5999), neg=st.booleans())
@example(d=0, m=30, s=0, neg=True)
@example(d=0, m=0, s=0, neg=True)
def test_property_sexagesimal_sign_belongs_to_the_whole_angle(d, m, s, neg):
    """parse_dec('-D M S') = -parse_dec('+D M S') = -(D + M/60 + S/3600), also for D = 0 (where the degrees field cannot hold a sign)."""
    sec = s / 100.0
    value = parse_dec(f"{'-' if neg else '+'}{d}d{m}m{sec}s")
    expect = (d + m / 60.0 + sec / 3600.0) * (-1 if neg else 1)
    assert value == pytest.approx(expect, abs=1e-12) and math.copysign(1.0, value) * (1 if value else 1) == (-1.0 if value < 0 else 1.0)


@settings(max_examples=200, **PROP)
@given(st.text(alphabet="0123456789 .+-:hdmsHDMS'\"′″−°eE", min_size=0, max_size=24))
def test_property_parser_never_raises_anything_but_coordinate_error(text):
    for fn, lo, hi, open_hi in ((parse_ra, 0.0, 360.0, True), (parse_dec, -90.0, 90.0, False)):
        try:
            v = fn(text)
        except CoordinateError:
            continue
        assert math.isfinite(v) and lo <= v and (v < hi if open_hi else v <= hi)


# ---------------------------------------------------------------- propagation (200 examples each)

motion = dict(ra=st.floats(0.0, 360.0, exclude_max=True, **finite), dec=st.floats(-80.0, 80.0, **finite),
              pa=st.floats(-3000.0, 3000.0, **finite), pd=st.floats(-3000.0, 3000.0, **finite), dt=st.floats(-30.0, 30.0, **finite))


# Allowed gap between the first-order move and the exact one, which grows with the square of the step.
def _bound(pa, pd, dt, dec):
    s = math.hypot(pa, pd) * math.radians(1 / 3.6e6) * abs(dt)
    return 8.0 * s * s * 206264.806 * (1 + math.tan(math.radians(dec)) ** 2) + 1e-7


@settings(max_examples=200, **PROP)
@given(**motion)
@example(ra=0.0, dec=0.0, pa=-8000.0, pd=0.0, dt=26.0)           # across RA = 0
@example(ra=10.0, dec=80.0, pa=3000.0, pd=3000.0, dt=30.0)       # high declination, large motion
@example(ra=359.9999, dec=-80.0, pa=3000.0, pd=-3000.0, dt=-30.0)
def test_property_reversibility_and_additivity_to_second_order(ra, dec, pa, pd, dt):
    """Straight-line motion: going to t1 and back with the same mu returns to the start, and two half steps equal one step, both up to the curvature
    of the tangent-plane model, error <= 8 (|mu| dt)^2 (1 + tan^2 dec) (radians -> arcsec)."""
    out = propagate(ra, dec, pa, pd, 2000.0, 2000.0 + dt)
    back = propagate(*out, pa, pd, 2000.0 + dt, 2000.0)
    assert separation_arcsec(ra, dec, *back) <= _bound(pa, pd, dt, dec)
    mid = propagate(ra, dec, pa, pd, 2000.0, 2000.0 + dt / 2)
    two = propagate(*mid, pa, pd, 2000.0 + dt / 2, 2000.0 + dt)
    assert separation_arcsec(*out, *two) <= _bound(pa, pd, dt, dec)


@settings(max_examples=200, **PROP)
@given(c=st.floats(-720.0, 720.0, **finite), **motion)
@example(c=360.0, ra=0.0, dec=0.0, pa=1.0, pd=1.0, dt=1.0)
@example(c=-0.0001, ra=0.0, dec=79.9, pa=-3000.0, pd=3000.0, dt=30.0)
def test_property_pole_rotation_and_equator_mirror_symmetries(c, ra, dec, pa, pd, dt):
    """Physics is invariant under a rotation about the pole (RA + c -> result RA + c, same Dec) and under the equator mirror (Dec and mu_delta
    negated -> Dec negated, same RA)."""
    a = propagate(ra, dec, pa, pd, 2000.0, 2000.0 + dt)
    b = propagate(ra + c, dec, pa, pd, 2000.0, 2000.0 + dt)
    assert _angdiff(a[0] + c, b[0]) < 5e-9 and abs(a[1] - b[1]) < 5e-9
    m = propagate(ra, -dec, pa, -pd, 2000.0, 2000.0 + dt)
    assert _angdiff(m[0], a[0]) < 5e-9 and abs(m[1] + a[1]) < 5e-9


@settings(max_examples=200, **PROP)
@given(**motion)
@example(ra=0.0, dec=0.0, pa=0.0, pd=0.0, dt=0.0)
def test_property_only_mu_times_dt_matters_and_the_gnomonic_offset_is_that_product(ra, dec, pa, pd, dt):
    """(mu, dt) and (-mu, -dt) give the same position exactly; the gnomonic offset of the result is (mu_alpha* dt, mu_delta dt) to 1e-6 arcsec."""
    from hipparchus.position import offset_arcsec
    ref = propagate(ra, dec, pa, pd, 2000.0, 2000.0 + dt)
    assert propagate(ra, dec, -pa, -pd, 2000.0, 2000.0 - dt) == ref
    east, north = offset_arcsec(ra, dec, *ref)
    assert east == pytest.approx(pa * dt / 1000.0, abs=1e-6) and north == pytest.approx(pd * dt / 1000.0, abs=1e-6)


# ---------------------------------------------------------------- photometry (40 examples: each draws a whole stamp)

SEED = st.integers(0, 2 ** 31 - 1)


@settings(max_examples=40, **PROP)
@given(seed=SEED, s=st.floats(1e-3, 1e4, **finite), c=st.floats(-1e3, 1e3, **finite), x=st.floats(18.5, 22.5, **finite), y=st.floats(18.5, 22.5, **finite))
@example(seed=1, s=1.0, c=0.0, x=20.0, y=20.0)
def test_property_photometry_v2_scale_and_offset(seed, s, c, x, y):
    """Image x s with variance x s^2: flux, error, sky x s. A constant c on every pixel: sky + c, flux and error unchanged. Any target position at
    least 8 px from the border."""
    img, var, bad = noisy_stamp(seed, x=x, y=y)
    ref = compare.photometry_v2(img, var, bad, x, y)
    sc_ = compare.photometry_v2(s * img, s * s * var, bad, x, y)
    off = compare.photometry_v2(img + c, var, bad, x, y)
    if not np.isfinite(ref["flux"]):
        assert not np.isfinite(sc_["flux"]) and not np.isfinite(off["flux"])
        return
    for k in ("flux", "flux_err", "sky"):
        assert sc_[k] == pytest.approx(s * ref[k], rel=1e-8, abs=1e-8 * s)
    assert off["sky"] == pytest.approx(ref["sky"] + c, abs=1e-8 * (1 + abs(c))) and off["flux"] == pytest.approx(ref["flux"], abs=1e-7 * (1 + abs(c)))
    assert off["flux_err"] == pytest.approx(ref["flux_err"], rel=1e-7)


@settings(max_examples=40, **PROP)
@given(seed=SEED, dx=st.integers(0, 20), dy=st.integers(0, 20), k=st.integers(0, 3), flip=st.booleans())
@example(seed=2, dx=0, dy=0, k=0, flip=False)
@example(seed=3, dx=20, dy=20, k=3, flip=True)
def test_property_photometry_v2_translation_and_dihedral_symmetry(seed, dx, dy, k, flip):
    """The same stamp moved by whole pixels into a garbage-filled frame (target moving with it), and then rotated/flipped, gives the same flux, error
    and sky."""
    img, var, bad = noisy_stamp(seed)
    ref = compare.photometry_v2(img, var, bad, 20.3, 19.6)
    (bi, bv, bb) = embed([img, var, bad], dx, dy, fill_seed=seed % 1000)
    got = compare.photometry_v2(bi, bv, bb, 20.3 + dx, 19.6 + dy)
    (ti, tv, tb), x, y = dihedral([img, var, bad], 20.3, 19.6, k, flip)
    rot = compare.photometry_v2(ti, tv, tb, x, y)
    for r in (got, rot):
        for key in ("flux", "flux_err", "sky"):
            assert (np.isnan(r[key]) and np.isnan(ref[key])) or r[key] == pytest.approx(ref[key], rel=1e-8, abs=1e-8)


# ---------------------------------------------------------------- combine and co-add (150-200 examples)

shape = (3, 4)
img_arr = st.lists(st.floats(-1e3, 1e3, **finite), min_size=12, max_size=12).map(lambda v: np.array(v).reshape(shape))
var_arr = st.lists(st.floats(0.01, 100.0, **finite), min_size=12, max_size=12).map(lambda v: np.array(v).reshape(shape))
bad_arr = st.lists(st.booleans(), min_size=12, max_size=12).map(lambda v: np.array(v).reshape(shape))
layer = st.builds(co.Layer, img_arr, var_arr, bad_arr)


@settings(max_examples=150, **PROP)
@given(layers=st.lists(layer, min_size=2, max_size=5), k=st.floats(1e-4, 1e4, **finite), data=st.data())
def test_property_ivar_coadd_permutation_and_variance_scaling(layers, k, data):
    """Inverse-variance co-add: (1) order of the epochs is irrelevant; (2) variance x k leaves the weighted mean and multiplies the variance by k;
    (3) it equals the analytic sum(v/s)/sum(1/s) over the valid layers of each pixel."""
    perm = data.draw(st.permutations(list(range(len(layers)))))
    ref = co.combine(layers, "sum", "ivar", "none")
    p = co.combine([layers[i] for i in perm], "sum", "ivar", "none")
    np.testing.assert_allclose(p.result, ref.result, rtol=1e-10, atol=1e-10, equal_nan=True)
    assert (p.n_used == ref.n_used).all()
    sk = co.combine([co.Layer(L.image, L.variance * k, L.bad) for L in layers], "sum", "ivar", "none")
    np.testing.assert_allclose(sk.result, ref.result, rtol=1e-9, atol=1e-9, equal_nan=True)
    np.testing.assert_allclose(sk.variance, k * ref.variance, rtol=1e-9, equal_nan=True)
    for iy in range(shape[0]):
        for ix in range(shape[1]):
            use = [L for L in layers if not L.bad[iy, ix]]
            if use:
                den = sum(1.0 / L.variance[iy, ix] for L in use)
                assert ref.result[iy, ix] == pytest.approx(sum(L.image[iy, ix] / L.variance[iy, ix] for L in use) / den, rel=1e-9, abs=1e-9)
                assert ref.variance[iy, ix] == pytest.approx(1.0 / den, rel=1e-9)
            else:
                assert np.isnan(ref.result[iy, ix])


@settings(max_examples=150, **PROP)
@given(layers=st.lists(layer, min_size=2, max_size=2), garbage=st.floats(-1e30, 1e30, **finite))
def test_property_values_under_the_mask_never_matter(layers, garbage):
    """For sum, mean, difference and significance, whatever is stored under a flagged pixel does not change the output."""
    alt = [co.Layer(np.where(L.bad, garbage, L.image), np.where(L.bad, 1.0, L.variance), L.bad) for L in layers]
    for op in ("sum", "mean", "difference", "significance"):
        a, b = co.combine(layers, op, "auto", "median"), co.combine(alt, op, "auto", "median")
        np.testing.assert_array_equal(a.result, b.result)
        np.testing.assert_array_equal(a.n_used, b.n_used)


# Strategy that draws a list of spectrum points with random fluxes, wavelengths and detectors.
@st.composite
def spectrum_points(draw):
    n = draw(st.integers(1, 12))
    pts = []
    for i in range(n):
        k = draw(st.integers(20, 24))
        frac = draw(st.floats(0.05, 0.95, **finite))
        pts.append({"obs_id": f"p{i}", "detector": draw(st.sampled_from(["SPHEREx-D1", "SPHEREx-D2"])), "mjd": 60000.0 + i, "wavelength_um": (k + frac) * 0.0625,
                    "bandwidth_um": 0.02, "usable": True, "measured": True, "reasons": [], "n_pix": 13,
                    "flux": draw(st.floats(-50.0, 50.0, **finite)), "flux_err": draw(st.floats(0.1, 5.0, **finite))})
        pts[-1]["flux_mjy"], pts[-1]["flux_err_mjy"] = pts[-1]["flux"] * 0.01, pts[-1]["flux_err"] * 0.01
    return pts


# Sort key of a bin: detector and lower wavelength edge.
def _key(b):
    return (b["detector"], b["lambda_lo_um"])


@settings(max_examples=150, **PROP)
@given(pts=spectrum_points(), data=st.data(), s=st.floats(0.1, 100.0, **finite), unit=st.sampled_from([1000.0, 1e-3, 1.0]))
def test_property_spectrum_coadd_permutation_flux_scale_and_unit_invariance(pts, data, s, unit):
    """Binned weighted mean: invariant to the order of the points; flux x s with error x s gives mean x s, error x s, chi2_red unchanged; a joint
    change of wavelength unit and bin width (um -> nm, powers of two away from edges by construction) puts the same points in the same bins."""
    shuffled = data.draw(st.permutations(pts))
    ref = sc.coadd(pts, bin_um=0.0625)
    got = sc.coadd(list(shuffled), bin_um=0.0625)
    rb, gb = {_key(b): b for b in ref["bins"]}, {_key(b): b for b in got["bins"]}
    assert rb.keys() == gb.keys()
    for k, b in rb.items():
        assert gb[k]["n"] == b["n"] and gb[k]["flux"] == pytest.approx(b["flux"], rel=1e-9, abs=1e-9) and gb[k]["flux_err"] == pytest.approx(b["flux_err"], rel=1e-9)
    scaled = sc.coadd([{**p, "flux": s * p["flux"], "flux_err": s * p["flux_err"], "flux_mjy": s * p["flux_mjy"], "flux_err_mjy": s * p["flux_err_mjy"]} for p in pts], bin_um=0.0625)
    for b in scaled["bins"]:
        r = rb[_key(b)]
        assert b["flux"] == pytest.approx(s * r["flux"], rel=1e-8, abs=1e-8) and b["flux_err"] == pytest.approx(s * r["flux_err"], rel=1e-8)
        assert (b["chi2_red"] is None and r["chi2_red"] is None) or b["chi2_red"] == pytest.approx(r["chi2_red"], rel=1e-6, abs=1e-9)
    moved = sc.coadd([{**p, "wavelength_um": p["wavelength_um"] * unit} for p in pts], bin_um=0.0625 * unit)
    assert len(moved["bins"]) == len(ref["bins"])
    for b in moved["bins"]:
        r = rb[(b["detector"], b["lambda_lo_um"] / unit)] if unit == 1.0 else next(x for x in ref["bins"] if x["detector"] == b["detector"] and math.isclose(x["lambda_lo_um"] * unit, b["lambda_lo_um"], rel_tol=1e-9))
        assert b["n"] == r["n"] and b["flux"] == pytest.approx(r["flux"], rel=1e-9, abs=1e-9)


# ---------------------------------------------------------------- serialisation (60 examples)

_client = TestClient(api.app)
_strict_refuse = lambda tok: (_ for _ in ()).throw(ValueError(tok))


@settings(max_examples=60, **PROP)
@given(ra=st.floats(0.0, 360.0, exclude_max=True, **finite), dec=st.floats(-90.0, 90.0, **finite),
       epoch=st.one_of(st.none(), st.floats(1900.0, 2100.0, **finite)), pm_ra=st.floats(-2e5, 2e5, **finite), pm_dec=st.floats(-2e5, 2e5, **finite))
@example(ra=0.0, dec=90.0, epoch=1900.0, pm_ra=2e5, pm_dec=-2e5)
@example(ra=359.9999999, dec=-90.0, epoch=2100.0, pm_ra=-2e5, pm_dec=2e5)
@example(ra=0.0, dec=-0.0, epoch=None, pm_ra=0.0, pm_dec=0.0)
def test_property_position_response_is_strict_json_and_round_trips(ra, dec, epoch, pm_ra, pm_dec):
    """Any valid query gives a 200 whose body has no NaN/Infinity token and equals model_dump of its own PositionResult validation."""
    q = {"ra": f"{ra:.9f}", "dec": f"{dec:.9f}"}   # plain decimals: the parser (by design) refuses exponent notation
    if epoch is not None:
        q.update(epoch=f"{epoch:.6f}", pm_ra=f"{pm_ra:.6f}", pm_dec=f"{pm_dec:.6f}")
    r = _client.get("/position", params=q)
    assert r.status_code == 200, (q, r.text)
    body = json.loads(r.text, parse_constant=_strict_refuse)
    assert api_position.PositionResult.model_validate(body).model_dump(mode="json") == body

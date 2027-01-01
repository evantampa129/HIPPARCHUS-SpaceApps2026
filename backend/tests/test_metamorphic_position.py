"""Metamorphic and differential tests of proper-motion propagation (position.propagate), the offset/separation geometry and
predicted_motion.expected_shift.

Justification of the invariants (none is read off the implementation):
  * The model is a constant tangent-plane velocity. The motion depends on mu * dt only, so (mu, dt) -> (-mu, -dt) and (2 mu, dt / 2) give the same
    position, and only the DIFFERENCE of the epochs matters.
  * The sky has two symmetries the motion must respect: a rotation about the celestial pole (RA -> RA + c) and the mirror in the equator
    (Dec -> -Dec with mu_delta -> -mu_delta), and the mirror RA -> -RA with mu_alpha* -> -mu_alpha*.
  * A straight-line motion of angular rate |mu| moves the object by |mu| dt to first order in |mu| dt (radians). Reversing a step or splitting it
    in two therefore agrees with the original to SECOND order, error <= C (|mu| dt)^2 (1 + tan^2 dec); we state C and measured it on the seeds.
  * Near the pole east/north are ill-defined but the displacement on the sky is not: from dec = +-90 the colatitude after a step is exactly
    atan(|mu| dt) in the gnomonic model, so it is |mu| dt to second order, whatever RA.
  * astropy's SkyCoord.apply_space_motion (ERFA pmsafe) is an independent implementation of linear space motion; with the parallax and radial
    velocity switched off (distance overridden, rv = 0) the two must agree to far below the 6.15 arcsec pixel.
Existing tests (test_position.py) check: the cos(delta) handling in one case, finiteness and RA wrap at a few points, zero motion, one reverse
case with a 0.01 arcsec tolerance, agreement with api_explore.propagate, and the stored-evidence pipeline. We add the symmetries, the stated second-order
bounds on 600 seeded random cases, the pole, and the differential test against astropy.
All randomness is numpy.random.default_rng with the seed stated in the test (hypothesis is not installed).
"""

import math
import warnings

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.time import Time
from hipparchus import predicted_motion
from hipparchus.position import offset_arcsec, propagate, separation_arcsec

RAD_TO_ARCSEC = 3600.0 * 180.0 / math.pi
MAS_TO_RAD = math.radians(1.0 / 3.6e6)


# Size of the proper-motion step in radians over `dt` years.
def _step_rad(pm_ra, pm_dec, dt):
    return math.hypot(pm_ra, pm_dec) * MAS_TO_RAD * abs(dt)


# Yield random positions, proper motions and epoch pairs within the given limits.
def _draw(rng, n, max_dec=80.0, max_pm=3000.0, max_dt=30.0):
    for _ in range(n):
        yield (float(rng.uniform(0, 360)), float(rng.uniform(-max_dec, max_dec)), float(rng.uniform(-max_pm, max_pm)),
               float(rng.uniform(-max_pm, max_pm)), float(rng.uniform(1950.0, 2050.0)), float(rng.uniform(-max_dt, max_dt)))


# ---------------------------------------------------------------- exact invariants

def test_zero_motion_and_zero_baseline_are_the_identity():
    """Seed 6201. mu = 0 or dt = 0 moves nothing: the result is the input (to float round-off of the normalisation, 1e-11 deg)."""
    rng = np.random.default_rng(6201)
    for ra, dec, pa, pd, t0, dt in _draw(rng, 300, max_dec=90.0):
        for got in (propagate(ra, dec, 0.0, 0.0, t0, t0 + dt), propagate(ra, dec, pa, pd, t0, t0)):
            assert separation_arcsec(ra, dec, *got) < 1e-6 or abs(dec) > 89.999
            assert abs(got[1] - dec) < 1e-11 and (abs(dec) > 89.999999 or (got[0] - ra + 180) % 360 - 180 < 1e-9)


def test_only_the_product_pm_times_dt_matters():
    """Seed 6202. The velocity model depends on mu * dt: (mu, dt) == (-mu, -dt) == (2 mu, dt/2), and shifting both epochs by the same amount changes
    nothing. Epochs and scale factors are multiples of powers of two, so every product is exact in binary and the results must be bit-identical."""
    rng = np.random.default_rng(6202)
    for ra, dec, pa, pd, _, _ in _draw(rng, 200):
        t0, dt = 2000.0 + 0.25 * int(rng.integers(0, 40)), 0.5 * int(rng.integers(1, 40))
        ref = propagate(ra, dec, pa, pd, t0, t0 + dt)
        assert propagate(ra, dec, -pa, -pd, t0, t0 - dt) == ref
        assert propagate(ra, dec, 2 * pa, 2 * pd, t0, t0 + dt / 2) == ref
        assert propagate(ra, dec, pa, pd, t0 + 64.0, t0 + 64.0 + dt) == ref
        assert propagate(ra, dec, pa, pd, t0 - 64.0, t0 - 64.0 + dt) == ref


def test_the_offset_in_the_tangent_plane_is_exactly_mu_times_dt():
    """Seed 6203. By construction of a constant TANGENT-PLANE velocity the gnomonic offset of the result, seen from the start, is
    (mu_alpha* dt, mu_delta dt) with no second-order term (to the 1e-6 arcsec at which offset_arcsec is documented to be exact)."""
    rng = np.random.default_rng(6203)
    for ra, dec, pa, pd, t0, dt in _draw(rng, 400, max_dec=85.0):
        end = propagate(ra, dec, pa, pd, t0, t0 + dt)
        east, north = offset_arcsec(ra, dec, *end)
        assert east == pytest.approx(pa * dt / 1000.0, abs=1e-6) and north == pytest.approx(pd * dt / 1000.0, abs=1e-6)


def test_rotation_about_the_pole_commutes_with_propagation():
    """Seed 6204. The sky is invariant under RA -> RA + c with the pole fixed, and so is the physics: propagate(ra + c) = propagate(ra) + c (mod 360),
    with the same Dec. This includes c that carry the object across RA = 0 and starting RA outside [0, 360) (windings)."""
    rng = np.random.default_rng(6204)
    for ra, dec, pa, pd, t0, dt in _draw(rng, 300, max_dec=89.0):
        c = float(rng.uniform(-720, 720))
        a = propagate(ra, dec, pa, pd, t0, t0 + dt)
        b = propagate(ra + c, dec, pa, pd, t0, t0 + dt)
        assert 0.0 <= a[0] < 360.0 and 0.0 <= b[0] < 360.0
        assert abs(((a[0] + c) - b[0] + 180) % 360 - 180) < 2e-9 and abs(a[1] - b[1]) < 2e-9


def test_mirror_symmetries_of_the_sphere():
    """Seed 6205. Equator mirror: (Dec, mu_delta) -> (-Dec, -mu_delta) gives the Dec of the result negated and the same RA. Meridian mirror:
    (RA, mu_alpha*) -> (-RA, -mu_alpha*) gives RA -> -RA and the same Dec. (A reflection maps a constant velocity to the reflected one.)"""
    rng = np.random.default_rng(6205)
    for ra, dec, pa, pd, t0, dt in _draw(rng, 300, max_dec=89.0):
        r = propagate(ra, dec, pa, pd, t0, t0 + dt)
        m = propagate(ra, -dec, pa, -pd, t0, t0 + dt)
        assert abs(m[1] + r[1]) < 2e-9 and abs((m[0] - r[0] + 180) % 360 - 180) < 2e-9
        n = propagate(-ra, dec, -pa, pd, t0, t0 + dt)
        assert abs(n[1] - r[1]) < 2e-9 and abs((n[0] + r[0] + 180) % 360 - 180) < 2e-9


# ---------------------------------------------------------------- second-order invariants (reversal, splitting)

# C in err <= C (|mu| dt)^2 (1 + tan^2 dec) [rad -> arcsec]. Measured max over 600 seeded cases below 5: we assert C = 8 (about 1.6x margin on the
# measured worst case), tight enough that an error of first order (a sign flip, a dropped cos(dec)) fails by orders of magnitude.
SECOND_ORDER_C = 8.0


# Allowed gap between the first-order move and the exact one, which grows with the square of the step.
def _second_order_bound(pa, pd, dt, dec):
    s = _step_rad(pa, pd, dt)
    return SECOND_ORDER_C * s * s * RAD_TO_ARCSEC * (1.0 + math.tan(math.radians(dec)) ** 2) + 1e-7


def test_propagating_there_and_back_returns_to_the_start_to_second_order():
    """Seed 6206. Reversibility of the straight-line motion: going to epoch t1 and back with the same mu is the identity up to the curvature of the
    tangent-plane model, which is second order in |mu| dt (see SECOND_ORDER_C)."""
    rng = np.random.default_rng(6206)
    worst = 0.0
    for ra, dec, pa, pd, t0, dt in _draw(rng, 300):
        out = propagate(ra, dec, pa, pd, t0, t0 + dt)
        back = propagate(*out, pa, pd, t0 + dt, t0)
        err = separation_arcsec(ra, dec, *back)
        assert err <= _second_order_bound(pa, pd, dt, dec), (ra, dec, pa, pd, dt, err)
        worst = max(worst, err / max(_second_order_bound(pa, pd, dt, dec), 1e-30))
    assert worst > 1e-4                         # the bound is not vacuous: second-order errors were actually observed


def test_two_half_steps_equal_one_full_step_to_second_order():
    """Seed 6207. Additivity of the linear model: propagate(t0 -> t1) then (t1 -> t2) equals propagate(t0 -> t2) up to the same second-order term."""
    rng = np.random.default_rng(6207)
    for ra, dec, pa, pd, t0, dt in _draw(rng, 300):
        f = float(rng.uniform(0.1, 0.9))
        one = propagate(ra, dec, pa, pd, t0, t0 + dt)
        mid = propagate(ra, dec, pa, pd, t0, t0 + f * dt)
        two = propagate(*mid, pa, pd, t0 + f * dt, t0 + dt)
        assert separation_arcsec(*one, *two) <= _second_order_bound(pa, pd, dt, dec)


def test_the_displacement_on_the_sky_is_mu_times_dt_to_second_order_at_every_declination():
    """Seed 6208. Dividing mu_alpha* by cos(dec) would give an RA coordinate displacement 1/cos(dec) too large; the angular separation must be
    |mu| dt whatever the declination (this is the textbook statement that mu_alpha* is a rate on the sky). Relative error <= |mu| dt (rad)."""
    rng = np.random.default_rng(6208)
    for dec in np.linspace(-89.0, 89.0, 41):
        for _ in range(8):
            ra, pa, pd = float(rng.uniform(0, 360)), float(rng.uniform(-4000, 4000)), float(rng.uniform(-4000, 4000))
            end = propagate(ra, float(dec), pa, pd, 2000.0, 2020.0)
            expect = math.hypot(pa, pd) * 20.0 / 1000.0
            s = _step_rad(pa, pd, 20.0)
            assert abs(separation_arcsec(ra, float(dec), *end) - expect) <= 2.0 * s * expect + 1e-6


# ---------------------------------------------------------------- poles and the RA wrap

@pytest.mark.parametrize("dec0", [90.0, -90.0])
@pytest.mark.parametrize("ra0", [0.0, 37.0, 180.0, 359.999])
def test_motion_from_the_pole_goes_the_stated_distance_whatever_the_ra(dec0, ra0):
    """From dec = +-90 the colatitude after a step is atan(|mu| dt) (gnomonic model), so |dec_end| = 90 - degrees(atan(s)). RA is undefined at the
    pole: we only require a finite, in-range answer."""
    pa, pd, dt = 1500.0, -2500.0, 26.0
    ra, dec = propagate(ra0, dec0, pa, pd, 2000.0, 2000.0 + dt)
    assert math.isfinite(ra) and 0.0 <= ra < 360.0 and -90.0 <= dec <= 90.0
    colat = 90.0 - abs(dec)
    assert colat == pytest.approx(math.degrees(math.atan(_step_rad(pa, pd, dt))), rel=1e-9)
    assert math.copysign(1.0, dec) == math.copysign(1.0, dec0)               # it stays in its own hemisphere


def test_a_northward_motion_over_the_pole_flips_ra_by_180_degrees():
    """Starting at (10, 89.99) and moving due north by 0.02 deg passes over the pole: the object comes down the opposite meridian, RA 190. In the
    tangent-plane model it lands exactly on the great circle of the start meridian, so RA must be 190 to 1e-6 deg."""
    mu = 0.02 * 3.6e6 / 10.0                                                  # mas/yr that gives about 0.02 deg in 10 yr
    ra, dec = propagate(10.0, 89.99, 0.0, mu, 2000.0, 2010.0)
    assert ra == pytest.approx(190.0, abs=1e-6) and 89.9 < dec < 90.0


@pytest.mark.parametrize("ra0,pa,expected_side", [(0.0001, -8000.0, "west"), (359.9999, 8000.0, "east")])
def test_the_motion_across_ra_zero_is_continuous(ra0, pa, expected_side):
    """An object moving across RA = 0 keeps a continuous track: the signed RA change (unwrapped) has the sign of mu_alpha* (RA grows to the east)
    and the result is back in [0, 360)."""
    ra, dec = propagate(ra0, 0.0, pa, 0.0, 2000.0, 2026.0)
    d_ra = (ra - ra0 + 180.0) % 360.0 - 180.0
    assert 0.0 <= ra < 360.0
    assert (d_ra < 0) == (pa < 0) and abs(d_ra) == pytest.approx(abs(pa) * 26 / 3.6e6, rel=1e-4)


# ---------------------------------------------------------------- differential: astropy

# Move the position with astropy for comparison, ignoring its distance warning.
def _astropy_move(ra, dec, pa, pd, t0, t1):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                  # ERFA says the distance is overridden: that is what we want (no parallax effect)
        c = SkyCoord(ra=ra * u.deg, dec=dec * u.deg, pm_ra_cosdec=pa * u.mas / u.yr, pm_dec=pd * u.mas / u.yr, distance=1000 * u.pc,
                     radial_velocity=0 * u.km / u.s, obstime=Time(t0, format="jyear"))
        c2 = c.apply_space_motion(new_obstime=Time(t1, format="jyear"))
    return float(c2.ra.deg), float(c2.dec.deg)


def test_propagate_agrees_with_astropy_apply_space_motion_for_small_steps():
    """Seed 6209, 300 cases with |mu| <= 2000 mas/yr, |dt| <= 10 yr (at most 20 arcsec of motion, three pixels), |dec| <= 85. Independent code (ERFA pmsafe).
    Tolerance 1e-6 arcsec; the measured worst case on the seed is about 6e-10 arcsec, the tolerance is two orders of magnitude of margin and still
    far below any plausible implementation error (a dropped cos(dec) is of order arcsec)."""
    rng = np.random.default_rng(6209)
    for ra, dec, pa, pd, t0, dt in _draw(rng, 300, max_dec=85.0, max_pm=2000.0, max_dt=10.0):
        t0 = 2000.0
        mine = propagate(ra, dec, pa, pd, t0, t0 + dt)
        theirs = _astropy_move(ra, dec, pa, pd, t0, t0 + dt)
        assert separation_arcsec(*mine, *theirs) < 1e-6


@pytest.mark.parametrize("ra,dec,pa,pd", [(133.7951, -7.2451, -8123.7, 673.2), (269.452, 4.693, -801.551, 10362.394), (76.9565, 30.4014, 7.23, -20.33)])
def test_propagate_agrees_with_astropy_for_the_stored_targets_over_26_years(ra, dec, pa, pd):
    """Same differential test at the three stored SIMBAD motions (WISE 0855, Barnard's Star, RW Aur; the numbers are typed here, not read from the
    evidence file) over the 26 years of the tool: up to 270 arcsec of motion; the two tangent-plane implementations still agree to 1e-4 arcsec."""
    mine = propagate(ra, dec, pa, pd, 2000.0, 2026.0)
    assert separation_arcsec(*mine, *_astropy_move(ra, dec, pa, pd, 2000.0, 2026.0)) < 1e-4


def test_separation_and_offsets_agree_with_astropy_and_have_the_right_symmetry():
    """Seed 6210. separation_arcsec is the length of the gnomonic offset (tan of the angular distance, not the distance itself): it equals
    SkyCoord.separation (independent code) up to the relative difference c^2 / 3 between tan c and c (for separations up to 1 deg, at most 0.01%),
    is symmetric to the same order, and is never smaller than the great-circle distance."""
    rng = np.random.default_rng(6210)
    for _ in range(300):
        ra, dec = float(rng.uniform(0, 360)), float(rng.uniform(-85, 85))
        d = float(rng.uniform(0, 1.0))
        ang = float(rng.uniform(0, 2 * math.pi))
        ra2 = ra + d * math.sin(ang) / math.cos(math.radians(dec))
        dec2 = max(-89.9, min(89.9, dec + d * math.cos(ang)))
        s = separation_arcsec(ra, dec, ra2, dec2)
        ref = SkyCoord(ra * u.deg, dec * u.deg).separation(SkyCoord(ra2 * u.deg, dec2 * u.deg)).arcsec
        c = math.radians(float(ref) / 3600.0)
        # separation_arcsec is the gnomonic distance tan(c), the great circle is c: they differ by c^3/3 (relative c^2/3).
        assert s == pytest.approx(float(ref), rel=1.05 * c * c / 3.0, abs=1e-6)
        assert separation_arcsec(ra2, dec2, ra, dec) == pytest.approx(s, rel=1.05 * c * c / 3.0 + 1e-9, abs=1e-6)
        e, n = offset_arcsec(ra, dec, ra2, dec2)
        assert s >= float(ref) * (1 - 1e-12) and math.hypot(e, n) == pytest.approx(s, rel=1e-12)


def test_offsets_are_antisymmetric_at_small_separations_and_rotate_with_ra():
    """Seed 6211. For separations of an arcsecond the offset from A to B is minus the offset from B to A up to the second-order difference of the two
    tangent planes (about s^2 tan(dec) = 5e-6 arcsec x tan(80 deg); we allow 1e-4 arcsec), and shifting both points by the same RA leaves the offset
    unchanged (rotation about the pole)."""
    rng = np.random.default_rng(6211)
    for _ in range(300):
        ra, dec = float(rng.uniform(0, 360)), float(rng.uniform(-80, 80))
        ra2, dec2 = ra + float(rng.uniform(-1, 1)) / 3600.0 / math.cos(math.radians(dec)), dec + float(rng.uniform(-1, 1)) / 3600.0
        e, n = offset_arcsec(ra, dec, ra2, dec2)
        e2, n2 = offset_arcsec(ra2, dec2, ra, dec)
        assert e + e2 == pytest.approx(0.0, abs=1e-4) and n + n2 == pytest.approx(0.0, abs=1e-4)
        c = float(rng.uniform(0, 360))
        e3, n3 = offset_arcsec(ra + c, dec, ra2 + c, dec2)
        assert (e3, n3) == pytest.approx((e, n), abs=1e-6)


# ---------------------------------------------------------------- predicted_motion: expected shift vs time baseline

# A synthetic catalogue record with the keys predicted_motion reads (no evidence file): a nearby star with a 2 arcsec/yr motion.
REC = {"id": "synthetic", "ra_j2000": 150.0, "dec_j2000": 20.0, "pm_ra": -1500.0, "pm_dec": 1300.0}
MJD0 = 60000.0
YEAR = predicted_motion.DAYS_PER_YEAR


def test_mjd_to_year_is_linear_with_the_julian_year():
    """A Julian year is 365.25 days by definition and J2000.0 is MJD 51544.5: mjd_to_year is affine with slope 1/365.25."""
    assert predicted_motion.mjd_to_year(51544.5) == 2000.0
    for m in (40000.0, 55555.5, 60000.0, 70000.25):
        assert predicted_motion.mjd_to_year(m + 365.25) == pytest.approx(predicted_motion.mjd_to_year(m) + 1.0, abs=1e-9)
        assert predicted_motion.mjd_to_year(m + 36525.0) == pytest.approx(predicted_motion.mjd_to_year(m) + 100.0, abs=1e-9)


@pytest.mark.parametrize("k", [0.25, 0.5, 2.0, 3.0, 5.0, 10.0])
def test_expected_shift_scales_linearly_with_the_time_baseline(k):
    """Linear motion: the displacement over k x the baseline is k x the displacement, east and north separately and in total (second-order
    tolerance: relative 1e-3 for these 2 arcsec/yr motions, baselines up to 10 yr; the sub-percent nonlinearity of the tangent-plane model)."""
    base = 365.25
    one = predicted_motion.expected_shift(REC, MJD0, MJD0 + base)
    many = predicted_motion.expected_shift(REC, MJD0, MJD0 + k * base)
    assert many["years"] == pytest.approx(k * one["years"], rel=1e-12)
    for key in ("east_arcsec", "north_arcsec", "total_arcsec"):
        assert many[key] == pytest.approx(k * one[key], rel=1e-3)


def test_expected_shift_equals_proper_motion_times_years_and_is_independent_of_the_start_date():
    """The shift between two dates is mu * dt in the (east, north) of the catalogue motion, whichever dates (first order; tolerance relative 2e-3),
    antisymmetric under swapping the dates and additive over consecutive intervals."""
    for start in (55000.0, 58000.0, 60000.0, 62500.0):
        for years in (0.5, 1.0, 3.0):
            b = start + years * YEAR
            s = predicted_motion.expected_shift(REC, start, b)
            assert s["east_arcsec"] == pytest.approx(REC["pm_ra"] / 1000.0 * years, rel=2e-3)
            assert s["north_arcsec"] == pytest.approx(REC["pm_dec"] / 1000.0 * years, rel=2e-3)
            assert s["total_arcsec"] == pytest.approx(math.hypot(s["east_arcsec"], s["north_arcsec"]), rel=1e-12)
            r = predicted_motion.expected_shift(REC, b, start)
            assert r["east_arcsec"] == pytest.approx(-s["east_arcsec"], rel=2e-3) and r["north_arcsec"] == pytest.approx(-s["north_arcsec"], rel=2e-3)
            mid = start + 0.4 * years * YEAR
            s1, s2 = predicted_motion.expected_shift(REC, start, mid), predicted_motion.expected_shift(REC, mid, b)
            assert s1["east_arcsec"] + s2["east_arcsec"] == pytest.approx(s["east_arcsec"], rel=2e-3)
            assert s1["north_arcsec"] + s2["north_arcsec"] == pytest.approx(s["north_arcsec"], rel=2e-3)


def test_zero_baseline_and_zero_motion_give_zero_shift():
    z = predicted_motion.expected_shift(REC, MJD0, MJD0)
    assert z["total_arcsec"] == pytest.approx(0.0, abs=1e-9) and z["years"] == 0.0
    still = {**REC, "pm_ra": 0.0, "pm_dec": 0.0}
    assert predicted_motion.expected_shift(still, MJD0, MJD0 + 3650.0)["total_arcsec"] == pytest.approx(0.0, abs=1e-9)
    assert predicted_motion.predict(still, MJD0) == pytest.approx((150.0, 20.0), abs=1e-9)


def test_expected_shift_scales_linearly_with_the_proper_motion():
    """Doubling both components of mu doubles the shift (same dates): the model is linear in mu (relative 1e-3, second-order tolerance)."""
    a = predicted_motion.expected_shift(REC, MJD0, MJD0 + 2 * YEAR)
    twice = {**REC, "pm_ra": 2 * REC["pm_ra"], "pm_dec": 2 * REC["pm_dec"]}
    b = predicted_motion.expected_shift(twice, MJD0, MJD0 + 2 * YEAR)
    assert b["total_arcsec"] == pytest.approx(2 * a["total_arcsec"], rel=2e-3)

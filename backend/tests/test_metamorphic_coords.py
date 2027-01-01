"""Metamorphic and property tests of hipparchus.coords (parse / format of RA and Dec).

Every invariant below follows from the definition of the angle units, not from the implementation:
  * 24 h = 360 deg and 1 h = 15 deg, so the same angle written in hours, in degrees or sexagesimally must parse to the same number;
  * the sign of a declination belongs to the whole angle, so negating the text negates the value, including for -0d30m;
  * RA is periodic with period 360 deg, so formatting must not depend on the winding number;
  * formatting rounds ONCE to the finest displayed digit, so format(parse(format(x))) == format(x) (idempotence) and the round-trip error is at
    most half of the last printed digit.
Existing tests (test_coords.py) already cover the official coordinates, the spellings, one 2000-point round trip with a different seed, the
carry of 60 s and the error messages. We add: idempotence, winding-number invariance, cross-spelling equivalence, sign symmetry, carry on a grid
of edge values, a seeded fuzz of the parser (never anything but CoordinateError, accepted values always in range) and decimals 0..6.
All randomness is numpy.random.default_rng with the seed stated in the test (hypothesis is not installed).
"""

import math
import re

import numpy as np
import pytest
from hipparchus.coords import (
    CoordinateError,
    format_dec,
    format_ra,
    parse_dec,
    parse_dec_detail,
    parse_position,
    parse_ra,
    parse_ra_detail,
)

ARCSEC = 1.0 / 3600.0


# Smallest angle between two directions in degrees, wrapping at 360.
def _angdiff(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


# ---------------------------------------------------------------- round trip and idempotence (seeded)

@pytest.mark.parametrize("decimals", [0, 1, 2, 3, 4, 5, 6])
def test_ra_round_trip_error_is_half_the_last_digit_and_format_is_idempotent(decimals):
    """Seed 5101. Formatting rounds once, so |parse(format(x)) - x| <= half of the last printed digit (in degrees: x15 for time seconds)
    and a second format/parse/format cycle reproduces the first text exactly (rounding to a lattice is idempotent)."""
    rng = np.random.default_rng(5101)
    half_digit_deg = 15.0 * 0.5 * 10.0 ** (-decimals) / 3600.0
    for ra in rng.uniform(0.0, 360.0, 2000):
        text = format_ra(float(ra), decimals)
        back = parse_ra(text)
        assert 0.0 <= back < 360.0
        assert _angdiff(back, ra) <= half_digit_deg * (1 + 1e-9) + 1e-12
        assert format_ra(back, decimals) == text


@pytest.mark.parametrize("decimals", [0, 1, 2, 3, 4, 5, 6])
def test_dec_round_trip_error_is_half_the_last_digit_and_format_is_idempotent(decimals):
    """Seed 5102, same argument for the declination (degrees, so the last digit is arcseconds)."""
    rng = np.random.default_rng(5102)
    half_digit_deg = 0.5 * 10.0 ** (-decimals) / 3600.0
    for dec in rng.uniform(-90.0, 90.0, 2000):
        text = format_dec(float(dec), decimals)
        back = parse_dec(text)
        assert -90.0 <= back <= 90.0
        assert abs(back - dec) <= half_digit_deg * (1 + 1e-9) + 1e-12
        assert format_dec(back, decimals) == text


def test_two_thousand_random_positions_survive_the_pair_round_trip():
    """Seed 5103: 2000 positions drawn uniformly on the sphere (dec = asin(u), not uniform in dec) through parse_position(format, format)."""
    rng = np.random.default_rng(5103)
    ra = rng.uniform(0.0, 360.0, 2000)
    dec = np.degrees(np.arcsin(rng.uniform(-1.0, 1.0, 2000)))
    for a, d in zip(ra, dec):
        pa, pd = parse_position(format_ra(float(a), 4), format_dec(float(d), 3))
        assert _angdiff(pa, a) <= 15 * 0.5e-4 / 3600 * (1 + 1e-9) + 1e-12
        assert abs(pd - d) <= 0.5e-3 / 3600 * (1 + 1e-9) + 1e-12


# ---------------------------------------------------------------- RA periodicity and wrap

def test_format_ra_does_not_depend_on_the_winding_number():
    """Seed 5104. RA is periodic in 360 deg, so x, x + 360 and x - 360 name the same meridian and must print the same text. (Adding 360 loses
    about 1e-14 deg of the mantissa; the draws stay away from the rounding lattice by construction: we test the 3-decimal lattice at 1e-3 s
    spacing = 4e-6 deg, ten orders above that loss.)"""
    rng = np.random.default_rng(5104)
    for x in rng.uniform(0.0, 360.0, 500):
        x = float(x)
        assert format_ra(x + 360.0) == format_ra(x) == format_ra(x - 360.0)


@pytest.mark.parametrize("deg,expected", [
    (0.0, "00h00m00.000s"), (-0.0, "00h00m00.000s"), (360.0, "00h00m00.000s"), (720.0, "00h00m00.000s"), (-360.0, "00h00m00.000s"),
    (15.0, "01h00m00.000s"), (359.99999999, "00h00m00.000s"),           # rounds up to 24 h, which is 0 h (wrap AFTER rounding)
    (359.9999, "23h59m59.976s"),        # 1e-4 deg short of 24 h = 0.36 arcsec = 0.024 s of time
    (15.0 * (23 + 59 / 60 + 59.9996 / 3600), "00h00m00.000s"),            # 23h59m59.9996s: carry through every field and wrap
    (15.0 * (7 + 59 / 60 + 59.9996 / 3600), "08h00m00.000s"),             # carry from seconds into minutes into hours
    (15.0 * (7 + 59 / 60 + 59.9994 / 3600), "07h59m59.999s"),             # just below the carry threshold: no carry
])
def test_format_ra_edge_values(deg, expected):
    """The expected strings are derived by hand: 1 h = 15 deg, rounding at 1e-3 s, carry 60 s -> 1 min, 60 min -> 1 h, 24 h -> 0 h."""
    assert format_ra(deg) == expected


@pytest.mark.parametrize("deg", [0.0, 15.0 * (23 + 59 / 60 + 59.9996 / 3600), 359.99999999, 15.0 * 7.99999999])
def test_wrap_edge_values_stay_in_the_half_open_interval_after_a_round_trip(deg):
    """Whatever the carry does, the parsed RA lies in [0, 360): 24 h must never come back as 360."""
    back = parse_ra(format_ra(deg))
    assert 0.0 <= back < 360.0


def test_ra_24h_and_360_degrees_are_the_same_meridian():
    """24 h = 360 deg by definition; both spellings give 0 and are read in their own unit."""
    assert parse_ra("24h") == 0.0 == parse_ra("360") == parse_ra("360d") == parse_ra("24:00:00")
    assert parse_ra_detail("24h").read_as == "hours" and parse_ra_detail("360").read_as == "degrees"
    for bad in ("24h00m00.001s", "360.0000001", "24.1h"):
        with pytest.raises(CoordinateError):
            parse_ra(bad)


# ---------------------------------------------------------------- the same angle in different spellings

def test_hours_degrees_and_sexagesimal_spellings_of_one_angle_agree():
    """Seed 5105. 1 h = 15 deg and 1 deg = 60 arcmin: 'HHhMMmSS.sss', 'HH MM SS.sss', 'HH:MM:SS.sss', '{x}h' and '{15 x}d' are one angle.
    The first three evaluate the same arithmetic, so they must be bit-identical; the decimal ones agree to the float error of the text."""
    rng = np.random.default_rng(5105)
    for _ in range(300):
        h, m = int(rng.integers(0, 24)), int(rng.integers(0, 60))
        s = float(rng.integers(0, 59999)) / 1000.0
        a, b, c = parse_ra(f"{h:02d}h{m:02d}m{s:06.3f}s"), parse_ra(f"{h:02d} {m:02d} {s:06.3f}"), parse_ra(f"{h:02d}:{m:02d}:{s:06.3f}")
        assert a == b == c
        hours = h + m / 60.0 + s / 3600.0
        assert parse_ra(f"{hours!r}h") == pytest.approx(a, abs=1e-12)
        assert parse_ra(f"{15 * hours!r}d") == pytest.approx(a, abs=1e-12)
        assert parse_ra(f"{15 * hours!r}") == pytest.approx(a, abs=1e-12)


def test_plain_decimal_text_round_trips_exactly_through_repr():
    """Seed 5106. A decimal number is read as float(text), so repr(x) must give x back bit for bit (RA in degrees, Dec in degrees)."""
    rng = np.random.default_rng(5106)
    for x in rng.uniform(0.0, 359.999999, 300):
        assert parse_ra(repr(float(x))) == float(x)
    for x in rng.uniform(-90.0, 90.0, 300):
        assert parse_dec(repr(float(x))) == float(x)


def test_unicode_primes_signs_and_degree_signs_change_nothing():
    """Seed 5107. Copy-paste variants of the minus, the primes and the degree sign are the same characters semantically: every spelling must
    parse to the value of its ASCII form. We rewrite each ASCII text with every variant of every symbol and compare."""
    rng = np.random.default_rng(5107)
    minus = ["-", "−", "–", "—", "‐", "‑"]
    prime = ["'", "′", "’", "‘", "ʹ", "´", "ʼ"]
    dprime = ['"', "″", "”", "“", "ʺ"]
    degree = ["°", "º", "˚", "∘"]
    for _ in range(200):
        d, m, s = int(rng.integers(0, 90)), int(rng.integers(0, 60)), float(rng.integers(0, 5999)) / 100.0
        sign = "-" if rng.random() < 0.5 else "+"
        ref = parse_dec(f"{sign}{d}d{m}'{s:.2f}\"")
        for mi in minus if sign == "-" else ["+"]:
            for pr in prime:
                for dp in dprime:
                    for dg in degree:
                        assert parse_dec(f"{mi}{d}{dg}{m}{pr}{s:.2f}{dp}") == ref
    # RA in degrees with primes: 133d47'42.5" has the same value however the symbols are typed.
    ref = parse_ra("133d47'42.5\"")
    for pr in prime:
        for dp in dprime:
            for dg in degree:
                assert parse_ra(f"133{dg}47{pr}42.5{dp}") == ref
    assert parse_dec("−07°14′42.53″") == parse_dec("-7d14m42.53s")


def test_the_sign_belongs_to_the_whole_angle():
    """Seed 5108. -(d m s) = -d - m/60 - s/3600 by definition of a signed sexagesimal angle, so negating the text negates the value, also for
    d = 0 where the degrees field alone cannot carry a sign (-0d30m00s is -0.5 deg)."""
    rng = np.random.default_rng(5108)
    for _ in range(500):
        d, m, s = int(rng.integers(0, 90)), int(rng.integers(0, 60)), float(rng.integers(0, 5999)) / 100.0
        pos = parse_dec(f"+{d}d{m}m{s}s")
        assert parse_dec(f"-{d}d{m}m{s}s") == -pos
        assert pos == pytest.approx(d + m / 60 + s / 3600, abs=1e-12)
    assert parse_dec("-0d30m00s") == -0.5 and parse_dec("+0d30m00s") == 0.5
    assert parse_dec("-00:00:01") == pytest.approx(-ARCSEC)


def test_negative_zero_declination_is_a_plain_zero():
    """-0 declination is the equator: it must compare equal to 0 and carry no sign bit, in every spelling and after formatting."""
    for t in ("-0", "-0.0", "-0d", "-00:00:00", "-0d0m0s", "−0", "+0"):
        v = parse_dec(t)
        assert v == 0.0 and math.copysign(1.0, v) == 1.0
    assert format_dec(-0.0) == "+00d00m00.00s" == format_dec(0.0)
    assert format_dec(-1e-9) == "+00d00m00.00s"           # rounds to zero: no '-00d00m00.00s'
    assert format_dec(-0.005 * ARCSEC * 1.0001) == "-00d00m00.01s" and format_dec(-0.005 * ARCSEC * 0.9999) == "+00d00m00.00s"   # the rounding threshold is 0.005 arcsec


def test_format_dec_sign_symmetry_and_poles():
    """Seed 5109. For a non-zero printed value, negating the declination flips only the sign character; the poles print and re-parse."""
    rng = np.random.default_rng(5109)
    for x in rng.uniform(0.001, 90.0, 500):
        p, n = format_dec(float(x)), format_dec(-float(x))
        assert p[0] == "+" and n[0] == "-" and p[1:] == n[1:]
        assert parse_dec(n) == -parse_dec(p)
    assert format_dec(90.0) == "+90d00m00.00s" and format_dec(-90.0) == "-90d00m00.00s"
    assert parse_dec("+90d00m00.00s") == 90.0 and parse_dec("-90d00m00.00s") == -90.0
    assert format_dec(89.9999999999) == "+90d00m00.00s"                   # carry up to the pole: still parseable, still within 90
    assert parse_dec(format_dec(89.9999999999)) == 90.0
    for bad in (90.0000001, -90.0000001, math.inf, -math.inf, math.nan):
        with pytest.raises(CoordinateError):
            format_dec(bad)


@pytest.mark.parametrize("deg,expected", [
    (29.99999999, "+30d00m00.00s"), (-29.99999999, "-30d00m00.00s"), (0.99999999, "+01d00m00.00s"),
    (0.0 + (59 + 59.996 / 60) / 60, "+01d00m00.00s"), (-(0.0 + (59 + 59.996 / 60) / 60), "-01d00m00.00s"),
    (10 + 59 / 60 + 59.9951 / 3600, "+11d00m00.00s"), (10 + 59 / 60 + 59.9949 / 3600, "+10d59m59.99s")])
def test_format_dec_carry_edge_values(deg, expected):
    """Hand-derived: rounding at 0.01 arcsec, carry 100 -> 1 s, 60 s -> 1 min, 60 min -> 1 deg; the sign is that of the input."""
    assert format_dec(deg) == expected


def test_fractional_seconds_never_reach_sixty():
    """Seed 5110. On a grid concentrated just below the carry thresholds no printed field is 60 (the parser would refuse it)."""
    rng = np.random.default_rng(5110)
    for _ in range(3000):
        base = float(rng.integers(0, 24 * 60)) / 60.0               # whole minutes of an hour
        tiny = float(rng.uniform(-3e-9, 3e-9))                      # a few 1e-5 seconds around the minute boundary
        t = format_ra(15.0 * (base + tiny) % 360.0 if base + tiny >= 0 else 0.0)
        h, m, sec = re.fullmatch(r"(\d\d)h(\d\d)m(\d\d\.\d+)s", t).groups()
        assert int(h) < 24 and int(m) < 60 and float(sec) < 60.0
        td = format_dec(max(-90.0, min(90.0, (base % 90.0) + tiny)))
        d_, m_, s_ = re.fullmatch(r"[+-](\d\d)d(\d\d)m(\d\d\.\d+)s", td).groups()
        assert int(d_) <= 90 and int(m_) < 60 and float(s_) < 60.0
        parse_ra(t), parse_dec(td)                                  # both must be accepted by the parser


# ---------------------------------------------------------------- fuzz of the parser

def test_parser_only_raises_coordinate_error_and_accepts_only_in_range_values():
    """Seed 5111. A property of every parser that is shown to users: whatever the text, the outcome is a value in range or a CoordinateError
    (never ValueError from float(), IndexError, OverflowError ...). The alphabet mixes digits, signs, unit letters, colons, primes and spaces."""
    rng = np.random.default_rng(5111)
    alphabet = list("0123456789  ..+--:hdmsHDMS'\"′″−°eE")
    accepted_ra = accepted_dec = 0
    for _ in range(6000):
        n = int(rng.integers(1, 20))
        text = "".join(alphabet[i] for i in rng.integers(0, len(alphabet), n))
        for fn, lo, hi, hi_open in ((parse_ra, 0.0, 360.0, True), (parse_dec, -90.0, 90.0, False)):
            try:
                v = fn(text)
            except CoordinateError:
                continue
            assert math.isfinite(v) and lo <= v and (v < hi if hi_open else v <= hi), (fn.__name__, text, v)
            accepted_ra += fn is parse_ra
            accepted_dec += fn is parse_dec
    assert accepted_ra > 50 and accepted_dec > 50                    # the fuzz is not vacuous: plenty of strings were accepted


@pytest.mark.parametrize("bad", ["", " ", "nan", "inf", "-inf", "1e5", "1e400", "08:55:", "8h 55m 10s 3", "1.5 20", "12h30m60s", "12h60m00s",
                                 "--5", "5-", "1,2", "x" * 65, None, True, False])
def test_garbage_is_refused_with_a_coordinate_error(bad):
    """Each of these is not an angle: refusing it is the contract ('we never guess')."""
    with pytest.raises(CoordinateError):
        parse_ra(bad)
    with pytest.raises(CoordinateError):
        parse_dec(bad)


def test_parse_ra_detail_reports_the_unit_it_used():
    """The unit label must follow the spelling rule documented in the module: plain -> degrees, 'h' or sexagesimal -> hours, 'd' -> degrees."""
    assert parse_ra_detail("133.5").read_as == "degrees"
    assert parse_ra_detail("8.9h").read_as == "hours"
    assert parse_ra_detail("08 55 10").read_as == "hours"
    assert parse_ra_detail("133d47m").read_as == "degrees"
    assert parse_dec_detail("-7").read_as == "degrees" and parse_dec_detail("-7 14 42").read_as == "sexagesimal degrees"

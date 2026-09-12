"""Coordinate parser: spellings, the RA rule (sexagesimal/h = hours, plain number = degrees), ranges, signs, carries and round trips. Offline, no fixtures."""

import math
import random

import pytest
from hipparchus import coords
from hipparchus.coords import (
    CoordinateError,
    format_dec,
    format_ra,
    parse_dec,
    parse_ra,
    parse_ra_detail,
)

# The official WISE 0855 coordinates as the challenge page prints them, and their exact decimal values.
OFFICIAL_RA, OFFICIAL_DEC = "08h55m10.831s", "-7d14m42.53s"
RA_DEG, DEC_DEG = 133.7951291667, -7.2451472222


def test_official_wise0855_coordinates_exactly():
    assert parse_ra(OFFICIAL_RA) == pytest.approx(RA_DEG, abs=5e-11)
    assert parse_dec(OFFICIAL_DEC) == pytest.approx(DEC_DEG, abs=5e-11)
    assert parse_ra(OFFICIAL_RA) == pytest.approx((8 + 55 / 60 + 10.831 / 3600) * 15, abs=1e-12)
    assert coords.parse_position(OFFICIAL_RA, OFFICIAL_DEC) == (parse_ra(OFFICIAL_RA), parse_dec(OFFICIAL_DEC))


@pytest.mark.parametrize("text", ["08h55m10.831s", "08 55 10.831", "08:55:10.831", "8h55m10.831s", "8 55 10.831", "08h 55m 10.831s",
                                  "08H55M10.831S", "  08:55:10.831  ", "08h55m10.831", "8:55:10.831", "08 55 10.831"])
def test_ra_spellings_in_hours(text):
    a = parse_ra_detail(text)
    assert a.degrees == pytest.approx(RA_DEG, abs=5e-11) and a.read_as == "hours"


@pytest.mark.parametrize("text", ["-7d14m42.53s", "-07:14:42.53", "-07 14 42.53", "-7°14′42.53″", "−7°14′42.53″", "-7d 14m 42.53s",
                                  "-7 14' 42.53\"", "-07d14m42.53", "-7°14’42.53”", "-7º14'42.53\""])
def test_dec_spellings_with_unicode_primes_and_minus(text):
    assert parse_dec(text) == pytest.approx(DEC_DEG, abs=5e-11)


def test_plain_number_ra_is_degrees_and_h_or_sexagesimal_is_hours():
    assert parse_ra_detail("133.7951291667") == (133.7951291667, "degrees")
    assert parse_ra_detail("133.7951291667d").read_as == "degrees"
    assert parse_ra("8.9196752778h") == pytest.approx(RA_DEG, abs=1e-8)
    # The same digits mean different things by the rule: "8.92" is 8.92 DEGREES, "8.92h" is 8.92 HOURS, "8 55" is 8h55m.
    assert parse_ra("8.92") == 8.92 and parse_ra("8.92h") == pytest.approx(133.8)
    assert parse_ra("8 55") == pytest.approx(133.75)
    assert parse_ra("133d47m42.4650s") == pytest.approx(RA_DEG, abs=2e-7) and parse_ra_detail("133d47m42s").read_as == "degrees"


def test_decimal_dec_and_signs():
    assert parse_dec("-7.2451472222") == DEC_DEG and parse_dec("+7.5") == 7.5 and parse_dec("7.5") == 7.5
    assert parse_dec("-7.2451472222") < 0


def test_negative_zero_degrees_keeps_its_sign():
    # The degrees field is zero, so only the sign in the text says "south": we must not lose it.
    assert parse_dec("-0d30m00s") == -0.5 and parse_dec("-00:30:00") == -0.5 and parse_dec("-0 30 00") == -0.5
    assert parse_dec("-0d00m36s") == pytest.approx(-0.01)
    assert parse_dec("+0d30m00s") == 0.5
    z = parse_dec("-0d00m00s")
    assert z == 0.0 and math.copysign(1, z) == 1.0              # a true zero is +0.0, never -0.0


def test_seconds_carry_when_formatting_and_60_is_refused_when_parsing():
    # 59.9995 s is a valid input.
    assert parse_ra("08h55m59.9995s") == pytest.approx(15 * (8 + 55 / 60 + 59.9995 / 3600), abs=1e-12)
    # Shown with 3 decimals, 59.9996 s must carry into the minute, never print "60.000".
    deg = 15 * (8 + 55 / 60 + 59.9996 / 3600)
    assert format_ra(deg) == "08h56m00.000s"
    deg = 15 * (8 + 59 / 60 + 59.9996 / 3600)
    assert format_ra(deg) == "09h00m00.000s"
    assert format_dec(-(7 + 14 / 60 + 59.999 / 3600)) == "-07d15m00.00s"
    assert format_dec(-(7 + 59 / 60 + 59.9996 / 3600), 3) == "-08d00m00.000s"
    assert "60" not in format_ra(15 * (8 + 55 / 60 + 59.9996 / 3600)).replace("08h56m00.000s", "")
    for bad in ("08h55m60s", "08:55:60.000", "08h60m00s"):
        with pytest.raises(CoordinateError, match="below 60"):
            parse_ra(bad)
    with pytest.raises(CoordinateError, match="below 60"):
        parse_dec("-7d14m60s")


def test_ra_24h_wraps_and_beyond_is_an_error():
    assert parse_ra("24h00m00s") == 0.0 and parse_ra("24:00:00") == 0.0 and parse_ra("360") == 0.0 and parse_ra("24h") == 0.0
    assert parse_ra("23h59m59.999s") == pytest.approx(360 - 15 * 0.001 / 3600, abs=1e-9)
    assert format_ra(359.99999999) == "00h00m00.000s"          # rounds up to a full turn: wraps to 0, not "24h00m00.000s"
    assert format_ra(0.0) == "00h00m00.000s" and format_ra(-15.0) == "23h00m00.000s"
    for bad, msg in (("24h00m00.001s", "outside 0 to 24h"), ("25h", "outside 0 to 24h"), ("360.0001", "outside 0 to 360"), ("-1", "negative"), ("-0h30m", "negative")):
        with pytest.raises(CoordinateError, match=msg):
            parse_ra(bad)


def test_dec_limits_plus_minus_90():
    assert parse_dec("90") == 90.0 and parse_dec("-90") == -90.0 and parse_dec("+90d00m00s") == 90.0 and parse_dec("-90:00:00.000") == -90.0
    for bad in ("90d00m00.01s", "-90:00:01", "90.0000001", "-91", "100"):
        with pytest.raises(CoordinateError, match="beyond"):
            parse_dec(bad)
    assert format_dec(90.0) == "+90d00m00.00s" and format_dec(-90.0) == "-90d00m00.00s"
    with pytest.raises(CoordinateError):
        format_dec(90.1)


@pytest.mark.parametrize("text,fragment", [
    ("", "empty"), ("   ", "empty"), (None, "empty"), ("abc", "not a number"), ("8h55m10s extra", "not a number"), ("1 2 3 4", "not a number"),
    ("08:55:", "colon"), ("08h55:10", "mixes colons"), ("10.5 20", "only the last field"), ("1e3", "not a number"), ("nan", "not a number"),
    ("inf", "not a number"), ("0x10", "not a number"), ("--5", "not a number"), ("8h55m10s,", "not a number"), ("8,5", "not a number"),
    ("x" * 80, "too long")])
def test_precise_error_messages_for_ra(text, fragment):
    with pytest.raises(CoordinateError) as e:
        parse_ra(text)
    assert fragment in str(e.value) and "Right ascension" in str(e.value)


def test_dec_rejects_hours_and_malformed_text():
    for text, frag in (("7h14m", "hours"), ("-7d14m42.53s ,", "not a number"), ("7:", "colon"), ("--7", "not a number"), ("", "empty")):
        with pytest.raises(CoordinateError, match=frag):
            parse_dec(text)
    assert issubclass(CoordinateError, ValueError)


def test_error_message_names_the_value_and_the_accepted_forms():
    with pytest.raises(CoordinateError) as e:
        parse_ra("361")
    assert "361" in str(e.value) and "plain number is read as degrees" in str(e.value)
    with pytest.raises(CoordinateError) as e:
        parse_ra("banana")
    assert "banana" in str(e.value) and "08h55m10.831s" in str(e.value)


def test_numeric_inputs_are_accepted_as_degrees():
    assert parse_ra(133.7951291667) == 133.7951291667 and parse_dec(-7.25) == -7.25 and parse_dec(0) == 0.0
    with pytest.raises(CoordinateError):
        parse_ra(True)


def test_format_matches_the_official_text():
    assert format_ra(RA_DEG) == "08h55m10.831s"
    assert format_dec(DEC_DEG) == "-07d14m42.53s"
    assert format_dec(-0.0001 / 3600) == "+00d00m00.00s"            # rounds to zero: no "-00d00m00.00s"
    assert format_dec(-0.5) == "-00d30m00.00s" and format_dec(0.0) == "+00d00m00.00s"


def test_round_trip_random_positions():
    rng = random.Random(20261126)
    for _ in range(2000):
        ra, dec = rng.uniform(0, 360), rng.uniform(-90, 90)
        back_ra, back_dec = parse_ra(format_ra(ra, 4)), parse_dec(format_dec(dec, 3))
        assert abs((back_ra - ra + 180) % 360 - 180) <= 15 * 0.5e-4 / 3600 + 1e-9        # half the last printed digit, in degrees
        assert abs(back_dec - dec) <= 0.5e-3 / 3600 + 1e-9
    # Formatting a value that was parsed from text gives the text back (the five official-style spellings).
    for t in ("00h00m00.000s", "12h30m45.500s", "23h59m59.999s"):
        assert format_ra(parse_ra(t)) == t
    for t in ("-00d00m00.01s", "+45d00m00.00s", "-89d59m59.99s"):
        assert format_dec(parse_dec(t)) == t

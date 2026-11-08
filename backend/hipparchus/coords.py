"""Reading and writing sky coordinates: decimal degrees or sexagesimal, in the spellings people actually type.

Pipeline stage: OBSERVE (input parsing).
Inputs : a coordinate string typed by a user, in decimal or sexagesimal form.
Outputs: RA and Dec in decimal degrees, or a refusal that says what was wrong.


The rule for Right Ascension (RA) is the one every catalogue and the official challenge page use, and it is the same in the page's help text:

  * RA written SEXAGESIMALLY ("08h55m10.831s", "08 55 10.831", "08:55:10.831") is read as HOURS, minutes and seconds of time;
  * RA written with an 'h' unit ("8.919675h") is read as HOURS;
  * RA written as a PLAIN NUMBER ("133.795129") is read as DEGREES;
  * RA written with a 'd', 'deg' or degree sign ("133d47m42.5s", "133.795d") is read as degrees, and then 360 deg = 24 h.

Declination (Dec) is always degrees, decimal or sexagesimal ("-7d14m42.53s", "-07:14:42.53", "-07 14 42.53"). The sign belongs to the whole
angle: "-0d30m00s" is -0.5 deg, not +0.5 (the degrees field alone cannot carry a sign when it is zero, so we read the sign from the text).

We accept the Unicode primes and signs that copy-paste produces (′ ″ ’ ” ° º and the minus sign U+2212) and reject everything else with a message
that says what was wrong and what we expected. We never guess: an ambiguous string is an error, not a silent reinterpretation.
"""

from __future__ import annotations

import math
import re
from typing import NamedTuple

MAX_LENGTH = 64


class CoordinateError(ValueError):
    """The text is not a valid RA or Dec; the message is meant to be shown to the user as it is."""


# A parsed angle in degrees plus a note on how the text was read.
class Angle(NamedTuple):
    degrees: float
    read_as: str        # "degrees", "hours" or "sexagesimal degrees": how we interpreted the text (shown to the user)


# Copy-paste produces typographic variants of the signs and primes; we map them to ASCII before anything else.
_NORMALISE = str.maketrans({
    "′": "'", "’": "'", "‘": "'", "ʹ": "'", "´": "'", "ʼ": "'",      # prime and apostrophes -> arcminute / minute of time
    "″": '"', "”": '"', "“": '"', "ʺ": '"',                                      # double prime and quotes -> arcsecond / second of time
    "º": "°", "˚": "°", "∘": "°",                                      # ordinal indicator, ring above, ring operator -> degree sign
    "−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-",                       # minus signs and dashes
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",                       # spaces of other widths
})

_NUM = r"(\d+(?:\.\d*)?|\.\d+)"
# sign? number [unit] [number [unit] [number [unit]]], with whitespace allowed between the parts.
_SEXAGESIMAL = re.compile(
    rf"^(?P<sign>[+-])?\s*{_NUM}\s*(?P<u1>deg|[hd°:])?"
    rf"(?:\s*(?P<n2>{_NUM})\s*(?P<u2>min|['m:])?"
    rf"(?:\s*(?P<n3>{_NUM})\s*(?P<u3>sec|[\"s])?)?)?$", re.IGNORECASE)


# Normalises the text of a coordinate and refuses an empty value.
def _clean(text: object, what: str) -> str:
    if isinstance(text, bool) or text is None:
        raise CoordinateError(f"{what} is empty.")
    s = str(text).translate(_NORMALISE).strip()
    if not s:
        raise CoordinateError(f"{what} is empty.")
    if len(s) > MAX_LENGTH:
        raise CoordinateError(f"{what} is too long (at most {MAX_LENGTH} characters).")
    return s


def _split(s: str, what: str):
    """-> (sign, [fields as text], units used). Raises CoordinateError for text that is not decimal or sexagesimal."""
    m = _SEXAGESIMAL.match(s)
    if m is None:
        raise CoordinateError(
            f"{what} “{s}” is not a number or a sexagesimal angle. Write degrees (133.795129), or hours/degrees as 08h55m10.831s, "
            "08 55 10.831 or 08:55:10.831.")
    g = m.groupdict()
    # Fields are the numbers present; a unit is the symbol written after a number (None when it was a space or nothing).
    parts = [(m.group(2), g["u1"])]
    if g["n2"] is not None:
        parts.append((g["n2"], g["u2"]))
    if g["n3"] is not None:
        parts.append((g["n3"], g["u3"]))
    units = [u.lower() if u else None for _, u in parts]
    # A colon promises a following field ("08:55:" is a typo, not minutes), and colons are not mixed with unit letters.
    if units[-1] == ":":
        raise CoordinateError(f"{what} “{s}” ends with a colon: a field is missing after it.")
    if ":" in units and any(u not in (":", None) for u in units):
        raise CoordinateError(f"{what} “{s}” mixes colons with unit letters; use one style (08:55:10.8 or 08h55m10.8s).")
    for i, (txt, _) in enumerate(parts):
        # Only the LAST field may have a fraction: "133.5 20" would silently mean something else.
        if i < len(parts) - 1 and "." in txt:
            raise CoordinateError(f"{what} “{s}”: only the last field may have a decimal part (found “{txt}” before another field).")
    return g["sign"], [t for t, _ in parts], units


def _sexagesimal_value(fields: list[str], what: str, s: str) -> float:
    """Value in the first field's unit. Minutes and seconds must be in [0, 60): 59.9995 s is valid, 60 s is not (it must be written as a carry)."""
    vals = [float(f) for f in fields]
    if len(vals) >= 2 and not vals[1] < 60:
        raise CoordinateError(f"{what} “{s}”: minutes must be below 60 (got {fields[1]}).")
    if len(vals) >= 3 and not vals[2] < 60:
        raise CoordinateError(f"{what} “{s}”: seconds must be below 60 (got {fields[2]}); carry 60 s into the minutes.")
    total = vals[0]
    if len(vals) >= 2:
        total += vals[1] / 60
    if len(vals) >= 3:
        total += vals[2] / 3600
    return total


def parse_ra_detail(text: object) -> Angle:
    """RA in degrees [0, 360) and how it was read. 24h (= 360 deg) wraps to 0; anything beyond that is an error."""
    s = _clean(text, "Right ascension")
    sign, fields, units = _split(s, "Right ascension")
    if sign == "-":
        raise CoordinateError(f"Right ascension “{s}” is negative: RA runs from 0 to 24 h (0 to 360 deg).")
    u1 = units[0]
    if u1 in ("d", "deg", "°"):
        value, read_as, limit = _sexagesimal_value(fields, "Right ascension", s), "degrees", 360.0
        deg = value
    elif u1 == "h" or len(fields) > 1:
        value, read_as, limit = _sexagesimal_value(fields, "Right ascension", s), "hours", 24.0
        deg = value * 15.0
    else:
        value, read_as, limit = float(fields[0]), "degrees", 360.0
        deg = value
    if not math.isfinite(value) or value > limit:
        unit = "h" if read_as == "hours" else " deg"
        raise CoordinateError(f"Right ascension “{s}” is {value:g}{unit}, outside 0 to {limit:g}{unit}"
                              + (" (a plain number is read as degrees; write 08h55m… or 8.92h for hours)." if read_as == "degrees" else "."))
    if value == limit:
        deg = 0.0                                  # 24 h and 360 deg are the same meridian
    return Angle(deg, read_as)


def parse_dec_detail(text: object) -> Angle:
    """Dec in degrees [-90, 90]. The sign applies to the whole angle (so -0d30m is -0.5 deg)."""
    s = _clean(text, "Declination")
    sign, fields, units = _split(s, "Declination")
    if units[0] == "h":
        raise CoordinateError(f"Declination “{s}” uses 'h' (hours): declination is in degrees.")
    deg = _sexagesimal_value(fields, "Declination", s)
    if not math.isfinite(deg) or deg > 90.0:
        raise CoordinateError(f"Declination “{s}” is {deg:g} deg in absolute value, beyond ±90 deg.")
    deg = -deg if sign == "-" else deg
    return Angle(deg + 0.0, "degrees" if len(fields) == 1 else "sexagesimal degrees")      # + 0.0 turns -0.0 into 0.0


# Right ascension in degrees from user text.
def parse_ra(text: object) -> float:
    return parse_ra_detail(text).degrees


# Declination in degrees from user text.
def parse_dec(text: object) -> float:
    return parse_dec_detail(text).degrees


def parse_position(ra_text: object, dec_text: object) -> tuple[float, float]:
    """(ra_deg, dec_deg) from the two text fields of the form."""
    return parse_ra(ra_text), parse_dec(dec_text)


# ---------------------------------------------------------------- formatting

def _units(total: float, decimals: int) -> tuple[int, int, int, int]:
    """Split a non-negative amount (hours or degrees) into whole units, minutes, whole seconds and the fraction in 10^-decimals seconds.
    We round ONCE, at the finest displayed digit, and carry afterwards, so 59.9995 s shown with 3 decimals becomes 1 min 0.000 s, never "60.000"."""
    scale = 10 ** decimals
    ticks = int(round(total * 3600 * scale))
    ticks, frac = divmod(ticks, scale)
    ticks, sec = divmod(ticks, 60)
    unit, minute = divmod(ticks, 60)
    return unit, minute, sec, frac


# Formats seconds with an optional fraction of the given number of decimals.
def _sec_text(sec: int, frac: int, decimals: int) -> str:
    return f"{sec:02d}" + (f".{frac:0{decimals}d}" if decimals else "")


def format_ra(deg: float, decimals: int = 3) -> str:
    """'08h55m10.831s'. RA is wrapped into [0, 24 h), also after rounding (23h59m59.9996s -> 00h00m00.000s)."""
    if not math.isfinite(deg):
        raise CoordinateError("Right ascension is not finite.")
    h, m, s, f = _units((deg % 360.0) / 15.0, decimals)
    h %= 24
    return f"{h:02d}h{m:02d}m{_sec_text(s, f, decimals)}s"


def format_dec(deg: float, decimals: int = 2) -> str:
    """'-07d14m42.53s'; the sign is printed whenever the ROUNDED value is not zero, so -0.0001 arcsec never shows as '-00d00m00.00s'."""
    if not math.isfinite(deg) or abs(deg) > 90.0:
        raise CoordinateError("Declination must be finite and within ±90 deg.")
    d, m, s, f = _units(abs(deg), decimals)
    sign = "-" if deg < 0 and (d or m or s or f) else "+"
    return f"{sign}{d:02d}d{m:02d}m{_sec_text(s, f, decimals)}s"

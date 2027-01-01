"""Displacement of a distant body between two exposures: the parallax term from Earth's heliocentric position at each
epoch plus the body's own circular Keplerian motion. One source of truth: the Earth table in
frontend/src/earthEphemeris.ts is generated from this module (astropy built-in ephemeris, no download).

Geometry (small angles, body at ecliptic latitude 0): the parallax shift of a body at d AU between two epochs is the change of the
Earth's position projected on the sky, divided by d (1 AU / d AU = 206265 / d arcsec). The orbital term is 360 deg / P per year with
P = a^1.5 years (circular orbit, face-on, a = d). The two are added as east-west shifts (an upper bound for a prograde body)."""
from __future__ import annotations

import math
from functools import lru_cache

ARCSEC_PER_RAD = 206264.806
PIXEL_ARCSEC = 6.15
YEAR_DAYS = 365.25
OBLIQUITY = math.radians(23.4392911)  # mean obliquity at J2000
TABLE_DAYS = 366  # one table row per day, row 0 is the arbitrary phase zero of the table
CUTOUT_PIXELS = 29  # side of a stored 0.05 degree cutout
APERTURE_PIXELS = 2.0  # radius of the frozen aperture (quality.APERTURE_PX); the photometry stays at one fixed sky position
NEAR_AU, FAR_AU = 400, 1000  # the distance range the Planet X text speaks about


def earth_table() -> list[tuple[float, float]]:
    """Earth's heliocentric ecliptic (x, y) in AU, one row per day over a year, from astropy's built-in ephemeris."""
    import astropy.units as u
    from astropy.coordinates import get_body_barycentric, solar_system_ephemeris
    from astropy.time import Time
    rows = []
    with solar_system_ephemeris.set("builtin"):
        t0 = Time("2000-01-01T00:00:00", scale="tdb")
        for k in range(TABLE_DAYS):
            t = t0 + k * u.day
            earth = get_body_barycentric("earth", t)
            sun = get_body_barycentric("sun", t)
            rel = (earth - sun)
            x, y, z = (float(rel.x.to_value(u.au)), float(rel.y.to_value(u.au)), float(rel.z.to_value(u.au)))
            rows.append((x, y * math.cos(OBLIQUITY) + z * math.sin(OBLIQUITY)))  # equatorial J2000 -> ecliptic
    return rows


def _earth_at(table, phase_days: float) -> tuple[float, float]:
    """Earth's (x, y) at a phase in days into the table, linear between rows, wrapped over the table's year."""
    n = len(table) - 1  # row n is row 0 a year later up to the 0.25 day left over; wrap on n days is within 0.01 AU
    p = phase_days % YEAR_DAYS
    i = int(math.floor(p)); f = p - i
    a, b = table[i % len(table)], table[(i + 1) % len(table)]
    return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f


@lru_cache(maxsize=None)
def _max_chord(gap_days: int) -> float:
    """Largest change of Earth's position (AU) over a gap of this many days, at any time of year, on Earth's own (eccentric) orbit."""
    table = _table()
    return max(math.dist(_earth_at(table, s), _earth_at(table, s + gap_days)) for s in range(int(YEAR_DAYS)))


@lru_cache(maxsize=None)
def _table() -> tuple[tuple[float, float], ...]:
    return tuple(earth_table())


def orbital_arcsec(au: float, gap_days: float) -> float:
    """The body's own motion over the gap on a circular orbit of radius au."""
    return 360.0 / au ** 1.5 * (gap_days / YEAR_DAYS) * 3600.0


def max_pixels(au: float, gap_days: int) -> float:
    """Upper bound of the displacement in pixels: the largest parallax of this gap plus the orbital motion."""
    return (_max_chord(gap_days) / au * ARCSEC_PER_RAD + orbital_arcsec(au, gap_days)) / PIXEL_ARCSEC


def days_to_exceed(au: float, pixels: float) -> int:
    """First whole number of days after which the upper bound of the displacement exceeds this many pixels (the earliest possible)."""
    day = 1
    while max_pixels(au, day) <= pixels:
        day += 1
    return day


@lru_cache(maxsize=None)
def motion_range() -> dict:
    """The numbers every page quotes for a body between NEAR_AU and FAR_AU. All are upper limits of the motion, so "days" are "at the earliest"."""
    ends = (FAR_AU, NEAR_AU)
    return {"au": [NEAR_AU, FAR_AU],
            "px_per_day_max": [round(max_pixels(au, 1), 1) for au in ends],
            "days_leave_aperture": [days_to_exceed(au, APERTURE_PIXELS) for au in (NEAR_AU, FAR_AU)],
            "days_leave_cutout": [days_to_exceed(au, CUTOUT_PIXELS / 2) for au in (NEAR_AU, FAR_AU)],
            "days_one_cutout_width": [days_to_exceed(au, CUTOUT_PIXELS) for au in (NEAR_AU, FAR_AU)]}


def motion_sentence() -> str:
    """The one sentence about the motion, built from motion_range()."""
    m = motion_range()
    r, a, c, w = m["px_per_day_max"], m["days_leave_aperture"], m["days_leave_cutout"], m["days_one_cutout_width"]
    return (f"A body at about {m['au'][0]} to {m['au'][1]} AU moves by at most about {r[0]} to {r[1]} pixels per day. At the earliest it is outside the "
            f"{APERTURE_PIXELS:.0f}-pixel measuring aperture after {a[0]} to {a[1]} days, outside a {CUTOUT_PIXELS}-pixel cutout centred on its first "
            f"position after {c[0]} to {c[1]} days, and has moved a whole cutout width after {w[0]} to {w[1]} days.")


def displacement(au: float, gap_days: float, start_phase_days: float = 0.0, target_lon_deg: float = 0.0, table=None) -> dict:
    """Actual and maximum displacement (arcsec and pixels) of a body at au AU between two exposures gap_days apart."""
    table = table or earth_table()
    e0 = _earth_at(table, start_phase_days); e1 = _earth_at(table, start_phase_days + gap_days)
    lon = math.radians(target_lon_deg)
    east = (-math.sin(lon), math.cos(lon))  # unit vector perpendicular to the line of sight, in the ecliptic plane
    d_earth = ((e1[0] - e0[0]) * east[0] + (e1[1] - e0[1]) * east[1])  # AU
    parallax = abs(d_earth) / au * ARCSEC_PER_RAD
    period_yr = au ** 1.5
    orbital = 360.0 / period_yr * (gap_days / YEAR_DAYS) * 3600.0
    # the largest chord of this gap at any time of year, on Earth's eccentric orbit (never below the chord of this start date)
    chord = max(math.dist(_earth_at(table, s), _earth_at(table, s + gap_days)) for s in range(int(YEAR_DAYS)))
    parallax_max = max(chord / au * ARCSEC_PER_RAD, parallax)
    actual = parallax + orbital
    maximum = parallax_max + orbital
    return {"parallax_arcsec": parallax, "orbital_arcsec": orbital, "actual_arcsec": actual, "parallax_max_arcsec": parallax_max, "max_arcsec": maximum,
            "actual_px": actual / PIXEL_ARCSEC, "max_px": maximum / PIXEL_ARCSEC, "projection_factor": abs(d_earth) / 2.0}


def write_ts(path: str) -> None:
    """Write the generated Earth table for the frontend."""
    rows = earth_table()
    body = ",\n".join(f"  [{x:.5f}, {y:.5f}]" for x, y in rows)
    open(path, "w").write(
        "// GENERATED by backend/hipparchus/distant_displacement.py (astropy built-in ephemeris). Do not edit by hand.\n"
        "// Earth's heliocentric ecliptic (x, y) in AU, one row per day over a year; row 0 is the table's phase zero.\n"
        f"export const EARTH_XY: ReadonlyArray<readonly [number, number]> = [\n{body},\n];\n")


if __name__ == "__main__":
    import sys
    write_ts(sys.argv[1])

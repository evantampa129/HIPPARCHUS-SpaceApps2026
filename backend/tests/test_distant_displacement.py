"""Item 1.5: the displacement of a distant body between two exposures is the parallax term from Earth's position at each epoch
plus the circular Keplerian motion, and the frontend table is the one generated here."""
import re
from pathlib import Path

import pytest

from hipparchus.distant_displacement import PIXEL_ARCSEC, displacement, earth_table

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def table():
    return earth_table()


def test_full_year_gap_has_no_parallax_and_orbital_about_41_arcsec(table):
    d = displacement(1000, 365.25, 0, 0, table)
    assert d["parallax_arcsec"] < 3
    assert d["orbital_arcsec"] == pytest.approx(41.0, abs=0.5)


def test_half_year_gap_peaks_at_twice_206_arcsec_times_the_projection_factor(table):
    d = displacement(1000, 182.625, 0, 0, table)
    assert d["parallax_max_arcsec"] == pytest.approx(2 * 206.265, rel=0.01)
    assert 0.9 < d["projection_factor"] <= 1.0
    assert d["parallax_arcsec"] == pytest.approx(2 * 206.265 * d["projection_factor"], rel=0.01)


def test_500_au_182_days_is_at_most_about_134_px_of_parallax(table):
    peak = max(displacement(500, 182, s, l, table)["parallax_arcsec"] for s in range(0, 365, 15) for l in range(0, 360, 15))
    assert 130 < peak / PIXEL_ARCSEC <= 134.5
    assert displacement(500, 182, 0, 0, table)["max_px"] <= 144  # the orbital motion (about 9 px) is on top of the 134 px of parallax


def test_actual_never_exceeds_the_maximum_and_the_target_direction_matters(table):
    for lon in range(0, 360, 30):
        d = displacement(400, 100, 40, lon, table)
        assert d["actual_arcsec"] <= d["max_arcsec"] + 1e-9
    assert displacement(400, 100, 40, 0, table)["parallax_arcsec"] != pytest.approx(displacement(400, 100, 40, 90, table)["parallax_arcsec"], rel=0.05)


def test_frontend_table_is_the_generated_one(table):
    src = (ROOT / "frontend" / "src" / "earthEphemeris.ts").read_text()
    rows = [(float(a), float(b)) for a, b in re.findall(r"\[(-?[0-9.]+), (-?[0-9.]+)\]", src.split("= [", 1)[1])]
    assert len(rows) == len(table)
    assert all(abs(r[0] - t[0]) < 1e-5 and abs(r[1] - t[1]) < 1e-5 for r, t in zip(rows, table))


def test_one_motion_model_is_quoted_everywhere():
    """README, REPRODUCE, the cadence plan and the slide builder carry the numbers of motion_range(), not their own copies."""
    from hipparchus import distant_displacement as dd
    m, s = dd.motion_range(), dd.motion_sentence()
    assert m["px_per_day_max"] == [0.6, 1.5] and m["days_one_cutout_width"] == [19, 50]
    assert m["days_leave_aperture"] == [2, 4] and m["days_leave_cutout"] == [10, 25]
    assert s in (ROOT / "README.md").read_text() and s in (ROOT / "docs" / "DENSE_CADENCE_PLAN.md").read_text()
    for rel in ("README.md", "REPRODUCE.md", "presentation/build_deck.py"):
        text = (ROOT / rel).read_text()
        assert "19 to 50 days" in text and "21 to 48 days" not in text and "20 to 51 days" not in text, rel
    feas = (ROOT / "frontend" / "src" / "feasibility.ts").read_text()
    assert f"export const APERTURE_PIXELS = {dd.APERTURE_PIXELS:.0f};" in feas
    from hipparchus import quality
    assert quality.APERTURE_PX == dd.APERTURE_PIXELS

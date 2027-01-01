"""The Gaia XP zero-point attempt: the conversion is right and the stored result claims nothing it cannot support."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import zero_point_gaia_xp as Z  # noqa: E402

# Stored result of the zero-point check from Gaia XP spectra.
EV = json.loads((ROOT / "submission/evidence/zero_point_gaia_xp.json").read_text())
# Stored list of the stars used.
STARS = json.loads((ROOT / "submission/evidence/zero_point_gaia_xp_stars.json").read_text())


def test_flat_spectrum_converts_to_the_known_flux_density():
    grid = np.arange(336, 1021, 2.0)
    flam = np.full(grid.shape, 1.0e-17)                   # W m-2 nm-1
    jy = Z.expected_jy(flam, grid, 0.8, 0.02)
    assert jy == pytest.approx(1.0e-17 * 1e9 * (0.8e-6) ** 2 / 2.99792458e8 * 1e26, rel=1e-9)
    assert jy == pytest.approx(2.135e-3, rel=1e-3)


def test_channel_outside_the_xp_range_gives_no_expected_flux():
    grid = np.arange(336, 1021, 2.0)
    flam = np.full(grid.shape, 1.0e-17)
    assert Z.expected_jy(flam, grid, 1.1, 0.02) is None and Z.expected_jy(flam, grid, 0.34, 0.02) is None


def test_the_rule_is_the_one_fixed_in_advance():
    r = EV["method_fixed_in_advance"]
    assert (r["min_n"], r["max_relative_scatter"], r["wavelength_range_um"]) == (20, 0.15, [0.75, 0.9])


def test_funnels_are_consistent_and_end_with_no_measurement():
    for block in (EV, EV["exploratory_variant_added_after_the_first_run"]):
        f = block["funnel"]
        assert f["gaia_sources"] >= f["xp_G17_not_variable"] >= f["isolated"]
        assert f["measured"] == block["n_measurements"] == len(block["rows"]) == 0
        assert block["any_reliable"] is False and not block["per_detector"]


def test_no_unreliable_conversion_is_offered():
    assert EV["any_reliable"] is False
    assert "EXPERIMENTAL" in EV["label"]
    assert "EXPLORATORY" in EV["exploratory_variant_added_after_the_first_run"]["status"]
    text = json.dumps(EV).lower()
    assert "zero point of" not in text and "limiting magnitude of" not in text


def test_the_reason_is_the_wavelength_of_the_usable_stars():
    ex = EV["exploratory_variant_added_after_the_first_run"]
    w = ex["wavelength_of_usable_stars_um"]
    assert ex["funnel"]["cutout_usable"] > 0 and ex["funnel"]["wavelength_0.75_0.90"] == 0
    assert w["min"] > Z.WMAX                                # every usable star was observed outside the XP-covered band


def test_star_list_is_a_catalogue_extract_with_no_image_data():
    assert STARS["units"]["xp_flux"] == "W m-2 nm-1" and STARS["units"]["wavelength"] == "nm"
    assert STARS["wavelength_nm"][0] == 336 and STARS["wavelength_nm"][-1] == 1020
    assert "image" not in json.dumps(list(STARS.keys())).lower()

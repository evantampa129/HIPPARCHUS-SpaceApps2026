"""The 2MASS zero-point attempt: the stored result is internally consistent and makes no claim it cannot support."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import zero_point_2mass as Z  # noqa: E402


def test_expected_flux_is_interpolated_only_inside_the_2mass_range():
    row = {"j_m": 10.0, "h_m": 9.5, "k_m": 9.4}
    assert Z.expected_jy(row, 0.8) is None and Z.expected_jy(row, 2.5) is None
    assert Z.expected_jy(row, 1.235) == pytest_approx(1594.0 * 10 ** -4.0)


# Wrapper around pytest.approx with a tight relative tolerance.
def pytest_approx(v):
    import pytest
    return pytest.approx(v, rel=1e-6)


def test_quality_cut_rejects_galaxy_contaminated_and_faint_sources():
    base = {"ph_qual": "AAA", "cc_flg": "000", "gal_contam": 0, "mp_flg": 0, "j_m": 11.0}
    assert Z.good(base)
    assert not Z.good({**base, "gal_contam": 1}) and not Z.good({**base, "j_m": 14.0}) and not Z.good({**base, "ph_qual": "AAB"})


def test_stored_result_claims_no_zero_point_without_measurements():
    d = json.loads((ROOT / "submission/evidence/zero_point.json").read_text())
    f = d["funnel"]
    assert f["measured"] == d["n_measurements"] == len(d["rows"])
    assert f["2mass_sources"] >= f["good_quality"] >= f["isolated"] >= f["cutout_usable"] >= f["wavelength_in_2mass_range"] >= f["measured"]
    if d["n_measurements"] == 0:
        assert d["any_reliable"] is False and d["conclusion"].startswith("NOT RELIABLE")

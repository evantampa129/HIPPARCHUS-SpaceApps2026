"""The rules of the photometric feasibility probe, offline: sampling, rejection reasons, identity, gates."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("probe", Path(__file__).resolve().parents[1] / "scripts" / "probe_calibration_photometry.py")
pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pr)


# Probe row for one star with the given suitability, flags and signal-to-noise.
def row(star="s", suitable=True, reasons=(), sat=False, snr=20.0, release="spherex_dr1", wave=0.9):
    return {"star": star, "suitable": suitable, "reasons": list(reasons), "saturation_flagged": sat, "snr": snr,
            "release": release, "detector": "SPHEREx-D1", "wavelength_um": wave}


def test_spread_is_even_deterministic_and_keeps_everything_when_short():
    items = list(range(100))
    s = pr.spread(items, 8)
    assert len(s) == 8 and s[0] == 0 and s[-1] == 99 and s == sorted(set(s)) and s == pr.spread(items, 8)
    assert pr.spread([1, 2, 3], 8) == [1, 2, 3]
    gaps = [b - a for a, b in zip(s, s[1:])]
    assert max(gaps) - min(gaps) <= 1


def test_classify_gives_every_reason_and_nothing_for_a_good_exposure():
    assert pr.classify([], 100.0, 5.0) == []
    assert pr.classify([("flagged_pixels", "reject")], 100.0, 5.0) == ["flagged_pixels"]
    assert pr.classify([("calibration_warning", "warn")], 100.0, 5.0) == []              # a warning does not reject
    assert pr.classify([], float("nan"), float("nan")) == ["aperture_invalid"]
    assert pr.classify([], -3.0, 1.0) == ["flux_not_positive"]
    assert pr.classify([], 50.0, 10.0) == ["snr_below_10"] and pr.classify([], 100.0, 10.0) == []   # exactly 10 passes
    assert pr.classify([("off_edge", "reject")], -3.0, 1.0) == ["off_edge", "flux_not_positive"]


def test_saturation_means_the_overflow_or_nonlinear_planes_only():
    assert pr.saturated({"OVERFLOW": 4}) and pr.saturated({"NONLINEAR": 1, "HOT": 2})
    assert not pr.saturated({"HOT": 3, "PERSIST": 1}) and not pr.saturated({})


# Gaia source record with optional overrides.
def _gaia(**kw):
    base = {"source_id": "1", "ra": 10.0, "dec": 20.0, "pmra": None, "pmdec": None, "g": 12.0}
    return {**base, **kw}


def test_identity_confirmed_ambiguous_missing_and_isolation():
    ok = pr.gaia_identity([_gaia()], 10.0, 20.0)
    assert ok["identity"] == "confirmed" and ok["isolated"] is True and ok["nearest_comparable_neighbour_arcsec"] is None
    amb = pr.gaia_identity([_gaia(), _gaia(source_id="2", ra=10.0005, g=12.4)], 10.0, 20.0)
    assert amb["identity"] == "ambiguous"
    assert pr.gaia_identity([_gaia(ra=11.0)], 10.0, 20.0)["identity"] == "no_gaia_match"
    close_faint = pr.gaia_identity([_gaia(), _gaia(source_id="3", dec=20.003, g=16.0)], 10.0, 20.0)  # 10.8 arcsec, 4 mag fainter
    assert close_faint["isolated"] is True
    close_bright = pr.gaia_identity([_gaia(), _gaia(source_id="4", dec=20.003, g=13.0)], 10.0, 20.0)
    assert close_bright["isolated"] is False and close_bright["nearest_comparable_neighbour_arcsec"] == pytest.approx(10.8, abs=0.1)
    far = pr.gaia_identity([_gaia(), _gaia(source_id="5", dec=20.02, g=12.5)], 10.0, 20.0)  # 72 arcsec = 11.7 px
    assert far["isolated"] is True


def test_proper_motion_is_applied_before_matching():
    # 2016 -> 2026 at 1 arcsec/yr in dec moves the source 10 arcsec; the target position is where it is in 2026.
    moved = _gaia(pmdec=1000.0)
    assert pr.gaia_identity([moved], 10.0, 20.0)["identity"] in ("confirmed", "no_gaia_match")
    assert pr.gaia_identity([moved], 10.0, 20.0 + 10.0 / 3600)["identity"] == "confirmed"


def test_feasibility_gates():
    ident = {"identity": "confirmed", "isolated": True, "g": 13.0}
    rows = [row(), row(), row(), row(suitable=False, reasons=["flagged_pixels"], sat=True)]
    assert pr.star_summary("hd_1", ident, rows)["feasible"] is True
    assert pr.star_summary("hd_1", ident, rows[:2])["feasible"] is False                       # only two suitable
    s = pr.star_summary("hd_1", {**ident, "isolated": False}, rows)
    assert not s["feasible"] and "not_isolated" in s["why_not"]
    assert "identity_ambiguous" in pr.star_summary("hd_1", {**ident, "identity": "ambiguous"}, rows)["why_not"]
    ex = pr.star_summary("hz_43", ident, rows)
    assert not ex["feasible"] and ex["why_not"] == ["excluded_a_priori"] and ex["excluded_a_priori"]
    none = pr.star_summary("hd_2", ident, [row(suitable=False, reasons=["flagged_pixels"], sat=True) for _ in range(8)])
    assert none["suitable"] == 0 and none["saturation_flagged"] == 8 and none["rejection_reasons"] == {"flagged_pixels": 8}


def test_a_side_needs_five_feasible_stars_and_nothing_is_resplit():
    summ = {f"s{i}": {"feasible": i < 5} for i in range(8)}
    assert pr.side_verdict(summ, [f"s{i}" for i in range(8)])["adequate"] is True
    v = pr.side_verdict(summ, [f"s{i}" for i in range(2, 8)])            # s2, s3, s4 feasible only
    assert v["feasible"] == 3 and v["adequate"] is False and v["needed"] == 5


def test_tables_group_by_brightness_wavelength_release_and_detector():
    rows = [row("a", True, wave=0.8), row("a", False, ["flagged_pixels"], True, wave=1.1),
            row("b", False, ["flagged_pixels"], True, release="spherex_qr3", wave=0.8)]
    t = pr.tables(rows, {"a": 13.0, "b": 9.0})
    assert t["by_gaia_G"]["12-14"] == {"probed": 2, "suitable": 1, "saturation_flagged": 1, "any_reject": 1}
    assert t["by_gaia_G"]["-99-10"]["saturation_flagged"] == 1
    assert t["by_wavelength"]["0.7-0.85 um"]["probed"] == 2 and t["by_wavelength"]["1.05-1.2 um"]["saturation_flagged"] == 1
    assert set(t["by_release"]) == {"spherex_dr1", "spherex_qr3"} and t["by_detector"]["SPHEREx-D1"]["probed"] == 3


def test_the_probe_computes_no_cross_exposure_statistic():
    import re
    code = Path(pr.__file__).read_text().split('"""', 2)[2]       # the code after the module text
    for banned in (r"np\.std\(", r"np\.var\(", r"\bratio\b", r"\bzscore\b", r"robust_sd", r"scipy\.stats", r"\bmad\b"):
        assert not re.search(banned, code, re.IGNORECASE), banned

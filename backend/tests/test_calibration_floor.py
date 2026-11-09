"""The calibration floor: measured from the stored control-star ratios, written down with its method, never assumed, always beside the statistical numbers."""
import importlib.util
import json
import math
from pathlib import Path

from hipparchus import calibration_floor as cf

ROOT = Path(__file__).resolve().parents[2]


# Load the calibration floor script as a module.
def _script():
    spec = importlib.util.spec_from_file_location("make_calibration_floor", ROOT / "backend" / "scripts" / "make_calibration_floor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# Make comparison rows from deviations and statistical sigmas.
def _rows(devs, sig):
    return [{"a": "a", "b": "b", "ratio": 1 + d, "deviation": d, "sigma_stat": s} for d, s in zip(devs, sig, strict=True)]


def test_noise_alone_gives_a_floor_of_zero_and_an_excess_gives_that_excess():
    assert cf.estimate(_rows([0.01, -0.01, 0.005, -0.004], [0.05] * 4))["floor"] == 0.0
    got = cf.estimate(_rows([0.05, -0.05, 0.05, -0.05, 0.05, -0.05], [0.001] * 6))["floor"]
    assert abs(got - 0.05) < 0.003


def test_too_few_ratios_give_no_floor_not_a_default():
    assert cf.estimate([])["floor"] is None
    assert cf.estimate(_rows([0.1], [0.01]))["floor"] is None


def test_the_stored_file_is_what_the_script_measures_from_the_stored_evidence():
    stored = json.loads((ROOT / "submission" / "evidence" / cf.FLOOR_FILE).read_text())
    built = _script().build()
    for k in ("floor", "interval_68", "upper_95", "n_ratios", "n_distinct_epochs", "ratios", "sources"):
        assert stored[k] == built[k], k
    assert stored["floor"] == 0.0234 and stored["n_ratios"] == 6 and stored["interval_68"][0] < stored["floor"] < stored["interval_68"][1] < stored["upper_95"]
    assert "EXPERIMENTAL" in stored["label"] and "profile likelihood" in stored["method"]


def test_the_stored_comparisons_are_unchanged_by_the_floor_being_added():
    d = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    assert all("significance_with_floor" not in c and "calibration_floor" not in c for c in d["comparisons"])


def test_the_report_table_values_follow_from_the_formula():
    # Table 3 of the QA report: R = 1.085, S = 18.5 -> sigma_R = 0.085 / 18.5; a 5 % floor gives 1.6 and a 10 % floor 0.8.
    sr = 0.085 / 18.5
    assert round(cf.significance_with_floor(1.085, sr * 100, 100, 0.05), 1) == 1.6
    assert round(cf.significance_with_floor(1.085, sr * 100, 100, 0.10), 1) == 0.8
    assert math.isclose(cf.significance_with_floor(1.085, sr * 100, 100, 0.0), 18.5, rel_tol=1e-9)
    assert cf.significance_with_floor(1.5, 1.0, 0.0, 0.05) is None


# Make one pair record with a flux ratio, signal-to-noise and optional control star.
def _pair(ratio=1.62, snr=(30.0, 31.0), ctrl=None):
    return {"flux_ratio": ratio, "delta_flux_err": 0.5, "flux_a": {"flux": 100.0, "flux_err": 100.0 / snr[0]}, "flux_b": {"flux": 100.0 * ratio, "flux_err": 100.0 * ratio / snr[1]},
            "control_star": ctrl}


def test_annotate_puts_both_significances_side_by_side_and_keeps_the_originals():
    p = _pair(ctrl={"ratio": 0.90, "significance": -1.1})
    p["significance"] = 80.0
    cf.annotate(p, {"floor": 0.0234})
    assert p["significance"] == 80.0 and p["significance_with_floor"] < p["significance"]
    assert p["calibration_floor"] == 0.0234 and p["control_check"] == "outside_floor"


def test_a_control_star_is_within_the_floor_only_when_it_is():
    p = _pair(ctrl={"ratio": 0.99, "significance": -0.3})
    cf.annotate(p, {"floor": 0.0234})
    assert p["control_check"] == "within_floor"
    p2 = _pair(ctrl=None)
    cf.annotate(p2, {"floor": 0.0234})
    assert p2["control_check"] == "no_control_star"
    p3 = _pair(ctrl={"ratio": 1.0, "significance": 0.1})
    cf.annotate(p3, None)
    assert p3["control_check"] == "floor_unknown" and p3["calibration_floor"] is None and "significance_with_floor" not in p3


def test_a_source_below_snr_three_in_either_epoch_is_barely_detected():
    p = _pair(snr=(1.2, 30.0))
    cf.annotate(p, {"floor": 0.0234})
    assert p["barely_detected"] is True
    p = _pair(snr=(3.0, 30.0))
    cf.annotate(p, {"floor": 0.0234})
    assert p["barely_detected"] is False


def test_the_live_answer_carries_the_floor(monkeypatch):
    from fastapi.testclient import TestClient
    from hipparchus import api, cutouts
    monkeypatch.setattr(api, "analyze", lambda *a, **k: {"ra": 1, "dec": 2, "detector": "SPHEREx-D1", "archive_status": "live", "failed_downloads": [], "n_epochs": 0, "n_usable": 0,
                                                         "epochs": [], "refused_pairs": {}, "null_tests": [], "comparisons": [dict(_pair(ctrl={"ratio": 0.9, "significance": -1.1}), significance=80.0)],
                                                         "_epochs": []})
    monkeypatch.setattr(cutouts, "OFFLINE", False)
    r = TestClient(api.app).get("/analyze", params={"ra": 1.0, "dec": 2.0, "detector": "SPHEREx-D1"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["calibration_floor"]["floor"] == 0.0234 and j["comparisons"][0]["control_check"] == "outside_floor"


def test_the_conservative_floor_is_the_95_percent_upper_limit_and_sits_beside_the_central_one():
    p = {"flux_ratio": 1.085, "delta_flux_err": 1.0, "flux_a": {"flux": 100.0, "flux_err": 1.0}, "flux_b": {"flux": 108.5, "flux_err": 1.0},
         "significance": 8.5, "control_star": None}
    cf.annotate(p, {"floor": 0.0234, "upper_95": 0.1003})
    assert p["calibration_floor"] == 0.0234 and p["calibration_floor_conservative"] == 0.1003
    assert p["significance_with_floor_conservative"] < p["significance_with_floor"] < p["significance"]
    assert p["significance_with_floor_conservative"] < 5      # x1.085 is not significant at the conservative floor
    q = {"flux_ratio": 2.56, "delta_flux_err": 1.0, "flux_a": {"flux": 100.0, "flux_err": 1.0}, "flux_b": {"flux": 256.0, "flux_err": 1.0}, "control_star": None}
    q["significance"] = 156.0
    cf.annotate(q, {"floor": 0.0234, "upper_95": 0.1003})
    assert q["significance_with_floor_conservative"] > 5     # the x2.56 change stays above 5 sigma even at the 95 % upper limit

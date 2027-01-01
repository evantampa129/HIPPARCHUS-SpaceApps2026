"""Week overlap and time-disjoint cuts of the calibration split, on synthetic exposure ids."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("ct", Path(__file__).resolve().parents[1] / "scripts" / "audit_calibration_time.py")
ct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ct)


# Make exposure ids spread evenly over the given (year, week) pairs.
def ids(*weeks, n=12):
    return [f"{y}W{w:02d}_1A_{k:04d}_1" for (y, w) in weeks for k in range(n // len(weeks))]


def test_week_is_read_from_the_exposure_id_and_bad_ids_raise():
    assert ct.week_of("2025W30_2B_0280_2") == (2025, 30) and ct.week_of("2026W07_1A_0001_1") == (2026, 7)
    for bad in ("", "W30_1A", "2025-30_1A_0001_1"):
        with pytest.raises(ValueError):
            ct.week_of(bad)


def test_overlap_counts_shared_weeks_and_exposure_fractions():
    fit = {"a": ids((2025, 30), (2025, 31)), "b": ids((2025, 31), (2025, 32))}
    hold = {"c": ids((2025, 31), (2025, 40))}
    o = ct.overlap(fit, hold)
    assert (o["weeks_fit"], o["weeks_holdout"], o["weeks_shared"], o["weeks_union"]) == (3, 2, 1, 4)
    assert o["jaccard"] == pytest.approx(0.25)
    assert 0 < o["fraction_of_fit_exposures_in_shared_weeks"] < 1
    # fully disjoint in time
    assert ct.overlap({"a": ids((2025, 30))}, {"c": ids((2025, 40))})["weeks_shared"] == 0


def test_best_cut_separates_the_sets_in_time_and_counts_only_exposures():
    fit = {"a": ids((2025, 30), (2025, 31), (2025, 32), (2025, 33), n=40)}
    hold = {"c": ids((2025, 31), (2025, 32), (2025, 33), (2025, 34), n=40)}
    cuts = ct.best_cut(fit, hold)
    for name in ("fit_early_holdout_late", "holdout_early_fit_late"):
        c = cuts[name]
        assert c["early_set_exposures"] > 0 and c["late_set_exposures"] > 0
        assert c["cut_after_week"].endswith(("W30", "W31", "W32", "W33"))
    # a cut can never use an exposure on both sides: the two counts add up to at most the two sets' sizes
    c = cuts["fit_early_holdout_late"]
    assert c["early_set_exposures"] <= 40 and c["late_set_exposures"] <= 40


def test_the_real_result_file_is_consistent_with_the_survey_file():
    import json
    root = Path(__file__).resolve().parents[2] / "submission" / "benchmark"
    if not (root / "calibration_time_overlap.json").exists():
        pytest.skip("run scripts/audit_calibration_time.py first")
    if not (root / "calibration_coverage_v3.json").exists():
        pytest.skip("calibration_coverage_v3.json is git-ignored (protected star names); absent in a clean clone")
    t = json.loads((root / "calibration_time_overlap.json").read_text())
    s = json.loads((root / "calibration_coverage_v3.json").read_text())["proposed_split"]
    assert t["n_fit_stars"] == len(s["fit"]) and t["n_holdout_stars"] == len(s["holdout"])
    assert 0 <= t["week_overlap"]["jaccard"] <= 1 and t["week_overlap"]["weeks_shared"] <= t["week_overlap"]["weeks_union"]

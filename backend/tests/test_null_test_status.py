"""Zero same-visit null tests must never read as a pass: the analysis says whether the test was possible and why not."""
from collections import Counter

from hipparchus import pipeline


def test_a_test_that_ran_says_so():
    st = pipeline.null_test_status(3, Counter(pairs=5))
    assert st == {"possible": True, "ran": 3, "same_visit_pairs": 5, "reason": None}


def test_same_visit_pairs_refused_for_wavelength_are_counted_and_explained():
    st = pipeline.null_test_status(0, Counter(pairs=7, wavelength_mismatch=7))
    assert st["possible"] is False and st["ran"] == 0 and st["same_visit_pairs"] == 7
    assert "of 7 same-visit pairs, 7 fall at wavelengths further apart than half a channel" in st["reason"]
    assert "none could be compared" in st["reason"]


def test_mixed_causes_are_both_named():
    st = pipeline.null_test_status(0, Counter(pairs=5, wavelength_mismatch=3, flagged_pixels=2))
    assert "3 fall at wavelengths" in st["reason"] and "2 have flagged pixels" in st["reason"]


def test_no_same_visit_pair_at_all_is_a_different_reason():
    st = pipeline.null_test_status(0, Counter())
    assert st["possible"] is False and "no two exposures of this target come from the same visit" in st["reason"]


def test_the_analysis_carries_the_status():
    def fail(*a, **k):
        raise RuntimeError("no cutout in this test")
    man = {"archive_status": "cached", "sources": [], "observations": [{"obs_id": "E0", "detector": "SPHEREx-D1", "access_url": "u0"}]}
    r = pipeline.analyze(1.0, 2.0, "SPHEREx-D1", None, query_archive=lambda ra, dec: man, fetch_cutout=fail)
    assert r["null_test_status"]["possible"] is False and r["null_tests"] == []


def test_the_rule_itself_is_unchanged():
    from hipparchus import compare
    assert compare.SAME_VISIT_DAYS == 0.5 and compare.MAX_DLAMBDA_FRACTION == 0.5


def test_one_pair_reads_has_and_falls_not_have_and_fall():
    # Audit 2026-12-16: "1 have flagged pixels" -> "1 has flagged pixels".
    st = pipeline.null_test_status(0, Counter(pairs=2, wavelength_mismatch=1, flagged_pixels=1))
    assert "1 falls at wavelengths" in st["reason"] and "1 has flagged pixels" in st["reason"]

"""Round A7, item 11: a target with no detection in either epoch shows the significance row as NOT AVAILABLE (never REFUSED)."""
from hipparchus import target_checks


def _comp(fa, ea, fb, eb, sig):
    return {"flux_a": {"flux": fa, "flux_err": ea}, "flux_b": {"flux": fb, "flux_err": eb}, "significance": sig}


def _row(comps):
    out = target_checks.build({"n_epochs": 2, "n_usable": 2, "comparisons": comps, "refused_pairs": {}, "null_tests": []}, None, floor=None)
    return next(r for r in out["rows"] if r["id"] == "significance")


def test_no_detection_is_not_available():
    r = _row([_comp(0.27, 0.26, 0.79, 0.29, 1.3)])
    assert r["state"] == "na" and "No detection in either epoch, so no significance can be computed." == r["why"]


def test_a_detected_source_below_five_sigma_is_still_the_old_row():
    r = _row([_comp(10.0, 1.0, 10.5, 1.0, 0.35)])
    assert r["state"] == "refused"

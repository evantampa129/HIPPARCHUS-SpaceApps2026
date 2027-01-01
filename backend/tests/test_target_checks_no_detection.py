"""Round A7, item 11: a target with no detection in either epoch shows the significance row as NOT AVAILABLE (never REFUSED)."""
from hipparchus import target_checks


# One pair comparison with the given fluxes, errors and significance.
def _comp(fa, ea, fb, eb, sig):
    return {"flux_a": {"flux": fa, "flux_err": ea}, "flux_b": {"flux": fb, "flux_err": eb}, "significance": sig}


# Build the checks table from the given comparisons and return its significance row.
def _row(comps):
    out = target_checks.build({"n_epochs": 2, "n_usable": 2, "comparisons": comps, "refused_pairs": {}, "null_tests": []}, None, floor=None)
    return next(r for r in out["rows"] if r["id"] == "significance")


def test_no_detection_is_not_available():
    r = _row([_comp(0.27, 0.26, 0.79, 0.29, 1.3)])
    assert r["state"] == "na" and "No detection in either epoch, so no significance can be computed." == r["why"]


def test_a_detected_source_below_five_sigma_is_still_the_old_row():
    r = _row([_comp(10.0, 1.0, 10.5, 1.0, 0.35)])
    assert r["state"] == "refused"


def test_a_refused_significance_row_carries_its_reason_with_the_pairs_own_number():
    r = _row([_comp(10.0, 1.0, 10.5, 1.0, 1.93)])
    assert r["state"] == "refused"
    assert "1.93σ, below the 5σ needed to call a change" in r["why"] and "largest 1.93σ" in r["value"]


def test_stored_wise0855_stays_refused_with_its_reason():
    """Against the stored payload the Space serves (the route, not only the function): both epochs of WISE 0855's strongest pair are detected, so REFUSED is the right status."""
    import json
    from fastapi.testclient import TestClient
    from hipparchus import api
    c = TestClient(api.app)
    j = c.get("/explore/stored_preset/wise0855/analysis").json()
    if "analysis_id" not in j:   # no stored cutouts on this machine (CI): the route answers without an analysis
        import pytest
        pytest.skip("stored files of this preset are not on this machine")
    row = next(x for x in c.get(f"/analysis/{j['analysis_id']}/checks").json()["rows"] if x["id"] == "significance")
    best = max(abs(x["significance"]) for x in j["comparisons"])
    assert row["state"] == "refused"
    assert f"{best:.2f}σ, below the 5σ needed to call a change" in row["why"]

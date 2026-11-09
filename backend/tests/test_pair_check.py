"""check_pair on stored epochs, the refused-pair catalogue and the naive-differencing baseline."""

import csv
import json
from pathlib import Path

import pytest
from astropy.table import Table
from hipparchus import pair_check
from hipparchus.compare import MAX_DLAMBDA_FRACTION

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "submission" / "evidence"
FILES = {"rw_aur": "rw_aur_spherex-d1.json", "barnard": "barnard_spherex-d6.json", "wise0855": "wise0855_spherex-d6.json"}


# Epoch record with the given wavelength, bandwidth, time, issues and detector.
def _ep(lam, width=0.02, mjd=60000.0, issues=(), detector=None):
    e = {"obs_id": f"x{lam}{mjd}", "wavelength_um": lam, "bandwidth_um": width, "mjd": mjd, "issues": list(issues)}
    if detector is not None:
        e["detector"] = detector
    return e


def test_the_wavelength_limit_is_half_the_narrower_channel():
    limit = MAX_DLAMBDA_FRACTION * 0.02
    assert check(_ep(1.0), _ep(1.0 + limit * 0.99, mjd=60100.0))["kind"] == "comparison"
    v = check(_ep(1.0), _ep(1.0 + limit * 1.01, mjd=60100.0))
    assert v["kind"] == "refused" and v["codes"] == ["wavelength_mismatch"] and v["reasons"]


# Run the pair check on two epochs.
def check(a, b):
    return pair_check.check_pair(a, b)


def test_same_visit_pairs_are_null_tests_and_flags_and_detectors_refuse():
    assert check(_ep(1.0), _ep(1.0, mjd=60000.1))["kind"] == "null_test"
    bad = {"code": "flagged_pixels", "severity": "reject", "message": "BLOOM"}
    warn = {"code": "near_edge", "severity": "warn", "message": "edge"}
    assert check(_ep(1.0, issues=[bad]), _ep(1.0, mjd=60100.0))["codes"] == ["flagged_pixels"]
    assert check(_ep(1.0, issues=[warn]), _ep(1.0, mjd=60100.0))["kind"] == "comparison"
    assert "different_detector" in check(_ep(1.0, detector=1), _ep(1.0, mjd=60100.0, detector=2))["codes"]
    # The answer does not depend on the order of the two exposures.
    a, b = _ep(1.0), _ep(1.004, width=0.01, mjd=60100.0)
    assert check(a, b) == check(b, a)


@pytest.mark.parametrize("bad", [{"wavelength_um": 1.0, "mjd": 1.0}, {"wavelength_um": 1.0, "bandwidth_um": 0.0, "mjd": 1.0}])
def test_incomplete_epochs_are_rejected_loudly(bad):
    with pytest.raises(ValueError):
        check(bad, _ep(1.0))


@pytest.mark.parametrize("tid", sorted(FILES))
def test_check_pair_reproduces_every_published_pair_count(tid):
    ev = json.loads((EVIDENCE / FILES[tid]).read_text())
    c = pair_check.pair_counts(ev)
    assert c["comparisons"] == len(ev["comparisons"]) and c["null_tests"] == len(ev["null_tests"])
    assert c["refused_by_reason"] == ev["refused_pairs"]
    assert c["pairs"] == ev["n_epochs"] * (ev["n_epochs"] - 1) // 2
    published = {frozenset((x["a"], x["b"])) for x in ev["comparisons"]}
    by_id = {e["obs_id"]: e for e in ev["epochs"]}
    assert all(check(by_id[a], by_id[b])["kind"] == "comparison" for a, b in map(tuple, published))


def test_the_stored_baseline_and_catalogue_match_a_fresh_computation():
    out = json.loads((EVIDENCE / "naive_baseline.json").read_text())
    spectra = {t["id"]: t["spectrum"] for t in json.loads((EVIDENCE / "validation.json").read_text())["targets"]}
    n_rows = 0
    for tid, name in FILES.items():
        ev = json.loads((EVIDENCE / name).read_text())
        assert out["targets"][tid]["rule"] == pair_check.pair_counts(ev)
        if spectra[tid]:
            assert out["targets"][tid]["naive_on_clean_epochs"] == pair_check.naive_baseline(ev, spectra[tid])
        n_rows += len(pair_check.refused_rows(ev))
    assert out["totals"] == {"pairs": 4183, "admitted_by_rule": 35, "refused_by_rule": 4148} and n_rows == 4148
    with open(EVIDENCE / "refused_pairs.csv") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == n_rows and all(r["reason_codes"] for r in rows)
    vot = Table.read(EVIDENCE / "refused_pairs.vot", format="votable")
    assert len(vot) == n_rows and str(vot["dlambda_um"].unit) == "um"


def test_naive_differencing_on_rw_aur_calls_spectrum_a_change():
    # The headline numbers in the README: 143 of the 153 clean RW Aur pairs differ by >= 5 sigma when
    # differenced naively, and 13 of the 14 pairs taken within the same visit do so too.
    out = json.loads((EVIDENCE / "naive_baseline.json").read_text())["targets"]
    rw = out["rw_aur"]["naive_on_clean_epochs"]
    assert (rw["clean_pairs"], rw["naive_changes"], rw["naive_changes_in_refused_pairs"]) == (153, 143, 135)
    assert (rw["same_visit_pairs"], rw["naive_changes_within_same_visit"]) == (14, 13)
    assert rw["comparison_pairs"] == 8 and rw["naive_changes_in_comparison_pairs"] == 8
    # WISE 0855 is faint: plain differencing raises no false alarm there, and we say so.
    assert out["wise0855"]["naive_on_clean_epochs"]["naive_changes"] == 0
    assert out["barnard"]["naive_on_clean_epochs"] is None

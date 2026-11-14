"""The external RW Aur check: the stored evidence is what the script gives, and the verdict follows the rule fixed in the proposal."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_external_check as mec  # noqa: E402

from public_docs import readme_and_details

EVID = json.loads((ROOT / "submission" / "evidence" / "external_check_rw_aur.json").read_text())
RUN = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
TABLE = json.loads((ROOT / "submission" / "evidence" / "floor_pair_table.json").read_text())


# Rows in the external light-curve format, one per (date, magnitude) pair, with a quality flag.
def _rows(mags_by_mjd, quality=0):
    return [{"bjd": str(m + mec.MJD_OFFSET), "mag": str(g), "quality": str(quality), "detected": "1"} for m, g in mags_by_mjd]


# A synthetic light curve with five points around the middle of each of the three date groups, at the given magnitudes.
def _curve(mags):
    g = mec.groups_from_run(RUN)
    out = []
    for key, mag in zip(("sep2025", "mar2026", "sep2026"), mags):
        c = sum(g[key]) / len(g[key])
        out += [(c + d, mag + 0.001 * d) for d in (-3, -1, 0, 1, 3)]
    return out


def test_groups_are_11_5_2():
    assert [len(v) for v in mec.groups_from_run(RUN).values()] == [11, 5, 2]


def test_brighter_in_both_pairs_is_consistent():
    r = mec.analyse(_rows(_curve((13.1, 12.8, 12.3))), RUN, TABLE, mec.DEFAULT_MASK, True)
    assert r["verdict"] == "consistent"


def test_fainter_is_not_consistent():
    r = mec.analyse(_rows(_curve((12.3, 12.8, 13.1))), RUN, TABLE, mec.DEFAULT_MASK, True)
    assert r["verdict"] == "not consistent"


def test_flat_is_inconclusive_and_missing_group_is_not_covered():
    r = mec.analyse(_rows(_curve((12.8, 12.8, 12.8))), RUN, TABLE, mec.DEFAULT_MASK, True)
    assert r["verdict"] == "inconclusive"
    pts = [p for p in _curve((13.1, 12.8, 12.3)) if p[0] < 61200]
    r = mec.analyse(_rows(pts), RUN, TABLE, mec.DEFAULT_MASK, True)
    assert r["verdict"] == "inconclusive" and not r["groups"]["sep2026"]["covered"]


def test_flagged_rows_are_hidden_by_the_default_mask():
    r = mec.analyse(_rows(_curve((13.1, 12.8, 12.3)), quality=0x2), RUN, TABLE, mec.DEFAULT_MASK, True)
    assert r["n_rows_kept"] == 0 and r["verdict"] == "inconclusive"


def test_the_error_has_the_floor_from_the_proposal():
    s = mec.group_stats([(0.0, 12.0), (1.0, 12.0), (2.0, 12.0)], 1.0)
    assert s["err_mag"] == mec.ERR_FLOOR


def test_stored_evidence_is_consistent_with_the_rule_and_has_no_rows():
    assert EVID["verdict"] == EVID["primary"]["verdict"] == "consistent"
    assert EVID["source"]["file_sha256"] and len(json.dumps(EVID)) < 20000  # derived numbers only, no photometry rows
    for k, p in EVID["primary"]["pairs"].items():
        assert p["covered"] and abs(p["delta_mag"]) >= 3 * p["err_mag"] and p["ground_direction"] == p["spherex_direction"]
    assert EVID["spherex_directions"] == mec.spherex_signs(TABLE)
    assert "GBMF5490" in EVID["acknowledgement"]


def test_readme_and_report_state_the_outcome_and_the_limits():
    readme = readme_and_details()
    tex = (ROOT / "report" / "hipparchus_scientific_report.tex").read_text()
    assert "consistent" in readme and "GBMF5490" in readme and "does not test the 5σ rule" in readme
    assert "external\\_check\\_rw\\_aur.json" in tex and "GBMF5490" in tex
    p = EVID["primary"]["pairs"]
    assert f"{abs(p['sep2025->sep2026']['delta_mag']):.2f}" in readme

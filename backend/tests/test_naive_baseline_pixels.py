"""The stored pixel-level baseline must agree with the published pair counts, and must not have replaced the flux-level one."""

import json
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "submission" / "evidence"
FILES = {"rw_aur": "rw_aur_spherex-d1.json", "barnard": "barnard_spherex-d6.json", "wise0855": "wise0855_spherex-d6.json"}


# Load the stored naive-baseline evidence file.
def _stored():
    return json.loads((EVID / "naive_baseline_pixels.json").read_text())


def test_pair_counts_equal_the_published_ones():
    rows = {r["id"]: r for r in _stored()["targets"]}
    assert set(rows) == set(FILES)
    for tid, name in FILES.items():
        ev = json.loads((EVID / name).read_text())
        r = rows[tid]
        assert r["n_epochs"] == ev["n_epochs"]
        assert r["pairs"] == ev["n_epochs"] * (ev["n_epochs"] - 1) // 2
        assert r["pipeline"]["comparisons"] == len(ev["comparisons"])
        assert r["pipeline"]["null_tests"] == len(ev["null_tests"])
        assert r["pipeline"]["refused"] == r["pairs"] - len(ev["comparisons"]) - len(ev["null_tests"])
        assert r["pipeline"]["detections"] == sum(bool(c["changed"]) for c in ev["comparisons"])


def test_totals_add_up_and_match_the_flux_level_baseline():
    d = _stored()
    t = d["totals"]
    rows = d["targets"]
    assert t["pairs"] == sum(r["pairs"] for r in rows)
    assert t["naive_detections"] == sum(r["naive"]["detections"] for r in rows)
    assert t["naive_detections_on_refused_pairs"] == sum(r["naive_detections_on_refused_pairs"] for r in rows)
    flux_level = json.loads((EVID / "naive_baseline.json").read_text())["totals"]
    assert t["pairs"] == flux_level["pairs"]
    assert t["pipeline_refused"] == flux_level["refused_by_rule"]


def test_detections_on_refused_pairs_are_bounded_by_detections():
    for r in _stored()["targets"]:
        assert r["naive_detections_on_refused_pairs"] <= r["naive"]["detections"] <= r["pairs"]
        assert sum(r["naive_detections_on_refused_pairs_by_reason"].values()) == r["naive_detections_on_refused_pairs"]


def test_wording_and_the_other_baseline_file_are_kept():
    d = _stored()
    assert "unreliable" in d["caveat"].lower() and "not independent" in d["caveat"]
    assert (EVID / "naive_baseline.json").exists()
    readme = readme_and_details()
    assert "naive_baseline_pixels.json" in readme and "unreliable, not false" in readme
    assert "unreliable, not false" in (ROOT / "docs" / "index.html").read_text()

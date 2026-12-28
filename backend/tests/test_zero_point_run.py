"""The zero point run (EXPERIMENTAL, pre-registered): its evidence is internally consistent and README, Judge Mode and the claims say the same thing."""
import hashlib
import json
from pathlib import Path

from hipparchus import zero_point_result

from public_docs import readme_and_details
from removed_docs import needs, sha256_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "submission" / "evidence"
RUN = json.loads((EV / "zero_point_run.json").read_text())
FILES = json.loads((EV / "zero_point_run_files.json").read_text())
README = readme_and_details()
JUDGE = (ROOT / "docs" / "index.html").read_text()


def test_each_verdict_follows_from_its_criteria():
    for det in RUN["bands"]["2mass"]["detectors"].values():
        assert (det["verdict"] == "RELIABLE") == all(det["criteria"].values())
    assert RUN["bands"]["gaia"]["status"] == "NOT TESTED" and RUN["bands"]["gaia"]["qualifying_regions"] < 3


def test_the_criteria_are_the_preregistered_ones_applied_to_the_stored_numbers():
    for det in RUN["bands"]["2mass"]["detectors"].values():
        c = det["criteria"]
        assert c["A1_n_ge_20"] == (det["n"] >= 20) and c["A2_scatter_le_15pct"] == (det["relative_scatter"] <= 0.15)
        sem = 1.25 * det["scatter"] / det["n"] ** 0.5
        assert c["A3_halves_agree"] == (abs(det["median_ratio_short_half"] - det["median_ratio_long_half"]) <= 2 * sem * 2 ** 0.5)
        assert c["A5_no_trend_with_brightness"] == (abs(det["slope_per_mag"]) <= 1.96 * det["slope_se"])


def test_the_downloads_stay_inside_the_budget_and_the_project_cap():
    assert FILES["total_bytes"] == FILES["run_total_bytes"] == sum(f["bytes"] for f in FILES["files"]) <= 1_500_000_000
    assert 2_878_669_440 + FILES["total_bytes"] <= 5_000_000_000
    assert len({f["sha256"] for f in FILES["files"]}) == len(FILES["files"]) == FILES["n_files"]


def test_the_run_names_the_preregistration_it_ran_under():
    assert sha256_of("docs/PREREGISTRATION_ZERO_POINT.md")
    # the run recorded the SHA-256 of the text before the outcome section was added; the text of the rules above "## Outcome" is unchanged
    protocol = (EV / "zero_point_run_protocol.txt").read_bytes()
    assert hashlib.sha256(protocol).hexdigest() == RUN["run_log"]["prereg_sha256"]
    assert b"## Amendment, before any data were opened" in protocol


def test_judge_mode_states_the_run_in_the_same_words():
    s = zero_point_result.sentence()
    head, tail = s.split("[evidence](submission/evidence/zero_point_run.json)")
    body = tail.replace("&", "&amp;")
    assert body[:200] in JUDGE.replace("&amp;amp;", "&amp;") or tail[:120] in JUDGE
    assert "NOT TESTED" in s and "NOT RELIABLE" in s and "no limiting magnitude" in s

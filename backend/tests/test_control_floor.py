"""The control-star floor result is stored, was made under the pre-registered pins, and the README states exactly its numbers (EXPERIMENTAL, replaces nothing)."""
import hashlib
import json
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
EV = json.loads((ROOT / "submission" / "evidence" / "control_floor.json").read_text())


def test_the_run_was_made_under_the_pinned_inputs():
    log = EV["run_log"]
    assert log["sha256"]["targets.json"] == "ea1de8656de1920258bfd0ea8aeae5be3d7f89c50f9022aa7640995d91cc9f01"
    assert log["sha256"]["cutout_hash_list"] == "e4d51700a3d87faf3293b6ce547e57776f65a875c8b1bc9119e075f70b03d8d7"
    assert log["cutout_files_checked"] == 720 and log["cutout_files_mismatching"] == []
    assert hashlib.sha256((ROOT / "submission" / "control_stars" / "targets.json").read_bytes()).hexdigest() == log["sha256"]["targets.json"]


def test_the_published_floor_is_unchanged_and_the_result_is_reported_beside_it():
    pub = json.loads((ROOT / "submission" / "evidence" / "calibration_floor.json").read_text())
    assert pub["floor"] == EV["published_floor"] == 0.0234
    assert EV["verdict_against_published"] in ("THE PUBLISHED FLOOR STANDS", "THE PUBLISHED FLOOR IS TOO LOW", "THE PUBLISHED FLOOR IS TOO HIGH", "NOT MEASURABLE")


def test_the_readme_states_the_stored_numbers():
    text = readme_and_details()
    e = EV["pooled_estimate"]
    for n in (f"{EV['n_stars_with_10_pairs']} of the 24 stars", f"{EV['n_pooled_pairs']} pairs", f"{e['floor'] * 100:.1f}%", f"{e['interval_68'][0] * 100:.1f}% to {e['interval_68'][1] * 100:.1f}%",
              f"{e['upper_95'] * 100:.1f}%", f"a factor of {EV['per_star_floor_spread_largest_over_smallest']:.1f}"):
        assert n in text, n

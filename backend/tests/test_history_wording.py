"""Public pages must separate the submission from later work and must not lean on commit dates."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(p: str) -> str:
    return (ROOT / p).read_text()


def test_submission_is_separated_from_later_work_and_commit_dates_are_disowned():
    for p in ("README.md", "SUBMISSION.md", "backend/scripts/make_judge_site.py"):
        t = read(p)
        assert "experimental" in t and "set artificially" in t and "deadline" in t, p


def test_control_floor_claims_only_what_the_record_shows():
    t = read("README.md")
    assert "were committed before any cutout was downloaded" not in t
    assert "before any cutout was measured" in t and "cutouts had already been downloaded" in t


def test_blind_test_order_is_said_to_rest_on_the_local_record():
    for p in ("README.md", "backend/scripts/make_judge_site.py", "report/hipparchus_scientific_report.tex"):
        assert "local record" in read(p), p


def test_removed_files_list_quotes_no_commit_dates():
    assert not re.search(r"removed in [0-9a-f]{7} \(20\d\d-", read("docs/ORIGINAL_FILES.txt"))


def test_limitations_names_both_reasons_of_the_first_blind_test():
    assert "Two separate reasons" in read("docs/LIMITATIONS.md")

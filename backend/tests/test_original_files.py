"""Protected original file names: none of them may disappear (owner rule 2026-12-09)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _paths():
    lines = (ROOT / "docs" / "ORIGINAL_FILES.txt").read_text().splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def test_list_is_not_empty():
    assert len(_paths()) >= 70


def test_every_protected_original_file_exists():
    missing = [p for p in _paths() if not (ROOT / p).is_file()]
    assert not missing, f"protected original files missing: {missing}"


REMOVED = ["submission/submission_text.md", "presentation/hipparchus_7_slides.pptx", "presentation/hipparchus_7_slides.pdf", "video/hipparchus_demo_30s.mp4",
           "video/hipparchus_demo_30s.en.srt", "video/card_title.png", "video/card_end.png", "video/make_video.sh", "video/record_app.py"]


def test_the_nine_removed_first_commit_files_are_recorded_with_one_line_each_and_stay_removed():
    text = (ROOT / "docs" / "ORIGINAL_FILES.txt").read_text()
    for p in REMOVED:
        assert len([ln for ln in text.splitlines() if ln.startswith(f"# {p} :")]) == 1, p
        assert p not in _paths() and not (ROOT / p).exists(), p

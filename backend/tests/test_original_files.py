"""Protected original file names: none of them may disappear (owner rule 2026-12-09)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


# Protected file paths listed in docs/ORIGINAL_FILES.txt.
def _paths():
    lines = (ROOT / "docs" / "ORIGINAL_FILES.txt").read_text().splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def test_list_is_not_empty():
    assert len(_paths()) >= 70


def test_every_protected_original_file_exists():
    missing = [p for p in _paths() if not (ROOT / p).is_file()]
    assert not missing, f"protected original files missing: {missing}"


REMOVED = ["submission/submission_text.md", "presentation/hipparchus_7_slides.pptx", "presentation/hipparchus_7_slides.pdf", "video/hipparchus_demo_30s.en.srt", "video/card_title.png", "video/card_end.png", "video/make_video.sh", "video/record_app.py"]


# RULE CHANGE: video/hipparchus_demo_30s.mp4 is restored (the submitted portal links to it) and is protected, so it leaves this list of removed files.
def test_the_eight_removed_first_commit_files_are_recorded_with_one_line_each_and_stay_removed():
    text = (ROOT / "docs" / "ORIGINAL_FILES.txt").read_text()
    for p in REMOVED:
        assert len([ln for ln in text.splitlines() if ln.startswith(f"# {p} :")]) == 1, p
        assert p not in _paths() and not (ROOT / p).exists(), p


# RULE CHANGE: the path now holds the latest film, so the test no longer pins the first film's bytes.
def test_the_film_linked_from_the_submitted_portal_exists_and_is_the_latest_film():
    """https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/video/hipparchus_demo_30s.mp4 must not 404 (owner 2026-12-17)."""
    f = ROOT / "video" / "hipparchus_demo_30s.mp4"
    assert f.is_file(), "video/hipparchus_demo_30s.mp4 is missing; it is the latest film, rebuild or restore it from git history"
    assert "video/hipparchus_demo_30s.mp4" in _paths()
    assert f.stat().st_size > 1_000_000, "the path holds the latest film, not the 0.8 MB first film"
    assert not (ROOT / "video" / "hipparchus_aethenova_29s.mp4").exists(), "the film lives under one name only"

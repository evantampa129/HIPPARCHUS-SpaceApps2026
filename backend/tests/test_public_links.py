"""Owner 2027-01-01: every public link that works today must keep working, so no linked file or folder may be renamed or removed.
public_links.txt lists what the pages on main linked to on that day."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_every_publicly_linked_path_still_exists_under_the_same_name():
    paths = [ln for ln in (Path(__file__).parent / "public_links.txt").read_text().splitlines() if ln and not ln.startswith("#")]
    assert len(paths) > 100
    assert [p for p in paths if not (ROOT / p).exists()] == []


def test_the_submitted_film_and_slides_are_kept():
    kept = ROOT / "submission" / "original"
    for name in ("hipparchus_demo_30s.mp4", "HIPPARCHUS_AETHENOVA_FINAL.pptx", "HIPPARCHUS_AETHENOVA_FINAL.pdf", "hipparchus_aethenova_29s.en.srt", "hipparchus_aethenova_29s.en.vtt", "NOTE.txt"):
        assert (kept / name).is_file(), name

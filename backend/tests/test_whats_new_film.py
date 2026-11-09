"""The What's new film: at most 60 s and 25 MB, linked from the README and Judge Mode, copied next to the Judge Mode page, and the older film untouched."""
import hashlib
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# The What's new film.
FILM = ROOT / "video" / "hipparchus_whats_new_60s.mp4"
# SHA-256 of the older film, which must stay as it was.
OLD_FILM_SHA256 = "b9cbb860f63b0199b245746407d16678592601737d620d935109cbfb399056e2"


def test_the_film_is_small_enough():
    assert FILM.stat().st_size <= 25 * 1024 * 1024


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffprobe is not installed")
def test_the_film_is_at_most_sixty_seconds_without_a_sound_track():
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "csv=p=0", str(FILM)],
                         capture_output=True, text=True, check=True).stdout
    assert float(out.split()[-1]) <= 60.0
    assert "audio" not in out


def test_the_film_is_linked_from_the_readme_and_judge_mode_and_copied_beside_the_page():
    assert "What's new (60 s)" in (ROOT / "README.md").read_text()
    assert "What's new (60 s)" in (ROOT / "docs" / "index.html").read_text()
    assert (ROOT / "docs" / "media" / FILM.name).read_bytes() == FILM.read_bytes()


def test_the_older_film_is_byte_for_byte_what_it_was():
    assert hashlib.sha256((ROOT / "video" / "hipparchus_demo_30s.mp4").read_bytes()).hexdigest() == OLD_FILM_SHA256

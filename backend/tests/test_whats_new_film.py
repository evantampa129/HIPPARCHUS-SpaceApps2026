"""The What's new film: at most 60 s and 25 MB, kept in the repository but no longer promoted in the README or Judge Mode, its copy beside the page unchanged, and the older film untouched."""
import hashlib
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# The What's new film.
FILM = ROOT / "video" / "hipparchus_demo_60s.mp4"
# SHA-256 of the older film, which must stay as it was.
OLD_FILM_SHA256 = "da388d123f992b421d371d9691c39daaedfe0c0792c89c2fa4ef0a5f7bcb7b2c"


def test_the_film_is_small_enough():
    assert FILM.stat().st_size <= 25 * 1024 * 1024


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffprobe is not installed")
def test_the_film_is_at_most_sixty_seconds_without_a_sound_track():
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "csv=p=0", str(FILM)],
                         capture_output=True, text=True, check=True).stdout
    assert float(out.split()[-1]) <= 60.0
    assert "audio" not in out


def test_the_film_is_not_promoted_and_its_old_link_still_works():
    for page in ("README.md", "docs/index.html"):
        assert "hipparchus_demo_60s" not in (ROOT / page).read_text(), page
    assert (ROOT / "docs" / "media" / FILM.name).read_bytes() == FILM.read_bytes()


# RULE CHANGE (owner): the newer film now has the public name; the older, submitted film is kept byte for byte in submission/original/.
def test_the_older_film_is_byte_for_byte_what_it_was():
    assert hashlib.sha256((ROOT / "submission" / "original" / "hipparchus_demo_30s.mp4").read_bytes()).hexdigest() == OLD_FILM_SHA256

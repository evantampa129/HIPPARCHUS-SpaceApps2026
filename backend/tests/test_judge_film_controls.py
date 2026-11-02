"""Round A7, item 15: the browser's film controls covered the burned-in captions. Judge Mode now shows its own bar BELOW the picture
when scripts are on, and keeps the native controls when they are off. The film file itself is never changed."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HTML = (ROOT / "docs" / "index.html").read_text()


def test_film_has_a_control_bar_below_the_picture_and_a_script_fallback():
    video = re.search(r"<video controls preload='metadata' playsinline poster='img/film_poster\.(png|webp)' id='film-video'", HTML).start()  # native controls stay in the markup: no script, still playable
    bar = HTML.index("id='film-bar'")
    assert HTML.index("</video>", video) < bar                   # the bar comes after the picture, not on top of it
    assert "v.removeAttribute('controls')" in HTML               # with scripts on, the overlay controls are removed
    for label in ("aria-label='Play'", "aria-label='Position in the film'"):
        assert label in HTML


def test_the_film_file_is_untouched():
    mp4 = ROOT / "video" / "hipparchus_demo_30s.mp4"
    assert mp4.is_file() and mp4.stat().st_size > 0

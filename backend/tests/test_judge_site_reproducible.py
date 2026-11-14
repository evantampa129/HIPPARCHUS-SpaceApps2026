"""The committed Judge Mode page must be what make_judge_site.py writes (apart from the footer commit hash)."""
import importlib.util
import re
import sys
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "index.html").read_text()


# Load the Judge Mode site script as a module.
def _site():
    scripts = str(ROOT / "backend" / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    spec = importlib.util.spec_from_file_location("make_judge_site_under_test", ROOT / "backend" / "scripts" / "make_judge_site.py")
    mod = importlib.util.module_from_spec(spec)
    from hipparchus import archive
    saved = archive.query                  # the generator replaces archive.query at import; we put it back for the other tests
    try:
        spec.loader.exec_module(mod)
    finally:
        archive.query = saved
    return mod


def test_ported_sections_are_in_the_committed_page_verbatim():
    site = _site()
    for fn in (site.verdicts_section, site.false_colour_section, site.who_helps_section, site.proper_motion_section, site.own_target_section):
        text = fn()
        assert text.strip() and site.typeset_minus(text).strip() in PAGE, fn.__name__
    assert site.planet_x_paragraph().strip() in PAGE


def test_static_images_the_generator_keeps_exist_and_are_referenced():
    site = _site()
    for name in (*site.STATIC_IMAGES, *site.FIGURE_IMAGES, "film_poster.png"):
        assert (ROOT / "docs" / "img" / name).exists(), name
    readme = readme_and_details()
    for name in site.STATIC_IMAGES:
        assert f"docs/img/{name}" in readme


def test_scene_count_in_the_title_matches_the_manifest():
    import json
    n = len(json.loads((ROOT / "visualizations" / "manim" / "MANIFEST.json").read_text())["scenes"])
    m = re.search(r"<h2>(\w+) short scenes", PAGE)
    assert m and m.group(1) == {10: "Ten", 20: "Twenty"}[n]

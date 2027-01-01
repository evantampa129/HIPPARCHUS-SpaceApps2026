"""The README guide "Check your own target in 5 minutes": its commands exist and its Python example prints what the text says."""
import re
import sys
from pathlib import Path

from public_docs import readme_and_details
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
README = readme_and_details()
GUIDE = README[README.index("## Check your own target in 5 minutes"):README.index("## What we found, in pictures")] if "## What we found, in pictures" in README else ""


@needs("docs/DETAILS.md")
def test_the_script_flags_named_in_the_guide_exist():
    script = (ROOT / "backend" / "scripts" / "synthetic_cutouts.py").read_text()
    for flag in re.findall(r"synthetic_cutouts\.py (--\w+)", GUIDE):
        assert f'"{flag}"' in script
    for var in re.findall(r"(HIPPARCHUS_\w+)=", GUIDE):
        assert var in (ROOT / "backend" / "scripts" / "synthetic_cutouts.py").read_text() or var in (ROOT / "backend" / "hipparchus" / "serve.py").read_text() \
            or any(var in p.read_text() for p in (ROOT / "backend" / "hipparchus").glob("*.py"))


@needs("docs/DETAILS.md")
def test_the_python_example_prints_what_the_guide_says():
    sys.path.insert(0, str(ROOT / "backend"))
    code = re.search(r"```python\n(.*?)```", GUIDE, re.S).group(1)
    shown = []
    exec(compile(code.replace("print(", "shown.append("), "guide", "exec"), {"shown": shown})
    assert shown[0] == "comparison"
    assert "different wavelengths" in shown[1][0]


def test_judge_mode_links_to_the_guide():
    page = (ROOT / "docs" / "index.html").read_text()
    assert "id='own-target'" in page and "#check-your-own-target-in-5-minutes" in page

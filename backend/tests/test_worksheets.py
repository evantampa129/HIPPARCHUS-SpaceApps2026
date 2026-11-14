"""Batch A item 6: three short classroom worksheets with answer keys, written only with numbers and wording the app shows; linked from the README and Judge Mode; in the zip."""
import re
import zipfile
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
# The three worksheet files.
NAMES = ("WORKSHEET_BARNARD_MOTION.md", "WORKSHEET_WHY_NOT_COMPARE.md", "WORKSHEET_FIND_THE_ASTEROID.md")


# Text of one worksheet in the docs folder.
def _text(n):
    return (ROOT / "docs" / n).read_text()


def test_each_worksheet_has_steps_questions_an_answer_key_and_no_placeholders():
    for n in NAMES:
        t = _text(n)
        for h in ("## Steps in the app", "## Questions", "## Answer key"):
            assert h in t, (n, h)
        assert "not NASA" in t and "FORM LINK" not in t and "YOUR NAME" not in t and "[" + "TODO" not in t
        assert not re.search(r"\b20(25|26)-\d\d-\d\d\b.*\b(tested|checked|re-run)\b", t)
        q = t.split("## Questions")[1].split("## Answer key")[0]
        a = t.split("## Answer key")[1].split("## Talk about it")[0]
        nq = len(re.findall(r"^\d+\. ", q, re.M)); na = len(re.findall(r"^\d+\. ", a, re.M))
        assert nq == na >= 5, (n, nq, na)


def test_the_numbers_are_the_ones_the_stored_evidence_and_the_app_show():
    b, w, f = (_text(n) for n in NAMES)
    for s in ("58 photos, 0 usable", "10.3″ per year toward north", "46 SPHEREx positions over 370 days", "547.0 mas", "10.29 ± 0.26", "10.39"):
        assert s in b, s
    assert abs(10.29 * 10 - 102.9) < 1e-9 and abs(102.9 / 60 - 1.715) < 1e-9 and abs(10.39 - 10.29 - 0.10) < 1e-9
    for s in ("0 of 55 other epochs", "1.069 um and 1.094 um", "0.026 um is larger than the 0.014 um", "within the ±0.009 µm tolerance", "1,540", "14% ± 9%"):
        assert s in w, s
    for s in ("tracked across 7 frames", "4.8 arcsec per hour toward the north", "7 detections in 3 visits", "0.4 arcsec", "1.5 to 120 arcsec per hour"):
        assert s in f, s
    assert abs(4.8 * 24 - 115.2) < 1e-9 and abs(115.2 / 60 - 1.92) < 1e-9


def test_barnard_numbers_match_the_frozen_evidence():
    import json
    t = [v for k, v in json.loads((ROOT / "submission" / "evidence" / "proper_motion_parallax.json").read_text())["targets"].items() if "arnard" in k][0]
    f = t["new_fit_with_parallax"]
    assert round(f["mu_total_arcsec_yr"], 2) == 10.29 and round(f["mu_total_err"], 2) == 0.26
    assert f["n_selected"] == 46 and round(f["baseline_days"]) == 370 and round(f["parallax_arcsec_used"] * 1000, 1) == 547.0
    assert any(abs(c["new_fit"]["catalogue_total_arcsec_yr"] - 10.39) < 0.005 for c in t["comparisons"]), "the Gaia DR3 value shown in the app"


def test_readme_judge_mode_and_zip_link_the_worksheets():
    readme = readme_and_details(); page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    for n in NAMES:
        assert f"docs/{n}" in readme, n
        assert f"docs/{n}" in page, n
    assert "Ready-made lessons" not in readme
    with zipfile.ZipFile(ROOT / "docs" / "hipparchus_everything.zip") as z:
        for n in NAMES:
            assert z.read(f"classroom/{n}") == (ROOT / "docs" / n).read_bytes(), n

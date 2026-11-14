"""V5: the binary caveat is cited, the WISE 0855 position check matches the stored fits, systematics are listed, and no Planet X sentence claims a find."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_wise_position_check as wpc  # noqa: E402

from public_docs import readme_and_details

# Text of the README.
README = readme_and_details()
# Text of the Judge Mode page.
JUDGE = (ROOT / "docs" / "index.html").read_text()
# The public texts that are checked: README, Judge Mode page and the docs.
PUBLIC = {"README.md": README, "docs/index.html": JUDGE,
          **{f"docs/{p.name}": p.read_text() for p in (ROOT / "docs").glob("*.md")}}


def test_the_wise_position_check_is_what_the_stored_fits_give():
    stored = json.loads((ROOT / "submission" / "evidence" / "wise0855_position_check.json").read_text())
    assert stored == json.loads(json.dumps(wpc.build()))
    assert stored["n_detected"] + stored["n_not_detected"] == stored["n_epochs"] == 45


def test_the_readme_says_how_many_wise_epochs_are_detected_and_what_the_rest_mean():
    n = json.loads((ROOT / "submission" / "evidence" / "wise0855_position_check.json").read_text())
    assert f"{n['n_detected']} of {n['n_epochs']} stored epochs" in README
    assert "consistent with noise" in README and "too faint to say" in README


def test_the_close_binary_is_cited_where_the_aperture_is_discussed():
    for name, text in (("README.md", README), ("docs/index.html", JUDGE)):
        assert "Rodriguez et al. 2018" in text and "ApJ 859, 150" in text, name
    assert "cannot be assigned to either star" in README
    assert "10.3847/1538-4357/aac08f" in README


def test_systematics_are_listed_as_tested_and_not_tested():
    assert "tested and not tested" in README
    tail = README.split("Systematics, tested and not tested")[1].split("\n")[0]
    for word in ("Tested:", "Not tested:", "zodiacal", "saturation", "linear variable filters"):
        assert word in tail, word


def test_no_public_sentence_says_planet_x_was_found():
    affirmative = re.compile(r"(?<!not )(?<!n't )(?<!never )\b(found|finds|discovered|discovers|detected|detects)\b\s+(a\s+|the\s+)?(Planet\s+(X|Nine))", re.I)
    bad = [(n, m.group(0)) for n, t in PUBLIC.items() for m in affirmative.finditer(re.sub(r"<[^>]+>", " ", t))]
    assert not bad, bad
    assert "could help a search for Planet X" in README


def test_the_registration_paragraph_matches_the_stored_diagnostic():
    rows = json.loads((ROOT / "submission" / "evidence" / "registration_diagnostic_wide.json").read_text())["data"]["registration_diag_wide"]
    ok = [r for r in rows if r["status"] == "ok"]
    off = sorted(r["offset_mag_px"] for r in ok)
    med = off[len(off) // 2]
    para = README.split("Wide-cutout registration diagnostic")[1].split("\n\n")[0]
    para = re.sub(r"\s+", " ", para)
    assert f"In {len(ok)} pairs" in para and f"{off[0]:.2f}–{off[-1]:.2f} px" in para and f"median {med:.2f} px" in para
    assert f"With {min(r['n_match'] for r in ok)} to {max(r['n_match'] for r in ok)} matched stars" in para
    assert "RANSAC" in para and "independent check of the WCS" in para

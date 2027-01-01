"""One RW Aur A-B separation, computed from the Gaia DR3 positions, in every text that states it."""
import re
from pathlib import Path

from hipparchus import rw_aur_separation as s

ROOT = Path(__file__).resolve().parents[2]


def test_the_value_is_computed_from_the_two_listed_gaia_rows():
    src = (ROOT / "backend/scripts/reproduce_epsf.py").read_text()
    assert "76.95608119553, 30.40120458910" in src and "76.95654431103, 30.40131614989" in src
    assert f"{s.separation_arcsec():.2f}" == "1.49"


def test_every_text_gives_that_value_and_no_other_separation_or_citation():
    for f in ["README.md", "frontend/src/SkyExplorer.tsx", "backend/scripts/make_judge_site.py", "backend/hipparchus/jointpsf.py", "docs/index.html"]:
        t = (ROOT / f).read_text()
        assert "1.49" in t, f
        # the paper may be cited for the binary itself (an older test requires it), never as the source of the separation
        assert not re.search(r"″[^.]{0,60}Rodriguez et al\.", t), f
        assert not re.search(r"RW Aur[^.]{0,40}1\.[56]″", t), f

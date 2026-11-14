"""The two Gaia sources named near WISE 0855 are told apart, with their distances and the catalogue epoch."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_note_separates_the_two_sources():
    note = json.loads((ROOT / "submission/evidence/proper_motion_parallax.json").read_text())["targets"]["wise0855"]["gaia_note"]
    near = json.loads((ROOT / "submission/evidence/catalog_match.json").read_text())["targets"]["wise0855"]["gaia_in_aperture"][0]
    assert near["source_id"] == "5756956644387831296" and near["source_id"] not in note
    assert f"G = {near['g']:.1f} star {near['sep_from_target_arcsec']:.1f} arcsec" in note
    assert "2016.0" in note and "about 2 arcmin east" in note
    # the faint source, Gaia DR3 133.79361885 -7.24559315, against the position used here
    sep = math.hypot((133.79361885 - 133.76) * math.cos(math.radians(-7.2424)), -7.24559315 + 7.2424) * 3600
    assert 100 < sep < 135

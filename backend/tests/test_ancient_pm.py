"""D4: the education panel's numbers are reproducible from the stored source rows and the panel is never used in a result."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_ancient_pm as m  # noqa: E402

from public_docs import readme_and_details


def test_generated_file_matches_sources():
    assert json.loads((ROOT / "frontend/src/ancientPm.json").read_text()) == m.build()


def test_expected_motion_values():
    s = {x["name"]: x for x in m.build()["stars"]}
    assert set(s) == {"Arcturus", "Sirius", "Aldebaran"}
    assert abs(s["Arcturus"]["expected_total_motion_arcmin"] - 70.4) < 0.5
    assert abs(s["Sirius"]["expected_total_motion_arcmin"] - 41.4) < 0.5
    assert abs(s["Aldebaran"]["expected_total_motion_arcmin"] - 6.2) < 0.5
    assert m.build()["label"].startswith("EDUCATION ONLY")


def test_panel_labelled_and_never_imported_by_results():
    app = (ROOT / "frontend/src/App.tsx").read_text()
    assert "Education only: this is not a result of HIPPARCHUS" in app
    for f in (ROOT / "backend" / "hipparchus").rglob("*.py"):
        assert "ancient" not in f.read_text().lower() or "ancient" in f.name, f
    for f in (ROOT / "frontend" / "src").glob("*.ts*"):
        if f.name not in ("App.tsx",):
            assert "ancientPm" not in f.read_text(), f


def test_halley_is_cited_the_same_way_everywhere():
    cite = 'Halley, E. 1717, "Considerations on the Change of the Latitudes of Some of the Principal Fixt Stars", Philosophical Transactions 30, 736-738 (volume for 1717-1719)'
    assert cite in (ROOT / "docs/data/ancient_proper_motion_sources.json").read_text().replace('\\"', '"')
    assert m.build()["sources"]["halley"] == cite
    assert 'Halley 1717, "Considerations on the Change of the Latitudes of Some of the Principal Fixt Stars", Philosophical Transactions 30, 736-738' in readme_and_details()
    for f in ("README.md", "frontend/src/App.tsx", "backend/scripts/make_ancient_pm.py", "frontend/src/ancientPm.json", "docs/data/ancient_proper_motion_sources.json"):
        assert "Halley, E. 1718" not in (readme_and_details() if f == "README.md" else (ROOT / f).read_text()) and "Halley (1718)" not in (readme_and_details() if f == "README.md" else (ROOT / f).read_text()) and "In 1718" not in (readme_and_details() if f == "README.md" else (ROOT / f).read_text()), f

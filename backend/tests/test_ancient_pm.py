"""D4: the education panel's numbers are reproducible from the stored source rows and the panel is never used in a result."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_ancient_pm as m  # noqa: E402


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

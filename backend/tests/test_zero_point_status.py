"""The zero-point pre-registration carries its outcome, the report states the third attempt, and the portal note points at a section that exists."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_status_note_and_report_match_the_run():
    run = json.loads((ROOT / "submission/evidence/zero_point_run.json").read_text())
    tex = (ROOT / "report/HIPPARCHUS_AETHENOVA_FINAL.tex").read_text()
    assert "Third zero-point attempt" in tex
    assert run["bands"]["gaia"]["status"] == "NOT TESTED"
    for det in ("2", "3"):
        d = run["bands"]["2mass"]["detectors"][det]
        assert d["verdict"] == "NOT RELIABLE" and f"{d['median_ratio']:.3f}" in tex


def test_the_readme_has_the_submitted_and_later_section():
    assert "\n## What was submitted and what came later\n" in (ROOT / "README.md").read_text()

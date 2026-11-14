"""The zero-point pre-registration carries its outcome, the report states the third attempt, and the portal note points at a section that exists."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_status_note_and_report_match_the_run():
    run = json.loads((ROOT / "submission/evidence/zero_point_run.json").read_text())
    pre = (ROOT / "docs/PREREGISTRATION_ZERO_POINT.md").read_text()
    tex = (ROOT / "report/HIPPARCHUS_AETHENOVA_FINAL.tex").read_text()
    assert "Status note added after the run" in pre and "Third zero-point attempt" in tex
    assert run["bands"]["gaia"]["status"] == "NOT TESTED" and "NOT TESTED" in pre
    for det in ("2", "3"):
        d = run["bands"]["2mass"]["detectors"][det]
        assert d["verdict"] == "NOT RELIABLE" and f"{d['median_ratio']:.3f}" in tex


def test_the_portal_note_names_a_readme_section_that_exists():
    assert 'section "What was submitted and what came later"' in (ROOT / "submission/portal_texts.md").read_text()
    assert "\n## What was submitted and what came later\n" in (ROOT / "README.md").read_text()

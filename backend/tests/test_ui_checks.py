"""Every check the interface presents ran in the preset runs, or the interface says "not possible because ..." in the words of the registry."""
import json
import re
from pathlib import Path

from hipparchus import ui_checks
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
# The text of every TypeScript source file of the frontend.
FRONT = "\n".join(p.read_text() for p in sorted((ROOT / "frontend" / "src").glob("*.ts*")))
# Documentation file that holds the published table of checks.
DOC = ROOT / "docs" / "UI_CHECKS.txt"


def test_each_check_ran_in_every_preset_or_says_why_it_could_not():
    t = ui_checks.table(ROOT)
    assert len(t) == len(ui_checks.CHECKS) >= 15
    for cid, row in t.items():
        for preset in ui_checks.PRESETS:
            cell = row[preset]
            if cell["ran"] > 0:
                assert 0 <= cell["ran"] and (cell["tripped"] is None or 0 <= cell["tripped"] <= cell["ran"]), (cid, preset, cell)
            else:
                assert cell["not_possible"] and cell["not_possible"].startswith("not possible because"), (cid, preset)


def test_every_check_that_ran_nowhere_in_a_preset_has_its_reason_shown_by_the_interface():
    shown = {c[0]: c for c in ui_checks.CHECKS}
    t = ui_checks.table(ROOT)
    for cid, row in t.items():
        if any(row[p]["ran"] == 0 for p in ui_checks.PRESETS):
            ui_phrase = shown[cid][5]
            assert ui_phrase, f"{cid} did not run in a preset and the interface has no phrase for it"
            assert ui_phrase in FRONT, f"{cid}: the interface does not contain {ui_phrase!r}"
            if cid == "same_visit_null_test":      # the registry reason is the interface's own reason, word for word
                assert shown[cid][4].replace("not possible because ", "") in FRONT


def test_every_issue_code_the_pipeline_can_raise_is_in_the_registry():
    raised = set(re.findall(r'Issue\("([a-z_]+)"', (ROOT / "backend" / "hipparchus" / "quality.py").read_text()))
    registered = {c[0].removeprefix("epoch_") for c in ui_checks.CHECKS if c[2] == "epoch"}
    assert raised == registered, (raised ^ registered)


def test_every_refusal_reason_in_the_stored_runs_is_in_the_registry():
    reasons = set()
    for f in ui_checks.PRESETS.values():
        reasons |= set(ui_checks.load(ROOT, f)["refused_pairs"])
    registered = {"wavelength_mismatch", "flagged_pixels", "nan_pixels", "bad_variance"}
    assert reasons <= registered, reasons - registered


def test_a_check_that_did_not_run_is_never_reported_as_passed(monkeypatch):
    monkeypatch.setattr(ui_checks, "CHECKS", [("x", "X", "run", lambda ev: (0, None), None, None)])
    cell = ui_checks.table(ROOT)["x"]["RW Aurigae"]
    assert cell["ran"] == 0 and cell["not_possible"] is None and "tripped" not in cell     # the registry has no reason: the test above would fail it


@needs("docs/UI_CHECKS.txt")
def test_the_published_table_matches_the_stored_runs():
    t = ui_checks.table(ROOT)
    text = DOC.read_text()
    for cid, row in t.items():
        for preset in ui_checks.PRESETS:
            c = row[preset]
            cell = f"ran {c['ran']}" + (f", tripped {c['tripped']}" if c.get("tripped") is not None else "") if c["ran"] else "not possible"
            assert f"| `{cid}` |" in text and cell in text.split(f"| `{cid}` |")[1].split("\n")[0], (cid, preset, cell)

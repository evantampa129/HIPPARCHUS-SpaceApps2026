"""Functional tests of the progress-tracker logic (validate, render, --check) on a public SYNTHETIC fixture.

They need no internal file, so they run in a clean clone and in CI. The tests of the real internal tracker (docs/research, local-only) are in
test_master_progress_internal.py."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "backend" / "scripts" / "render_master_progress.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "master_progress_fixture.json"
sys.path.insert(0, str(SCRIPT.parent))
import render_master_progress as rmp


# Load the progress fixture as a dict.
def doc():
    return json.loads(FIXTURE.read_text())


# Run the progress script with the given arguments and capture its output.
def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def test_the_fixture_is_valid_and_labelled_synthetic():
    assert rmp.validate(doc()) == []
    assert "SYNTHETIC" in doc()["label"]


def test_the_rendering_is_deterministic_and_has_no_percentages():
    a, b = rmp.render(doc()), rmp.render(doc())
    assert a == b and a.startswith("# HIPPARCHUS master progress")
    assert "%" not in a
    for t in doc()["tasks"]:
        assert f"| {t['id']} |" in a


@pytest.mark.parametrize("mutate, expected", [
    (lambda d: d["tasks"][0].pop("owner"), "missing owner"),
    (lambda d: d["tasks"][1].update(status="FINISHED"), "is not one of"),
    (lambda d: d["tasks"][1].update(depends_on=["Z"]), "unknown dependency Z"),
    (lambda d: d["tasks"][0].update(evidence=""), "DONE without an evidence path"),
    (lambda d: d["tasks"].append(copy.deepcopy(d["tasks"][0])), "duplicate task ids"),
])
def test_validation_rejects_each_kind_of_broken_tracker(mutate, expected):
    d = doc()
    mutate(d)
    assert any(expected in e for e in rmp.validate(d)), rmp.validate(d)


def test_check_detects_a_stale_and_a_fresh_markdown(tmp_path):
    out = tmp_path / "progress.md"
    assert run("--src", str(FIXTURE), "--out", str(out), "--check").returncode == 1            # no Markdown yet
    assert run("--src", str(FIXTURE), "--out", str(out)).returncode == 0                       # write it
    assert run("--src", str(FIXTURE), "--out", str(out), "--check").returncode == 0            # in sync
    out.write_text(out.read_text() + "\nedited by hand\n")
    assert run("--src", str(FIXTURE), "--out", str(out), "--check").returncode == 1            # stale


def test_an_invalid_json_makes_the_script_fail_and_say_why(tmp_path):
    d = doc()
    d["tasks"][1]["status"] = "FINISHED"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(d))
    r = run("--src", str(bad), "--out", str(tmp_path / "o.md"), "--check")
    assert r.returncode == 1 and "is not one of" in r.stdout

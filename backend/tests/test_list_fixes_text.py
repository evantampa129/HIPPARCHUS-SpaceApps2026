"""Visible texts fixed after the strict live check (items 3.7 and 3.8): no developer wording, and plain words about what is and is not available."""

import re

import pytest
from hipparchus import archive, position
from hipparchus import target_evidence as te

DEV = re.compile(r"retrieval_ledger|HIPPARCHUS_|evidence directory", re.I)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv(te.ENV_DIR, raising=False)
    monkeypatch.delenv("HIPPARCHUS_PUBLIC", raising=False)


def test_the_plain_reason_hides_the_ledger_file_name_and_the_setting():
    for raw in ("The evidence directory has no retrieval_ledger.json.", "retrieval_ledger.json could not be read (x).", "HIPPARCHUS_TARGET_EVIDENCE_DIR is not set"):
        assert not DEV.search(te._plain_reason(raw))
        assert te._plain_reason(raw) == "No stored cutouts of this target are available on this server."
    named = "x.fits fails its SHA-256 check: the file was changed."
    assert te._plain_reason(named) == named          # an integrity failure keeps its specific reason


@pytest.mark.parametrize("target", ["eps_indi_b", "r_dra"])
def test_a_live_server_says_the_archive_still_lists_the_observations(target, monkeypatch, tmp_path):
    monkeypatch.setattr(archive, "OFFLINE", False)
    monkeypatch.setenv(te.ENV_DIR, str(tmp_path))          # a directory without a ledger
    lv = te.support_levels(target)
    ev = lv["OBSERVATIONS_AVAILABLE"]
    assert ev["value"] is False and not DEV.search(ev["evidence"])
    assert "No stored cutouts of this target are available" in ev["evidence"] and "lists the observations of this target when it is searched live" in ev["evidence"]
    for k in ("TEMPORAL_VIEW_VERIFIED", "SPECTRAL_VIEW_VERIFIED"):
        assert not DEV.search(lv[k]["evidence"])


def test_the_unknown_motion_note_says_what_the_module_can_and_cannot_tell():
    text = [w for w in position.check_position(10.0, 20.0, presets=[])["warnings"] if w["code"] == "MOTION_UNKNOWN"][0]["message"]
    assert "does not say whether the object moves" in text and "cannot say whether the object moves" not in text
    assert "only by a proper motion you give" in text

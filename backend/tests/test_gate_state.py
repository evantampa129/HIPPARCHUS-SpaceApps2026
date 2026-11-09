# Tests for the gate contract files and the gate state file.
import json

import pytest
from contract_helpers import check_fixture, fixture_params
from m3_contracts import common, gates


@pytest.mark.parametrize("path,wrapper", fixture_params("gates.", "valid") + fixture_params("gates.", "invalid"))
def test_gate_fixtures(path, wrapper):
    check_fixture(wrapper)


def test_gate_state_file_is_exactly_g1_unverified_g2_not_authorized_g3_blocked():
    state = gates.load_gate_state()
    assert gates.validate_gate_state(state) == []
    assert {g: v["status"] for g, v in state["gates"].items()} == {"G1": "UNVERIFIED", "G2": "NOT AUTHORIZED",
                                                                  "G3": "BLOCKED"}
    assert state["m3_status"] == "EXPERIMENTAL"


@pytest.mark.parametrize("text,claims", [("G2 PASSED", 1), ("G1 = ACCEPTED by the reviewer", 1), ("G3 is OPEN", 1),
                                         ("gate G2 approved", 1), ("G1 UNVERIFIED", 0), ("G2 NOT AUTHORIZED", 0),
                                         ("G2 NOT_AUTHORIZED", 0), ("G3 BLOCKED", 0), ("G1 = UNVERIFIED, G2 = NOT "
                                         "AUTHORIZED, G3 = BLOCKED", 0)])
def test_claim_scanner_negative_and_positive_controls(text, claims):
    assert len(gates.gate_claims(text)) == claims


def test_no_contract_file_claims_a_gate_was_passed():
    root = common.PKG_DIR
    files = [p for p in root.rglob("*") if p.suffix in (".json", ".py", ".md") and "__pycache__" not in p.parts]
    files.append(root.parent.parent / "README.md")
    assert len(files) > 100
    offenders = {}
    for p in files:
        if p.name == "gates.py":  # contains the scanner vocabulary itself
            continue
        hits = gates.gate_claims(p.read_text(encoding="utf-8"))
        if hits:
            offenders[str(p)] = hits[:2]
    assert offenders == {}


def test_every_shipped_run_manifest_and_gate_fixture_is_fixture_only():
    for _, w in common.load_fixtures():
        text = json.dumps(w["document"])
        assert "FIXTURE" in text or w["contract"] not in ("telemetry.run_manifest",), w["contract"]
        assert "\"approved\": true" not in text.lower()

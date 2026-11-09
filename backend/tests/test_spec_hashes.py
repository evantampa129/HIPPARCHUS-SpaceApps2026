"""Spec-drift stamps and rule registry. Tests that need the frozen inputs SKIP (not fail) when they are unreadable."""
import re
from pathlib import Path

import pytest
from m3_contracts import common

# Folder of the contract package.
PKG = common.PKG_DIR
# Folder of the tests.
TESTS = Path(__file__).parent
# Frozen spec files whose hashes the package records.
SOURCES = common.load_json(PKG / "spec_sources.json")["files"]
# The rule registry of the package.
RULES = common.load_json(PKG / "rules.json")["rules"]
# Rules with no invalid fixture are enforced by named executable tests instead.
TEST_COVERED = {
    "AC-15": [("test_import_isolation.py", "test_no_adapter_generator_or_scorer_implementation_is_shipped")],
    "AC-16": [("test_adapter_contract.py", "test_stub_refuses_truth_labelled_or_unknown_input_and_hash_mismatch")],
    "AC-19": [("test_adapter_contract.py", "test_socket_guard_records_and_blocks_every_kind_of_attempt"),
              ("test_adapter_contract.py", "test_stub_happy_path_runs_offline_and_produces_a_valid_output_record")],
    "AC-21": [("test_import_isolation.py", "test_contract_package_does_not_import_engine_harness_or_network_modules")],
    "GS-04": [("test_gate_state.py", "test_gate_state_file_is_exactly_g1_unverified_g2_not_authorized_g3_blocked")],
}


# Collapse whitespace so quotes can be matched across line breaks.
def _norm(text):
    return re.sub(r"\s+", " ", text)


# Collect every hash map embedded in the package's JSON files.
def _embedded_hash_maps():
    out = []
    for path in sorted(PKG.rglob("*.json")):
        if path.name in ("spec_sources.json", "rules.json"):
            continue
        doc = common.load_json(path)
        if path.parent == common.SCHEMA_DIR:
            out.append((path, doc["x-source"]["spec_files"]))
        elif path.name == "gate_state.json":
            out.append((path, doc["spec_sha256"]))
        else:
            out.append((path, doc["spec_sha256"]))
    return out


def test_every_contract_file_carries_spec_hashes_consistent_with_the_registry():
    maps = _embedded_hash_maps()
    assert len(maps) == 13 + 1 + sum(1 for _ in common.load_fixtures())
    for path, files in maps:
        assert files, path
        for rel, digest in files.items():
            assert common.HEX64.match(digest), (path, rel)
            assert SOURCES[rel] == digest, (path.name, rel)


def test_every_schema_declares_its_status_and_existing_rule_ids():
    ids = {r["id"] for r in RULES}
    for path in common.SCHEMA_DIR.glob("*.schema.json"):
        doc = common.load_json(path)
        assert "no implementation exists" in doc["x-status"]
        assert set(doc["x-source"]["rule_ids"]) <= ids and doc["x-source"]["rule_ids"]


def test_rule_registry_is_traceable_and_every_rule_is_covered():
    ids = [r["id"] for r in RULES]
    assert len(ids) == len(set(ids)) and len(ids) > 90
    covered = set()
    for _, w in common.load_fixtures():
        assert set(w["rule_ids"]) <= set(ids), w["rule_ids"]
        if w["kind"] == "invalid":
            covered |= set(w["rule_ids"])
    for r in RULES:
        assert r["spec_file"] in SOURCES and r["quote"] and r["section"]
        if r["id"] not in covered:
            assert r["id"] in TEST_COVERED, f"rule {r['id']} has neither an invalid fixture nor a named test"
    for rule, refs in TEST_COVERED.items():
        for fname, func in refs:
            assert f"def {func}(" in (TESTS / fname).read_text(), (rule, func)
    decisions = [r["id"] for r in RULES if r["kind"] != "spec"]
    assert decisions and all("note" in r for r in RULES if r["kind"] != "spec")


def test_drift_detection_logic_with_synthetic_files(tmp_path):
    (tmp_path / "a.md").write_text("alpha")
    digest = common.file_sha256(tmp_path / "a.md")
    assert common.spec_drift({"a.md": digest}, tmp_path) == ({}, [])
    (tmp_path / "a.md").write_text("alpha changed")
    bad, missing = common.spec_drift({"a.md": digest}, tmp_path)
    assert list(bad) == ["a.md"] and missing == []
    bad, missing = common.spec_drift({"gone.md": digest}, tmp_path)
    assert bad == {} and missing == ["gone.md"]
    assert common.recompute_spec_hash("a.md", tmp_path / "nowhere") is None


# Skip the calling test when the frozen methodology files cannot be read.
def _need_frozen():
    if not common.frozen_available():
        pytest.skip("frozen methodology package is not readable here")
    missing = [rel for rel in SOURCES if not (common.FROZEN_ROOT / rel).is_file()]
    if missing:
        pytest.skip(f"frozen files not readable: {missing}")


def test_recorded_hashes_match_the_live_frozen_files():
    _need_frozen()
    bad, missing = common.spec_drift(SOURCES)
    assert bad == {} and missing == []
    for path, files in _embedded_hash_maps():
        assert common.spec_drift(files) == ({}, []), path.name


def test_every_rule_quote_is_found_verbatim_in_its_frozen_spec_file():
    _need_frozen()
    cache, missing = {}, []
    for r in RULES:
        text = cache.setdefault(r["spec_file"], _norm((common.FROZEN_ROOT / r["spec_file"]).read_text(encoding="utf-8")))
        if _norm(r["quote"]) not in text:
            missing.append(r["id"])
    assert missing == []


def test_live_checks_skip_instead_of_fail_when_the_frozen_inputs_are_unreadable(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "FROZEN_ROOT", tmp_path / "not-there")
    with pytest.raises(pytest.skip.Exception):
        _need_frozen()
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(common, "FROZEN_ROOT", empty)
    with pytest.raises(pytest.skip.Exception):
        _need_frozen()

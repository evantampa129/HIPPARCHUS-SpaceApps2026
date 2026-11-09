# Tests for the generator contract: its fixtures and the hand-checked cadence arithmetic.
import hashlib
import json

import pytest
from contract_helpers import check_fixture, first_fixture, fixture_params
from m3_contracts import common, generator

CONFIG = first_fixture("generator.config", "config_fixture_namespace")


@pytest.mark.parametrize("path,wrapper", fixture_params("generator.", "valid"))
def test_valid_fixture_accepted(path, wrapper):
    check_fixture(wrapper)


@pytest.mark.parametrize("path,wrapper", fixture_params("generator.", "invalid"))
def test_invalid_fixture_rejected_for_the_stated_rule(path, wrapper):
    check_fixture(wrapper)


def test_cadence_hand_oracle():
    short = generator.visit_epochs(CONFIG["cadence"]["schedules"]["synthetic_short"])
    ext = generator.visit_epochs(CONFIG["cadence"]["schedules"]["synthetic_extended"])
    assert len(short) == len(ext) == 15
    # hand arithmetic from the spec: third visit removed -> 57 - (8 + 0.5) = 48.5 ; 59 - (10 + 0.5) = 48.5
    assert generator.gap_after_removing_visit(CONFIG["cadence"]["schedules"]["synthetic_short"], 2) == 57 - 8.5 == 48.5
    assert generator.gap_after_removing_visit(CONFIG["cadence"]["schedules"]["synthetic_extended"], 2) == 59 - 10.5 == 48.5
    assert generator.max_gap(ext) == 106.75 - 59.5 == 47.25
    assert generator.max_gap(short) == 24.5
    assert 24.5 < 48 and 47.25 < 48 < 48.5  # below, near (just under) and above dt_max after masking


def test_capacity_arithmetic_leaves_no_duplicate_headroom_for_crowded_with_two_movers():
    cap = CONFIG["background"]["capacity"]
    assert 15 * (5 + 2) == 105 and 15 * (10 + 2) == 180 == cap["input_cap_detections"]


def test_proposal_deviation_report_is_informational_and_detects_changes():
    assert generator.proposal_deviations(CONFIG) == []
    changed = json.loads(json.dumps(CONFIG))
    changed["families"]["hilda"]["a_au"] = [3.80, 3.95]
    assert generator.validate_config(changed) == []  # a reviewer may lock different ranges
    assert any("hilda.a_au" in d for d in generator.proposal_deviations(changed))


def test_canonical_hash_is_deterministic_key_order_free_and_row_order_sensitive():
    det = first_fixture("generator.detections", "detections_injection_with_undetected_mover")
    again = json.loads(json.dumps(det))
    assert common.canonical_sha256(det) == common.canonical_sha256(again)
    shuffled = {k: det[k] for k in reversed(list(det))}
    assert common.canonical_sha256(shuffled) == common.canonical_sha256(det)
    reordered = json.loads(json.dumps(det))
    reordered["rows"][0], reordered["rows"][1] = reordered["rows"][1], reordered["rows"][0]
    assert common.canonical_sha256(reordered) != common.canonical_sha256(det)  # order is part of canonical bytes
    assert generator.validate_detections(reordered) == []  # ...but a row-order change is still a valid table


def test_namespace_digest_golden_vector_and_lineage_separation():
    golden = hashlib.sha256(b'[4242,"inj-0","orbit","m0"]').hexdigest()
    assert generator.reference_namespace_digest(4242, "inj-0", "orbit", "m0") == golden
    base = generator.reference_namespace_digest(4242, "inj-0", "orbit", "m0")
    others = {generator.reference_namespace_digest(4243, "inj-0", "orbit", "m0"),
              generator.reference_namespace_digest(4242, "inj-1", "orbit", "m0"),
              generator.reference_namespace_digest(4242, "inj-0", "dropout", "m0"),
              generator.reference_namespace_digest(4242, "inj-0", "orbit", "m1")}
    assert base not in others and len(others) == 4
    # all six streams give distinct digests for one block (separate streams)
    comps = CONFIG["stream_derivation"]["components"]
    assert len({generator.reference_namespace_digest(4242, "b", c, "i") for c in comps}) == 6


def test_forbidden_primitives_are_audited_in_source_text():
    bad = "from motion import two_body_track\nx = synthetic_field()\nimport socket\n"
    findings = common.audit_source(bad)
    assert any("two_body_track" in f for f in findings) and any("motion" in f for f in findings)
    assert any("socket" in f for f in findings)
    assert common.audit_source("import math\nvalue = math.sqrt(2)\n") == []
    assert generator.REQUIRED_FORBIDDEN_PRIMITIVES <= set(CONFIG["independence"]["forbidden_primitives"])


def test_selection_rule_cannot_look_at_linker_results():
    sel = CONFIG["geometry_selection"]
    assert sel["eligibility_depends_on"] == ["latent_geometry"]
    assert not any(sel[k] for k in ("uses_linker_performance", "uses_known_object_tracks", "uses_fitted_rate",
                                    "uses_search_result"))
    assert CONFIG["independence"]["uses_known_object_tracks_for_selection"] is False


def test_detection_columns_are_exactly_the_specified_set():
    assert generator.DET_COLUMNS == ("det_id", "exposure_id", "detector", "mjd_utc", "ra_deg", "dec_deg",
                                     "sigma_arcsec", "observer_xyz_km")
    det = first_fixture("generator.detections", "detections_null_crowded_no_mover")
    assert all(tuple(r) == generator.DET_COLUMNS or set(r) == set(generator.DET_COLUMNS) for r in det["rows"])
    assert len(det["rows"]) == 4 * 10  # four retained exposures x exactly 10 background rows


def test_truth_is_never_part_of_the_adapter_visible_tables():
    for _, wrapper in common.load_fixtures("generator"):
        if wrapper["contract"] == "generator.truth" and wrapper["kind"] == "valid":
            assert wrapper["document"]["adapter_mount_allowed"] is False
        if wrapper["contract"] == "generator.detections" and wrapper["kind"] == "valid":
            assert not any("truth" in k or "mover" in k for r in wrapper["document"]["rows"] for k in r)

import json
import os
import socket
from fractions import Fraction

import pytest
from contract_helpers import check_fixture, first_fixture, fixture_params
from fixture_adapter_stub import StubAdapter
from m3_contracts import adapter, common, constants
from socket_guard import NetworkBlocked, SocketGuard

PLAN_PATH = common.FROZEN_ROOT / "plan.json"


@pytest.mark.parametrize("path,wrapper", fixture_params("adapter.", "valid"))
def test_valid_fixture_accepted(path, wrapper):
    check_fixture(wrapper)


@pytest.mark.parametrize("path,wrapper", fixture_params("adapter.", "invalid"))
def test_invalid_fixture_rejected_for_the_stated_rule(path, wrapper):
    check_fixture(wrapper)


def test_q_schedule_hand_oracle():
    # q = 1/D from the frozen grids; hand arithmetic: main lo=1/5, hi=2/3, step (2/3-1/5)/5 = 7/75
    assert adapter.expected_q_schedule("main", "grid_full") == ["1/5", "22/75", "29/75", "12/25", "43/75", "2/3"]
    assert adapter.expected_q_schedule("main", "grid_1") == ["29/75"]            # index (6-1)//2, tie -> lower q
    assert adapter.expected_q_schedule("main", "grid_3") == ["1/5", "29/75", "2/3"]
    assert adapter.expected_q_schedule("main", "observed") == []
    wide = adapter.expected_q_schedule("wide", "grid_full")
    near = adapter.expected_q_schedule("near", "grid_full")
    assert (len(wide), wide[0], wide[-1]) == (20, "1/7", "2")
    assert (len(near), near[0], near[-1]) == (49, "1/5", "5")
    assert adapter.expected_q_schedule("near", "grid_1") == ["13/5"]              # exact centre of 49 points
    assert adapter.expected_q_schedule("wide", "grid_1") == [wide[9]]


@pytest.mark.parametrize("family,count", [("main", 6), ("wide", 20), ("near", 49)])
def test_q_schedule_is_positive_ascending_float_exact_and_within_the_step(family, count):
    for arm, n in (("grid_1", 1), ("grid_3", 3), ("grid_full", count)):
        qs = adapter.expected_q_schedule(family, arm)
        assert len(qs) == n and adapter.validate_q_list(qs) == []
        floats = [adapter.q_to_float(q) for q in qs]
        assert floats == [float(Fraction(q)) for q in qs]
        assert all(b > a > 0 for a, b in zip(floats, floats[1:]))
    full = [Fraction(q) for q in adapter.expected_q_schedule(family, "grid_full")]
    assert all(b - a <= Fraction(1, 10) for a, b in zip(full, full[1:]))


def test_q_list_rejections():
    assert adapter.validate_q_list(["0"]) and adapter.validate_q_list(["-1/2"])
    assert adapter.validate_q_list(["1/2", "1/2"]) and adapter.validate_q_list(["2/3", "1/5"])
    assert adapter.validate_q_list(["nan"]) and adapter.validate_q_list(["1/0"])


def test_design_counts_reproduce_the_frozen_totals():
    got = adapter.expected_design_counts()
    for key, value in constants.EXPECTED_TOTALS.items():
        assert got[key] == value, key
    assert len(got["job_keys"]) == len(set(got["job_keys"])) == 160
    assert max(max(1, len(adapter.expected_q_schedule(f, "grid_full"))) for f in constants.FAMILIES) == \
        constants.PLAN_CAPS["hypotheses_per_job"]


def test_terminal_ledger_one_record_per_planned_job():
    keys = adapter.expected_design_counts()["job_keys"]
    assert adapter.validate_terminal_ledger(keys, keys) == []
    assert any("missing" in e for e in adapter.validate_terminal_ledger(keys[:-1], keys))
    assert any("duplicate" in e for e in adapter.validate_terminal_ledger(keys + [keys[0]], keys))
    assert any("unplanned" in e for e in adapter.validate_terminal_ledger(keys + [("x", "y", "z", "w")], keys))


def test_path_policy_strings():
    assert adapter.path_policy_errors("mount/detections.json") == []
    for bad in ("../a", "/abs", "a\\b", "https://h/x", "file:///x", "m/truth.json", "m/x_PROTECTED.fits",
                "m/Kleopatra.json", "m/cache/x"):
        assert adapter.path_policy_errors(bad), bad


@pytest.mark.skipif(not PLAN_PATH.is_file(), reason="frozen plan.json not readable")
def test_constants_match_live_plan_and_harness():
    plan = json.loads(PLAN_PATH.read_text())
    assert plan["caps"] == constants.PLAN_CAPS
    assert plan["engine_profile"] == constants.ENGINE_PROFILE
    assert plan["grids"] == constants.GRIDS
    assert plan["injection"]["classes"] == constants.INJECTION_CLASSES
    assert tuple(plan["injection"]["brightness"]) == constants.INJECTION_BRIGHTNESS
    assert tuple(plan["gap"]["cadences"]) == constants.GAP_CADENCES
    assert tuple(plan["gap"]["variants"]) == constants.GAP_VARIANTS
    assert plan["state"] == "PROPOSED_NOT_AUTHORIZED"
    harness = (common.FROZEN_ROOT / "harness.py").read_text()
    assert '"main" if cadence == "synthetic_short" else "wide"' in harness  # gap family lives only in harness.py


# ---------------- executable "no network / no protected data" invariants against a STUB adapter ----------------
def _env(tmp_path, rows_doc=None):
    mount, out = tmp_path / "mount", tmp_path / "out"
    mount.mkdir(); out.mkdir()
    doc = rows_doc or first_fixture("generator.detections", "detections_injection_with_undetected_mover")
    data = common.canonical_bytes(doc)
    (mount / "detections.json").write_bytes(data)
    import hashlib
    req = json.loads(json.dumps(first_fixture("adapter.request", "request_grid_3_wide")))
    req["detections_blob"].update(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                                  n_detections=len(doc["rows"]), relative_path="detections.json")
    return mount, out, req, doc


def test_stub_happy_path_runs_offline_and_produces_a_valid_output_record(tmp_path):
    mount, out, req, _ = _env(tmp_path)
    stub = StubAdapter(mount, out)
    with SocketGuard() as guard:
        result = stub.run(req)
    assert guard.attempts == [] and result["status"] == "OK"
    assert adapter.validate_output(stub.to_output_record(req, result), req) == []
    assert [l["q_exact"] for l in result["lines"]] == req["q_inverse_au_exact"]
    assert [l["q_float_hex"] for l in result["lines"]] == [float(Fraction(q)).hex() for q in req["q_inverse_au_exact"]]
    assert sorted(p.name for p in out.iterdir()) == [result["output_name"]]  # temp file renamed away


def test_socket_guard_records_and_blocks_every_kind_of_attempt():
    with SocketGuard() as guard:
        with pytest.raises(NetworkBlocked):
            socket.create_connection(("203.0.113.1", 80))
        with pytest.raises(NetworkBlocked):
            socket.getaddrinfo("example.invalid", 80)
        with pytest.raises(NetworkBlocked):
            socket.gethostbyname("example.invalid")
        s = socket.socket()
        try:
            with pytest.raises(NetworkBlocked):
                s.connect(("203.0.113.1", 80))
            with pytest.raises(NetworkBlocked):
                s.connect_ex(("203.0.113.1", 80))
        finally:
            s.close()
    labels = [a[0] for a in guard.attempts]
    assert labels == ["socket.create_connection", "socket.getaddrinfo", "socket.gethostbyname",
                      "socket.socket.connect", "socket.socket.connect_ex"]
    # guard is removed afterwards (the original functions are back)
    assert socket.create_connection.__name__ == "create_connection"


def test_a_misbehaving_adapter_would_be_caught_by_the_guard(tmp_path):
    class Phoning(StubAdapter):
        def run(self, request):
            socket.create_connection(("203.0.113.1", 443))  # negative control: tries to download
            return super().run(request)
    mount, out, req, _ = _env(tmp_path)
    with SocketGuard() as guard, pytest.raises(NetworkBlocked):
        Phoning(mount, out).run(req)
    assert len(guard.attempts) == 1


@pytest.mark.parametrize("rel,expect", [("../outside.json", "traversal"), ("sub/../../x.json", "traversal"),
                                         ("https://example.invalid/d.json", "URI"), ("truth/manifest.json", "token"),
                                         ("mount/kleopatra.json", "token"), ("x_PROTECTED.json", "token")])
def test_stub_refuses_forbidden_path_forms(tmp_path, rel, expect):
    mount, out, req, _ = _env(tmp_path)
    req["detections_blob"]["relative_path"] = rel
    with SocketGuard() as guard:
        res = StubAdapter(mount, out).run(req)
    assert res["status"] == "INPUT_REJECTED" and guard.attempts == []
    assert list(out.iterdir()) == []


def test_stub_refuses_symlink_hardlink_directory_and_outside_allowlist(tmp_path):
    mount, out, req, _ = _env(tmp_path)
    secret = tmp_path / "outside_secret.json"
    secret.write_bytes((mount / "detections.json").read_bytes())
    os.symlink(secret, mount / "linked.json")
    os.link(mount / "detections.json", mount / "hard.json")
    (mount / "dir").mkdir()
    for rel in ("linked.json", "hard.json", "dir", "missing.json"):
        r = json.loads(json.dumps(req)); r["detections_blob"]["relative_path"] = rel
        assert StubAdapter(mount, out).run(r)["status"] == "INPUT_REJECTED", rel
    # a symlinked directory component pointing outside the mount
    os.symlink(tmp_path, mount / "escape")
    r = json.loads(json.dumps(req)); r["detections_blob"]["relative_path"] = "escape/outside_secret.json"
    assert "symlink" in StubAdapter(mount, out).run(r)["reason"] or "allowlist" in StubAdapter(mount, out).run(r)["reason"]


def test_stub_refuses_truth_labelled_or_unknown_input_and_hash_mismatch(tmp_path):
    doc = json.loads(json.dumps(first_fixture("generator.detections", "detections_injection_with_undetected_mover")))
    doc["rows"][0]["mover_id"] = "m0"
    mount, out, req, _ = _env(tmp_path, doc)
    res = StubAdapter(mount, out).run(req)
    assert res["status"] == "INPUT_REJECTED" and "mover_id" in res["reason"]
    (tmp_path / "b").mkdir()
    mount2, out2, req2, _ = _env(tmp_path / "b")
    (mount2 / "detections.json").write_bytes(b"{}")  # bytes differ from the hash the manifest declared
    assert "hash" in StubAdapter(mount2, out2).run(req2)["reason"]


def test_stub_refuses_non_finite_json_and_oversized_input(tmp_path):
    mount, out, req, _ = _env(tmp_path)
    import hashlib
    bad = b'{"rows": [NaN]}'
    (mount / "detections.json").write_bytes(bad)
    req["detections_blob"].update(sha256=hashlib.sha256(bad).hexdigest(), bytes=len(bad))
    assert "strict JSON" in StubAdapter(mount, out).run(req)["reason"]
    big = b" " * (256 * 1024 + 1)
    (mount / "detections.json").write_bytes(big)
    req["detections_blob"].update(sha256=hashlib.sha256(big).hexdigest(), bytes=len(big))
    assert StubAdapter(mount, out).run(req)["status"] == "INPUT_REJECTED"


def test_stub_never_overwrites_an_existing_output(tmp_path):
    mount, out, req, _ = _env(tmp_path)
    stub = StubAdapter(mount, out)
    first = stub.run(req)
    content = (out / first["output_name"]).read_bytes()
    second = stub.run(req)
    assert second["status"] == "INPUT_REJECTED" and "overwrite" in second["reason"]
    assert (out / first["output_name"]).read_bytes() == content
    assert [p.name for p in out.iterdir()] == [first["output_name"]]


def test_stub_rejects_requests_that_fail_the_contract_before_touching_files(tmp_path):
    mount, out, req, _ = _env(tmp_path)
    req["truth_manifest"] = "x"
    res = StubAdapter(mount, out).run(req)
    assert res["status"] == "INPUT_REJECTED" and "truth" in res["reason"]


@pytest.mark.parametrize("family,arm,n", [("main", "grid_1", 1), ("main", "grid_3", 3), ("main", "grid_full", 6),
                                          ("wide", "grid_full", 20), ("near", "grid_full", 49),
                                          ("none", "observed", 1)])
def test_stub_emits_exactly_one_terminal_line_per_expected_hypothesis(tmp_path, family, arm, n):
    mount, out, req, _ = _env(tmp_path)
    req["arm"], req["family"] = arm, family
    req["q_inverse_au_exact"] = adapter.expected_q_schedule(family, arm) if arm != "observed" else []
    req["link_params"]["systematic_arcsec"] = 0.4 if arm == "observed" else 0.15
    res = StubAdapter(mount, out).run(req)
    assert res["status"] == "OK" and len(res["lines"]) == n
    assert [l["index"] for l in res["lines"]] == list(range(n))
    assert adapter.validate_output(StubAdapter(mount, out).to_output_record(req, res), req) == []

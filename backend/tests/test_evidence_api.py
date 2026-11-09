"""Read-only scientific evidence API (hipparchus/evidence_api.py): exact agreement with the stored artifacts, hash
verification, fail-safe behaviour, no path leakage, honest status flags and a stable schema. Offline; no cache, no IRSA."""

import ast
import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import candidates_api, evidence_api
from hipparchus.protection import is_protected_name

REAL = evidence_api.EVIDENCE_DIR
C1, C2 = "hc-6f2e8ca680bf", "hc-8df9b490a668"
FILES = ["evidence_registry.json", "m1_completeness_summary.json", "bayes_baseline_benchmark.json", "injection_recovery.json", "linking_benchmark.json",
         "linking_benchmark_stale_notice.json", "m2_feasibility_simulations.json", "m0_redesign_fit_only.json", "discovery_candidates.json", "discovery_field_manifest.json"]


# A test client for an app that mounts only the candidate and evidence routers.
def _app() -> TestClient:
    app = FastAPI()
    app.include_router(candidates_api.router)
    app.include_router(evidence_api.router)
    return TestClient(app)


@pytest.fixture
def ev(tmp_path, monkeypatch):
    """The real stored artifacts copied to a temporary directory, so a test can damage them."""
    for f in FILES:
        shutil.copy(REAL / f, tmp_path / f)
    monkeypatch.setattr(evidence_api, "EVIDENCE_DIR", tmp_path)
    monkeypatch.setattr(candidates_api, "EVIDENCE_DIR", tmp_path)
    evidence_api._PARSED.clear()
    return tmp_path, _app()


# Read one stored evidence file from the repository as JSON.
def stored(name):
    return json.loads((REAL / name).read_text())


# ---------- the registry itself ----------

def test_registry_hashes_match_the_stored_artifacts():
    import hashlib
    reg = stored("evidence_registry.json")
    for a in reg["artifacts"]:
        p = REAL / Path(a["path"]).name
        assert p.is_file(), a["id"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == a["sha256"], f"{a['id']} changed: update the registry on purpose, after reading why"
        assert not re.search(r"PROTECTED|holdout|feige|gd_?108|gd_?50|g_?93", a["path"], re.IGNORECASE)


def test_registry_never_upgrades_a_module():
    mods = stored("evidence_registry.json")["modules"]
    assert {m: v["scientific_status"] for m, v in mods.items()} == {"M0": "BLOCKED", "M1": "EXPERIMENTAL", "M2": "NOT_CALIBRATED",
                                                                    "M3": "EXPERIMENTAL", "M4": "EXPERIMENTAL"}
    assert all("validated" not in v["scientific_status"].lower() for v in mods.values())


# ---------- index ----------

def test_index_reports_each_module_with_its_state(ev):
    j = ev[1].get("/api/evidence").json()
    assert j["is_discovery"] is False and j["validated"] is False and j["schema_version"] == "evidence/1"
    got = {m["module"]: (m["scientific_status"], m["evidence_state"]) for m in j["modules"]}
    assert got == {"M0": ("BLOCKED", "partial"), "M1": ("EXPERIMENTAL", "current"), "M2": ("NOT_CALIBRATED", "current"),
                   "M3": ("EXPERIMENTAL", "stale"), "M4": ("EXPERIMENTAL", "current")}
    m3 = next(m for m in j["modules"] if m["module"] == "M3")
    assert any(a["artifact_status"] == "stale" and a["stale_reason"] for a in m3["artifacts"])
    assert all(a["check"] == "verified" for m in j["modules"] for a in m["artifacts"])


# ---------- exact agreement with the stored numbers ----------

@pytest.mark.parametrize("cid", [C1, C2])
def test_model_comparison_equals_the_stored_demonstration(ev, cid):
    j = ev[1].get(f"/api/evidence/candidates/{cid}").json()
    demo = stored("bayes_baseline_benchmark.json")["demonstration"]
    row = next(r for r in demo["feature_table"] if r["place_id"] == cid)
    det = demo["details"][cid]
    mc = j["model_comparison"]
    assert mc["log_bf_vs_H0"] == det["result"]["log_bf_vs_H0"]
    assert mc["log_bf_pairwise"] == det["result"]["log_bf_pairwise"]
    assert mc["priors"] == det["result"]["priors"]
    assert mc["sensitivity"] == [{k: p[k] for k in ("varied", "value", "log_bf_H1", "log_bf_H2", "log_bf_H3", "log_bf_HT", "top_scoring")}
                                 for p in det["sensitivity"]]
    assert mc["top_scoring_hypothesis"] == row["top_scoring_hypothesis"] == det["result"]["top_scoring_hypothesis"]
    assert (mc["n_pairs"], mc["n_exposures"], mc["snr"], mc["max_abs_nominal_z"]) == (row["n_pairs"], row["n_exposures"], row["snr"], row["max_abs_nominal_z"])
    assert mc["h1_flux_scale_choices"] == det["h1_flux_scale_choices"]
    assert mc["project_record"] == {k: det["project_record"][k] for k in mc["project_record"]}
    assert mc["rank_among_stored_candidates"] == demo["ranking_by_default_column"]["order"].index(cid) + 1
    sx = det["single_exposure_reading"]
    assert {k: mc["single_exposure_reading"][k] for k in sx if k in mc["single_exposure_reading"]} == {k: sx[k] for k in mc["single_exposure_reading"]}
    assert mc["development_field_only"] is True and mc["scores_are_probabilities"] is False and "not probabilities" in mc["reading"]


def test_detectability_equals_the_stored_candidate1_record_and_only_for_that_candidate(ev):
    rep = stored("injection_recovery.json")["candidate1_reproduction"]
    j1 = ev[1].get(f"/api/evidence/candidates/{C1}").json()
    d = j1["detectability"]
    for k in ("obs_id", "image_value", "variance_pixel", "variance_5x5_median", "variance_factor"):
        assert d[k] == rep[k]
    assert d["pixel_xy"] == rep["pixel_xy"]
    assert d["detections"]["var_nsigma5.0"] is None and d["detections"]["novar_nsigma5.0"] == rep["detections"]["novar_nsigma5.0"]
    assert d["not_a_completeness_claim"] is True
    j2 = ev[1].get(f"/api/evidence/candidates/{C2}").json()
    assert j2["detectability"] is None
    assert any(u["kind"] == "detectability" and u["module"] == "M1" and u["reason"] for u in j2["unavailable"])


@pytest.mark.parametrize("cid", [C1, C2])
def test_status_comes_from_the_candidate_record_and_flags_are_fixed(ev, cid):
    j = ev[1].get(f"/api/evidence/candidates/{cid}").json()
    rec = next(r for r in stored("discovery_candidates.json")["candidates"] if r["candidate_id"] == cid)
    st = candidates_api.derive_status(rec)
    assert (j["scientific_status"], j["statistical_validity"], j["status_reasons"]) == (st["scientific_status"], st["statistical_validity"], st["status_reasons"])
    assert j["is_discovery"] is False and j["validated"] is False
    assert any(u["kind"] == "moving_object_linking" and u["module"] == "M3" and "stale" in u["reason"] for u in j["unavailable"])
    assert "M2 is NOT_CALIBRATED" in j["model_comparison"]["m2_note"]


# ---------- fail-safe behaviour ----------

def test_missing_artifact_is_withheld_with_a_reason_not_zero(ev):
    tmp, c = ev
    (tmp / "bayes_baseline_benchmark.json").unlink()
    j = c.get(f"/api/evidence/candidates/{C1}").json()
    assert j["model_comparison"] is None
    u = next(x for x in j["unavailable"] if x["kind"] == "model_comparison")
    assert "not present" in u["reason"]
    assert j["detectability"] is not None                      # the other evidence is still served
    assert next(p for p in j["provenance"] if p["id"] == "m4.bayes_baseline_benchmark")["check"] == "missing"
    idx = c.get("/api/evidence").json()
    assert next(m for m in idx["modules"] if m["module"] == "M4")["evidence_state"] == "unavailable"


def test_modified_artifact_is_withheld_and_its_values_never_served(ev):
    tmp, c = ev
    p = tmp / "bayes_baseline_benchmark.json"
    p.write_text(p.read_text().replace("46.6280869396796", "99.9999999999999"))
    j = c.get(f"/api/evidence/candidates/{C1}").json()
    assert j["model_comparison"] is None
    assert "99.99" not in json.dumps(j) and "46.6280869396796" not in json.dumps(j)
    prov = next(x for x in j["provenance"] if x["id"] == "m4.bayes_baseline_benchmark")
    assert prov["check"] == "hash_mismatch" and prov["sha256"] != prov["expected_sha256"]
    u = next(x for x in j["unavailable"] if x["kind"] == "model_comparison")
    assert "differs from the hash in the registry" in u["reason"]
    assert next(m for m in c.get("/api/evidence").json()["modules"] if m["module"] == "M4")["evidence_state"] == "modified"


def test_a_registry_hash_that_is_wrong_withholds_the_artifact(ev):
    tmp, c = ev
    reg = json.loads((tmp / "evidence_registry.json").read_text())
    next(a for a in reg["artifacts"] if a["id"] == "m1.injection_recovery")["sha256"] = "0" * 64
    (tmp / "evidence_registry.json").write_text(json.dumps(reg))
    j = c.get(f"/api/evidence/candidates/{C1}").json()
    assert j["detectability"] is None and any(u["module"] == "M1" for u in j["unavailable"])


def test_non_finite_json_in_an_artifact_is_withheld(ev):
    tmp, c = ev
    reg = json.loads((tmp / "evidence_registry.json").read_text())
    p = tmp / "bayes_baseline_benchmark.json"
    p.write_text(p.read_text().replace("46.6280869396796", "NaN", 1))
    import hashlib
    next(a for a in reg["artifacts"] if a["id"] == "m4.bayes_baseline_benchmark")["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    (tmp / "evidence_registry.json").write_text(json.dumps(reg))
    j = c.get(f"/api/evidence/candidates/{C1}").json()
    assert j["model_comparison"] is None
    assert next(p for p in j["provenance"] if p["id"] == "m4.bayes_baseline_benchmark")["check"] == "unreadable"


def test_invalid_or_missing_registry_is_a_503_without_details(ev):
    tmp, c = ev
    (tmp / "evidence_registry.json").write_text("{not json")
    r = c.get("/api/evidence")
    assert r.status_code == 503 and str(tmp) not in r.text
    (tmp / "evidence_registry.json").unlink()
    assert c.get("/api/evidence/candidates/" + C1).status_code == 503


@pytest.mark.parametrize("cid", ["hc-000000000000", "hc-ZZZZZZZZZZZZ", "..%2Fetc%2Fpasswd", "x", "hc-6f2e8ca680bf%00"])
def test_unknown_or_malformed_candidate_ids_are_404(ev, cid):
    assert ev[1].get(f"/api/evidence/candidates/{cid}").status_code in (404, 422)


# ---------- leakage, finiteness, vocabulary, schema ----------

# Yield (path, key, value) for every entry of a nested JSON value, depth first.
def _walk(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield path + "/" + k, k, v
            yield from _walk(v, path + "/" + k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _walk(v, f"{path}[{i}]")


def test_no_filesystem_path_leaks_and_every_path_is_repository_relative(ev):
    tmp, c = ev
    for url in ("/api/evidence", f"/api/evidence/candidates/{C1}", f"/api/evidence/candidates/{C2}"):
        text = c.get(url).text
        assert str(tmp) not in text and "/home/" not in text and "/tmp/" not in text, url
        for m in re.finditer(r'"path":\s*"([^"]+)"', text):
            assert m.group(1).startswith("submission/") and ".." not in m.group(1), m.group(1)
    (tmp / "injection_recovery.json").unlink()
    text = c.get(f"/api/evidence/candidates/{C1}").text
    assert str(tmp) not in text


def test_responses_are_finite_and_use_no_probability_vocabulary(ev):
    c = ev[1]
    for url in ("/api/evidence", f"/api/evidence/candidates/{C1}", f"/api/evidence/candidates/{C2}"):
        r = c.get(url)
        j = r.json()
        json.dumps(j, allow_nan=False)
        assert not re.search(r"\b(NaN|Infinity)\b", r.text)
        keys = {k.lower() for _, k, _ in _walk(j)}
        assert not keys & {"probability", "posterior", "confidence", "p_value", "significance_sigma", "discovery_probability"}, keys
        assert [v for _, k, v in _walk(j) if k in ("is_discovery", "validated")] and all(v is False for _, k, v in _walk(j) if k in ("is_discovery", "validated"))


def test_response_schema_is_stable():
    spec = FastAPI()
    spec.include_router(evidence_api.router)
    s = spec.openapi()["components"]["schemas"]
    pick = lambda n: s.get(n + "-Output") or s[n]
    assert sorted(pick("CandidateEvidence")["properties"]) == sorted(
        ["notice", "schema_version", "candidate_id", "scientific_status", "statistical_validity", "status_reasons", "is_discovery", "validated",
         "model_comparison", "detectability", "unavailable", "limitations", "modules", "provenance"])
    assert sorted(pick("CandidateEvidence")["required"]) == sorted(pick("CandidateEvidence")["properties"])
    assert pick("CandidateEvidence")["properties"]["is_discovery"]["const"] is False or pick("CandidateEvidence")["properties"]["is_discovery"].get("enum") == [False]
    assert set(pick("ModuleSummary")["properties"]["scientific_status"]["enum"]) == {"BLOCKED", "EXPERIMENTAL", "NOT_CALIBRATED"}
    assert sorted(pick("ArtifactProvenance")["properties"]) == sorted(["id", "path", "sha256", "expected_sha256", "size_bytes", "check", "artifact_status", "stale_reason"])


def test_typescript_types_match_the_openapi_models():
    import test_api_contracts as T
    app = FastAPI()
    app.include_router(evidence_api.router)
    spec = app.openapi()
    pairs = {"ArtifactProvenance": "ArtifactProvenance", "ReviewInfo": "ReviewInfo", "ModuleSummary": "ModuleSummary", "EvidenceIndex": "EvidenceIndex",
             "Detection": "Detection", "SensitivityPoint": "SensitivityPoint", "SingleExposureReading": "SingleExposureReading", "ProjectRecord": "ProjectRecord",
             "ModelComparison": "ModelComparison", "Detectability": "Detectability", "UnavailableEvidence": "UnavailableEvidence", "CandidateEvidence": "CandidateEvidence"}
    problems = [p for ts, py in pairs.items() for p in T.compare("evidence.ts", ts, py, spec)]
    assert problems == []


# ---------- boundaries ----------

def test_the_module_runs_no_science_and_imports_no_pipeline():
    tree = ast.parse((Path(evidence_api.__file__)).read_text())
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not imported & {"hipparchus.compare", "hipparchus.discovery", "hipparchus.linking", "hipparchus.bayes_baseline", "hipparchus.injection",
                           "hipparchus.falsealarm", "hipparchus.archive", "hipparchus.jobs", "hipparchus.api_jobs", "numpy", "astropy", "scipy"}


def test_only_get_is_served_and_no_job_api_is_mounted(ev):
    c = ev[1]
    for method in ("post", "put", "delete", "patch"):
        assert getattr(c, method)(f"/api/evidence/candidates/{C1}").status_code == 405
        assert getattr(c, method)("/api/evidence").status_code == 405
    paths = set(_app().app.openapi()["paths"])
    assert not any("/jobs" in p for p in paths)
    from hipparchus import serve
    assert TestClient(serve.app).get("/api/jobs").status_code == 404


def test_the_real_application_serves_the_endpoints_from_the_real_artifacts():
    from hipparchus import serve
    c = TestClient(serve.app)
    assert c.get("/api/evidence").status_code == 200
    j = c.get(f"/api/evidence/candidates/{C1}").json()
    assert j["model_comparison"]["log_bf_vs_H0"]["H2"] == stored("bayes_baseline_benchmark.json")["demonstration"]["details"][C1]["result"]["log_bf_vs_H0"]["H2"]


# ---------- M1 completeness summary ----------

M1URL = "/api/evidence/m1/completeness"


def test_m1_summary_is_a_verbatim_derivation_of_the_stored_benchmark(ev):
    src = stored("injection_recovery.json")
    summ = stored("m1_completeness_summary.json")
    import hashlib
    assert summ["source"]["sha256"] == hashlib.sha256((REAL / "injection_recovery.json").read_bytes()).hexdigest()
    for kind, levels in src["per_level"].items():
        for lvl, row in levels.items():
            got = summ["completeness_by_label"][kind][lvl]
            assert got == {k: row[k] for k in got}, (kind, lvl)
    assert summ["completeness_by_matched_filter_snr"] == src["revision_2"]["completeness_vs_matched_filter_snr"]
    assert summ["limitations"] == src["limitations"]
    assert summ["settings"]["detection_nsigma"] == src["detection_nsigma"] and summ["settings"]["levels_expected_aperture_snr"] == src["levels_expected_aperture_snr"]
    assert summ["not_performance_on_real_unknown_sources"] is True and summ["scientific_status"] == "EXPERIMENTAL"


def test_m1_summary_script_reproduces_the_stored_file():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, str(Path(evidence_api.__file__).parents[1] / "scripts" / "summarize_m1_completeness.py"), "--check"], capture_output=True)
    assert r.returncode == 0, "m1_completeness_summary.json is not what the script derives from injection_recovery.json"


def test_m1_endpoint_equals_the_stored_numbers_exactly(ev):
    j = ev[1].get(M1URL).json()
    src = stored("injection_recovery.json")
    assert j["is_discovery"] is False and j["validated"] is False and j["synthetic_only"] is True and j["scientific_status"] == "EXPERIMENTAL"
    d = j["data"]
    assert d["not_performance_on_real_unknown_sources"] is True and d["detection_nsigma"] == src["detection_nsigma"]
    for c in (c for c in d["curves"] if c["axis"] == "label_expected_aperture_snr"):
        assert [r["level"] for r in c["rows"]] == [str(k) for k in src["per_level"][c["kind"]]]
        for r in c["rows"]:
            s = src["per_level"][c["kind"]][r["level"]]
            for mine, key in (("with_variance_map", "completeness_var"), ("without_variance_map", "completeness_novar")):
                assert (r[mine]["k"], r[mine]["n"], r[mine]["fraction"]) == (s[key]["k"], s[key]["n"], s[key]["fraction"])
                assert r[mine]["cp95_independent"] == s[key]["clopper_pearson95_assuming_independence"]
                assert r[mine]["bootstrap95_host_epochs"] == s[key]["bootstrap95_over_host_epochs"]
    bins = {c["kind"]: [r["level"] for r in c["rows"]] for c in d["curves"] if c["axis"] == "matched_filter_snr_bin"}
    assert bins == {k: list(v) for k, v in src["revision_2"]["completeness_vs_matched_filter_snr"].items()}
    assert d["limitations"] == src["limitations"]
    assert "NOT A VALID NULL" in d["controls_negated_image_label"]
    assert {p["check"] for p in j["provenance"]} == {"verified"}


def test_m1_endpoint_has_no_probability_vocabulary_nan_or_paths(ev):
    r = ev[1].get(M1URL)
    json.dumps(r.json(), allow_nan=False)
    keys = {k.lower() for _, k, _ in _walk(r.json())}
    assert not keys & {"probability", "posterior", "confidence", "p_value", "discovery_probability"}
    assert str(ev[0]) not in r.text and "/home/" not in r.text and "/tmp/" not in r.text


def test_m1_endpoint_fails_closed_on_missing_modified_and_stale_summary(ev):
    tmp, c = ev
    # modified summary: withheld, its values never served
    p = tmp / "m1_completeness_summary.json"
    original = p.read_text()
    p.write_text(original.replace('"fraction": 0.2,', '"fraction": 0.9,', 1))
    j = c.get(M1URL).json()
    assert j["data"] is None and "differs from the hash" in j["unavailable"]["reason"] and '"fraction": 0.9' not in json.dumps(j)
    # missing summary
    p.unlink()
    j = c.get(M1URL).json()
    assert j["data"] is None and "not present" in j["unavailable"]["reason"]
    # source benchmark modified: the summary is no longer backed by its source
    p.write_text(original)
    s = tmp / "injection_recovery.json"
    s.write_text(s.read_text() + " ")
    j = c.get(M1URL).json()
    assert j["data"] is None and "source benchmark" in j["unavailable"]["reason"]


def test_m1_endpoint_refuses_a_summary_derived_from_another_source_version(ev):
    import hashlib
    tmp, c = ev
    p = tmp / "m1_completeness_summary.json"
    d = json.loads(p.read_text())
    d["source"]["sha256"] = "0" * 64
    p.write_text(json.dumps(d, indent=1) + "\n")
    reg = json.loads((tmp / "evidence_registry.json").read_text())
    next(a for a in reg["artifacts"] if a["id"] == "m1.completeness_summary")["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    (tmp / "evidence_registry.json").write_text(json.dumps(reg))
    j = c.get(M1URL).json()
    assert j["data"] is None and "stale summary" in j["unavailable"]["reason"]


def test_m1_models_match_the_typescript_types():
    import test_api_contracts as T
    app = FastAPI()
    app.include_router(evidence_api.router)
    spec = app.openapi()
    names = ["Fraction", "CompletenessRow", "CompletenessCurve", "M1CompletenessData", "M1Completeness"]
    assert [p for n in names for p in T.compare("evidence.ts", n, n, spec)] == []


# ---------- reproduction bundles and reports (existing routes) ----------

# A test client for the full application, used by the reproduction tests.
def _repro():
    from hipparchus import serve
    return TestClient(serve.app)


def test_reproduction_list_links_resolve_under_the_api_prefix():
    c = _repro()
    cases = c.get("/api/reproduce").json()
    assert cases
    for x in cases:
        assert re.fullmatch(r"[a-z0-9_]{1,40}", x["case"])
        assert c.get(f"/api/reproduce/{x['case']}.zip").status_code == 200
        assert c.get(f"/api/report/{x['case']}.html").status_code == 200


@pytest.mark.parametrize("bad", ["..", "../etc/passwd", "..%2f..%2fetc%2fpasswd", "RW_AUR", "rw_aur%00", "nope", "%2e%2e"])
def test_reproduction_case_ids_are_validated(bad):
    c = _repro()
    for url in (f"/api/reproduce/{bad}.zip", f"/api/report/{bad}.html"):
        assert c.get(url).status_code in (404, 422), url


def test_reproduction_responses_expose_no_internal_path_or_protected_file():
    import io
    import zipfile
    c = _repro()
    for x in c.get("/api/reproduce").json():
        h = c.get(f"/api/report/{x['case']}.html")
        z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/reproduce/{x['case']}.zip").content))
        texts = [h.text] + [z.read(n).decode("utf8", "ignore") for n in z.namelist()]
        assert not any(re.search(r"/home/|/tmp/|evantampa", t) for t in texts), x["case"]
        assert not any("PROTECTED" in n or is_protected_name(n) for n in z.namelist() + texts), x["case"]
        assert all(n.startswith(x["case"] + "/") and ".." not in n for n in z.namelist())


def test_a_request_without_a_prebuilt_bundle_never_writes_into_the_tracked_bundles(tmp_path, monkeypatch):
    from hipparchus import api_repro, bundle
    tracked = tmp_path / "tracked"
    tracked.mkdir()
    monkeypatch.setattr(bundle, "BUNDLE_DIR", tracked)
    monkeypatch.setattr(api_repro, "_MEMO", {})
    case = next(iter(bundle.CASES))
    app = FastAPI()
    app.include_router(api_repro.router)
    r = TestClient(app).get(f"/reproduce/{case}.zip")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    assert list(tracked.iterdir()) == []


# ---------- exposure -> candidate relationships ----------

def _stored_roles():
    """obs_id -> {candidate_id: roles}, read independently from the stored candidate records."""
    out: dict = {}
    for rec in stored("discovery_candidates.json")["candidates"]:
        for i, m in enumerate(rec["measurements"]):
            for side in ("a", "b"):
                o = m.get(f"obs_{side}")
                if isinstance(o, str):
                    out.setdefault(o, {}).setdefault(rec["candidate_id"], []).append(f"measurement {i + 1}, epoch {side}")
    return out


def test_exposure_relations_equal_the_stored_measurement_exposures(ev):
    c = ev[1]
    roles = _stored_roles()
    shared = [o for o, d in roles.items() if len(d) > 1]
    assert shared, "the development field has at least one exposure named by both candidates"
    for obs in (shared[0], next(o for o, d in roles.items() if len(d) == 1)):
        j = c.get(f"/api/evidence/exposures/{obs}").json()
        got = {x["candidate_id"]: x["roles"] for x in j["candidates"]}
        assert got == roles[obs], obs
        assert j["is_discovery"] is False and j["validated"] is False and j["unavailable"] is None and j["in_development_field_manifest"] is True
        assert all(x["scientific_status"] == "INCONCLUSIVE" and isinstance(x["cutout_available"], bool) for x in j["candidates"])
        assert "Identifier match only" in j["basis"] and "No coordinate" in j["basis"]
        assert j["provenance"][0]["path"].endswith("discovery_candidates.json") and re.fullmatch(r"[0-9a-f]{64}", j["provenance"][0]["sha256"])


def test_an_exposure_of_another_field_has_no_relationship_and_says_why(ev):
    j = ev[1].get("/api/evidence/exposures/2025W36_1A_0233_2").json()
    assert j["candidates"] == [] and j["in_development_field_manifest"] is False
    assert j["unavailable"]["kind"] == "candidate_relationship" and "No verified relationship" in j["unavailable"]["reason"] and "Nothing is inferred from its position" in j["unavailable"]["reason"]


@pytest.mark.parametrize("bad", ["x", "2026W38_1A_0673_1x", "2026W38_1A_0673", "2026w38_1a_0673_1", "2026W38_1A_0673_1%00", "2026W38_1A_0673_1/x", "2026W38_1A_0673_1;ls", "ABCDEFGH"])
def test_exposure_identifiers_are_validated(ev, bad):
    assert ev[1].get(f"/api/evidence/exposures/{bad}").status_code in (404, 422)


def test_exposure_relations_leak_no_path_and_have_no_nan(ev):
    obs = next(iter(_stored_roles()))
    r = ev[1].get(f"/api/evidence/exposures/{obs}")
    json.dumps(r.json(), allow_nan=False)
    assert str(ev[0]) not in r.text and "/home/" not in r.text and "/tmp/" not in r.text


def test_exposure_relation_models_match_the_typescript_types():
    import test_api_contracts as T
    app = FastAPI()
    app.include_router(evidence_api.router)
    spec = app.openapi()
    pairs = {"FileProvenance": "Provenance", "ExposureCandidate": "ExposureCandidate", "ExposureRelations": "ExposureRelations"}
    assert [p for ts, py in pairs.items() for p in T.compare("evidence.ts", ts, py, spec)] == []

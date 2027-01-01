"""Offline tests of the gradio lab logic (gradio itself is not needed)."""

import sys as _sys
from pathlib import Path as _P

_sys.path.insert(0, str(_P(__file__).parent))
import json
import sys
from pathlib import Path

import pytest
from protected_helper import PA, PB, PC, PD, need_names

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "gradio_lab"))
import lab_helpers as L
from hipparchus import archive, cutouts
from hipparchus import candidates_api as ca


# Invented positions of invented stars, far from every preset. No test reads the real list: it is held back and absent from a clean clone.
SYNTHETIC = {"proposed_split": {"holdout": ["synthetic-1", "synthetic-2"], "fit": ["synthetic-3"]},
             "candidates": {"synthetic-1": {"ra": 11.0, "dec": -71.0}, "synthetic-2": {"ra": 359.95, "dec": 62.0}, "synthetic-3": {"ra": 200.0, "dec": -55.0}}}


@pytest.fixture(autouse=True)
def synthetic_protected_positions(monkeypatch, tmp_path_factory):
    path = tmp_path_factory.mktemp("survey") / "synthetic_positions.json"
    path.write_text(json.dumps(SYNTHETIC))
    monkeypatch.setattr(L, "SURVEY", path)
    return path


def test_without_the_list_of_protected_positions_every_position_is_refused(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "SURVEY", tmp_path / "missing.json")
    with pytest.raises(L.LabError, match="could not be read"):
        L.validate_position(76.956, 30.401)
    (tmp_path / "missing.json").write_text("{}")             # a file that is not the survey is refused too
    with pytest.raises(L.LabError, match="could not be read"):
        L.validate_position(76.956, 30.401)


# Sky position and detector of a named preset.
def _preset(pid="rw_aur"):
    ra, dec, det = L.preset_position(pid)
    return ra, dec, det


# True when the preset's listing and one cutout are already stored, so the test can run offline.
def _cached_ready(pid="rw_aur"):
    ra, dec, det = _preset(pid)
    try:
        m = L.load_manifest(ra, dec, False)
        o = [x for x in m["observations"] if x["detector"] == det][0]
        cutouts.fetch(o["access_url"], ra, dec, offline=True)
    except Exception:
        return False
    return True


needs_cache = pytest.mark.skipif(not _cached_ready(), reason="preset cutouts not cached")


# Make any network use fail the test.
@pytest.fixture
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(archive.httpx, "get", boom)
    monkeypatch.setattr(cutouts.httpx, "stream", boom)
    monkeypatch.setattr(L.api_explore, "_fetch", boom)


def test_network_needs_checkbox_and_env(monkeypatch):
    monkeypatch.delenv("HIPPARCHUS_LAB_ALLOW_NETWORK", raising=False)
    assert not L.network_allowed(True)
    monkeypatch.setenv("HIPPARCHUS_LAB_ALLOW_NETWORK", "1")
    assert L.network_allowed(True) and not L.network_allowed(False)


def test_clamps_and_position_validation():
    assert L.clamp_int(10**6, 1, L.MAX_ROWS, 5) == L.MAX_ROWS
    assert L.clamp_int("x", 1, 9, 5) == 5
    assert L.clamp_float(float("nan"), 0.0, 1.0, 0.5) == 0.5
    with pytest.raises(L.LabError):
        L.validate_position(400, 0)
    with pytest.raises(L.LabError):
        L.validate_position("a", 0)


@need_names
def test_protected_targets_refused():
    for name in (PA.upper(), PD, PC, PB + " holdout"):
        with pytest.raises(L.LabError):
            L.check_not_protected(name)
        with pytest.raises(L.LabError):
            L.resolve_name(name, False)


def test_unknown_name_offline_says_data_missing(no_network):
    with pytest.raises(L.MissingData):
        L.resolve_name("some unlisted star", False)


def test_missing_listing_is_reported_not_invented(no_network):
    r = L.explore_observations(12.3456, 45.6789, "all", 10, False)
    assert not r.ok and "DATA MISSING" in r.markdown and r.record is None


@needs_cache
def test_observations_offline_rows_capped_and_ids(no_network):
    ra, dec, _ = _preset()
    r = L.explore_observations(ra, dec, "all", 10**6, True)  # checkbox without the env var: still offline
    assert r.ok and len(r.rows) <= L.MAX_ROWS
    r = L.explore_observations(ra, dec, "all", 3, False)
    assert len(r.rows) == 3
    assert "spherex_" in r.markdown and "observation ids" in r.markdown
    assert r.record["data_release_ids"] and r.record["observation_ids"]


@needs_cache
def test_photometry_one_position_matches_production_code(no_network):
    import math

    from hipparchus import compare, quality
    ra, dec, det = _preset()
    m = L.load_manifest(ra, dec, False)
    o = [x for x in m["observations"] if x["detector"] == det][0]
    r = L.production_photometry(ra, dec, o["obs_id"], "wcs", cutouts.DEFAULT_SIZE_DEG, False, det)
    assert r.ok
    c = cutouts.fetch(o["access_url"], ra, dec, offline=True)
    ep = quality.load(c["path"], o["obs_id"], ra, dec, "wcs")
    ph = compare.photometry(ep.image, ep.variance, ep.bad, ep.x, ep.y)
    got = r.data["flux_mjy_per_sr_sum"]
    assert (math.isnan(ph["flux"]) and got is None) or got == pytest.approx(ph["flux"])
    assert "not a probability" in r.markdown and o["obs_id"] in r.markdown
    assert r.record["source_files"][-1]["sha256"] == c["sha256"]


@needs_cache
def test_photometry_unknown_obs_and_missing_cutout(no_network):
    ra, dec, _ = _preset()
    assert not L.production_photometry(ra, dec, "nope", "wcs", 0.05, False).ok
    m = L.load_manifest(ra, dec, False)
    first = m["observations"][0]
    r = L.production_photometry(ra, dec, first["obs_id"], "wcs", 0.09, False, first["detector"])  # size not cached
    assert not r.ok and "DATA MISSING" in r.markdown


@needs_cache
def test_spectral_inspection_flags_caveats_and_cleanup(no_network):
    from hipparchus import api
    ra, dec, det = _preset()
    r = L.spectral_inspection(ra, dec, det, 4, "wcs", 50, False)
    assert r.ok and 1 <= len(r.rows) <= 4
    assert "not a simultaneous spectrum" in r.markdown and "Wavelength:" in r.markdown
    assert all(row[9] for row in r.rows)  # every point has a quality statement
    assert r.record["observation_ids"] and r.record["data_release_ids"]
    assert api._RESULTS == {} or all(v.get("request") is not None for v in api._RESULTS.values())


@needs_cache
def test_known_objects_offline_is_not_a_negative_match(no_network):
    ra, dec, det = _preset()
    m = L.load_manifest(ra, dec, False)
    o = [x for x in m["observations"] if x["detector"] == det][0]
    r = L.known_object_diagnostics(ra, dec, None, o["obs_id"], 0.03, "wcs", False, det)
    assert r.ok and "NOT QUERIED" in r.markdown and "NO CATALOGUED BODY" not in r.markdown
    assert "does not show that nothing moving is there" in r.markdown
    assert len(r.rows) <= L.MAX_DETECTIONS_SHOWN


def test_known_objects_requires_a_time(no_network):
    ra, dec, _ = _preset()
    r = L.known_object_diagnostics(ra, dec, None, "", 0.03, "wcs", False)
    assert not r.ok


def test_negative_match_wording_with_mocked_service(monkeypatch, tmp_path):
    ra, dec, det = _preset()
    if not _cached_ready():
        pytest.skip("no cached listing")
    monkeypatch.setenv("HIPPARCHUS_LAB_ALLOW_NETWORK", "1")

    # Stand-in for the moving-object lookup that finds nothing.
    class Mod:
        @staticmethod
        def sb_ident(mjd, ra, dec, hw):
            return {"n_objects": 0, "objects": [], "url": "mock"}
    monkeypatch.setattr(L, "_load_reproduce_motion", lambda: Mod)
    monkeypatch.setattr(L, "load_manifest", lambda *a: json.loads(archive._manifest_path(ra, dec).read_text()) | {"archive_status": "cached"})
    r = L.known_object_diagnostics(ra, dec, 60919.4, "", 0.03, "wcs", True)
    assert r.ok and "NO CATALOGUED BODY LISTED" in r.markdown and "Scope of a negative match" in r.markdown


# Point the candidate evidence folder at a temporary file holding one development candidate.
@pytest.fixture
def evidence(tmp_path, monkeypatch):
    # One comparison measurement with the given significance.
    def meas(sig):
        return {"pair_kind": "comparison", "obs_a": "2025W01_1A_0001_1", "obs_b": "2025W02_1A_0002_1", "mjd_a": 1.0,
                "mjd_b": 2.0, "lambda_a_um": 1.1, "lambda_b_um": 1.1, "flux_a": 0.1, "flux_b": 2.0, "err_a": 0.1,
                "err_b": 0.2, "delta_flux": 1.9, "delta_flux_err": 0.2, "significance": sig, "group": "g"}
    rec = {"candidate_id": "hc-0123456789ab", "state": "NEW", "field": "f", "ra": 1.0, "dec": 2.0,
           "statistic": {"name": "nominal", "max_abs": 9.0}, "n_tests_in_run": 5, "measurements": [meas(9.0)],
           "limitations": ["lim"], "reliability": {"category": "INCONCLUSIVE", "reasons": ["r"],
                                                   "p_value_record": {"status": "NUMERICAL_ONLY"}}}
    (tmp_path / ca.CANDIDATES_FILE).write_text(json.dumps({"candidates": [rec]}))
    monkeypatch.setattr(ca, "EVIDENCE_DIR", tmp_path)
    return tmp_path


def test_candidates_wording_comes_from_candidates_api(evidence):
    lst = L.list_development_candidates()
    assert lst.ok and lst.rows[0][3] == "INCONCLUSIVE" and lst.rows[0][4] is False
    assert lst.rows[0][5] == ca.VALIDITY_NOT_CALIBRATED
    d = L.candidate_detail("hc-0123456789ab")
    assert d.ok and "INCONCLUSIVE" in d.markdown and ca.VALIDITY_NOT_CALIBRATED in d.markdown
    assert ca.NOTICE in d.markdown and "not a probability" in d.markdown
    assert d.record["observation_ids"] == ["2025W01_1A_0001_1", "2025W02_1A_0002_1"]
    assert d.record["source_files"][0]["sha256"]
    assert "p-value" not in json.dumps(d.rows).lower()


def test_candidate_errors_are_messages(evidence):
    assert not L.candidate_detail("../../etc/passwd").ok
    assert not L.candidate_detail("hc-ffffffffffff").ok


def test_candidates_real_evidence_if_present():
    try:
        r = L.list_development_candidates()
    except Exception as e:  # pragma: no cover
        pytest.fail(str(e))
    if r.ok:
        assert all(row[3] in ca.STATUSES and row[4] is False for row in r.rows)


def test_record_without_ids_is_refused():
    with pytest.raises(ValueError):
        L.make_record("x", {}, {}, {}, [], [], [])


def test_bundle_hashes_versions_timestamp_and_detects_change(evidence, tmp_path):
    d = L.candidate_detail("hc-0123456789ab")
    ledger = L.ledger_add([], d)
    path, msg = L.export_bundle(ledger, str(tmp_path / "out"))
    b = json.loads(Path(path).read_text())
    assert b["schema"] == L.SCHEMA and b["generated_at"].endswith("+00:00")
    assert b["software"]["hipparchus"] and b["software"]["numpy"] and "gradio" in b["software"]
    assert b["observation_ids"] and all(s["sha256"] for s in b["source_files"])
    assert all("abs_path" not in s for s in b["source_files"]) and str(Path.home()) not in Path(path).read_text()
    assert b["records"][0]["experimental"] is True
    assert L.export_bundle([], str(tmp_path / "x"))[0] is None
    (evidence / ca.CANDIDATES_FILE).write_text("{}")
    b2 = L.build_bundle(ledger)
    assert any(s.get("unchanged_since_use") is False for s in b2["source_files"])


def test_app_imports_lazily_and_compiles():
    import py_compile
    py_compile.compile(str(ROOT / "gradio_lab" / "app.py"), doraise=True)
    import app
    try:
        import gradio  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError, match="gradio is not installed"):
            app.build_app()
    else:
        assert app.build_app() is not None


def test_banner_texts():
    assert "EXPERIMENTAL" in L.EXPERIMENTAL_BANNER and "not endorsed by NASA" in L.NASA_NOTICE
    assert "hipparchus" in L.NASA_NOTICE and "HIPPARCHUS" not in L.NASA_NOTICE


def test_positions_of_the_held_out_stars_are_refused_not_only_their_names():
    """Reviewed gap: the name check alone let the same star be asked for by coordinates."""
    for name in SYNTHETIC["proposed_split"]["holdout"]:
        c = SYNTHETIC["candidates"][name]
        for dra in (0.0, 0.1):                                   # at the star and 0.1 degree away (inside the 0.15 degree radius)
            with pytest.raises(L.LabError, match="protected"):
                L.validate_position((c["ra"] + dra) % 360, c["dec"])
    assert L.validate_position(76.956, 30.401) == (76.956, 30.401)     # the rw_aur preset stays available
    c = SYNTHETIC["candidates"]["synthetic-3"]
    assert L.validate_position(c["ra"], c["dec"]) == (c["ra"], c["dec"])     # fit stars are not protected


@needs_cache
def test_an_observation_id_shared_by_several_detectors_is_refused_without_a_detector():
    """Regression for the full-suite failure: the lab silently measured the first detector with that id (D4 instead of D1)."""
    ra, dec, det = _preset()
    m = L.load_manifest(ra, dec, False)
    shared = [x["obs_id"] for x in m["observations"] if sum(y["obs_id"] == x["obs_id"] for y in m["observations"]) > 1]
    assert shared, "the cached listing should contain an id used by more than one detector"
    r = L.production_photometry(ra, dec, shared[0], "wcs", cutouts.DEFAULT_SIZE_DEG, False)
    assert not r.ok and "choose the detector" in r.markdown
    ok = L._find_obs(m, shared[0], det)
    assert ok["detector"] == det and L._detector_arg("auto") is None and L._detector_arg(det) == det

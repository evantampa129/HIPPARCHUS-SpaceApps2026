"""Stored evidence of Epsilon Indi B and R Draconis (hipparchus/target_evidence.py).

Two parts. (1) A SYNTHETIC evidence directory built in tmp_path (a ledger and six tiny generated FITS files, written with the helpers of
scripts/synthetic_cutouts.py): hash mismatch, missing file, per-exposure centres, the display-only policy for saturated epochs, the refusal of a pair
of a moving target, and 0 network attempts. (2) The REAL 23 retrieved cutouts, only when HIPPARCHUS_TARGET_EVIDENCE_DIR points to them (the skip reason says so).
The synthetic pixels are generated and prove the code paths only; they validate nothing about the sky."""

import hashlib
import json
import os
import socket
from pathlib import Path

import numpy as np
import pytest
from hipparchus import api_explore, compare, position, predicted_motion, quality
from hipparchus import target_evidence as te
from target_evidence_synth import build_dir

BACKEND = Path(__file__).resolve().parents[1]

# Folder with the operator-supplied real cutouts, if configured.
REAL = os.environ.get("HIPPARCHUS_TARGET_EVIDENCE_DIR", "")
# Marker that skips the tests of the real cutouts when they are not available.
real_dir = pytest.mark.skipif(not REAL or not (Path(REAL) / "retrieval_ledger.json").is_file(),
                              reason="HIPPARCHUS_TARGET_EVIDENCE_DIR is not set (or has no retrieval_ledger.json): the 23 real cutouts are operator-supplied, not in the repository")


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    # Any outbound connection fails the test; the evidence module must work from local files alone.
    attempts = []

    def refuse(*a, **k):
        attempts.append(a)
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.delenv(te.ENV_DIR, raising=False)
    monkeypatch.delenv("HIPPARCHUS_PUBLIC", raising=False)
    monkeypatch.delenv(te.ENV_ALLOW_PUBLIC, raising=False)
    te.reset_for_tests()
    yield attempts
    te.reset_for_tests()


# ---------------------------------------------------------------- the synthetic evidence directory

# A synthetic evidence directory, selected through the environment.
@pytest.fixture
def evdir(tmp_path, monkeypatch):
    d = build_dir(tmp_path / "evidence")
    monkeypatch.setenv(te.ENV_DIR, str(d))
    te.reset_for_tests()
    return d


# ---------------------------------------------------------------- default: nothing configured

def test_unset_directory_changes_nothing_and_says_why(monkeypatch):
    from hipparchus import archive
    monkeypatch.setattr(archive, "OFFLINE", False)
    assert te.presets() == []
    s = te.status()
    assert s["directory_configured"] is False and s["reason"] == "No stored cutouts of this target are available on this server." and "HIPPARCHUS_" not in s["reason"]
    assert {t["available"] for t in s["targets"].values()} == {False}
    with pytest.raises(te.Unavailable, match="No stored cutouts of this target are available"):
        te.get_analysis("eps_indi_b")
    assert te.stored_listing(*te.preset_position("eps_indi_b")) is None and te.match_position(*te.preset_position("r_dra")) is None
    lv = te.support_levels("eps_indi_b")
    assert lv["OBSERVATIONS_AVAILABLE"]["value"] is False and lv["TEMPORAL_VIEW_VERIFIED"]["value"] is False and lv["SEARCH_SUPPORTED"]["value"] is True


def test_the_catalogue_is_consistent_with_the_position_code():
    for tid, c in te.catalog().items():
        ra, dec = position.propagate(c["ra_j2000"], c["dec_j2000"], c["pmra_masyr"], c["pmdec_masyr"], position.SIMBAD_EPOCH)
        assert position.separation_arcsec(ra, dec, c["preset_ra"], c["preset_dec"]) < 0.1, tid        # the stored listings were queried at this position
        assert position.stored_target({"id": tid})["pm_ra"] == c["pmra_masyr"]                          # position.py reads the same record
        assert te.motion_record(tid)["pm_dec"] == c["pmdec_masyr"] and len(c["source_sha256"]) == 64
    frozen = json.loads((BACKEND.parent / "submission" / "evidence" / "catalog_match.json").read_text())["targets"]
    assert not set(te.catalog()) & set(frozen), "the frozen file is never the source of these two targets"
    assert te.catalog()["eps_indi_b"]["pmra_masyr"] == 3981.977 and te.catalog()["r_dra"]["pmdec_masyr"] == 6.149


# ---------------------------------------------------------------- verification

def test_a_verified_directory_makes_both_targets_available_and_lists_presets(evdir):
    assert [p["id"] for p in te.presets()] == ["eps_indi_b", "r_dra"]
    p = te.presets()[0]
    assert (p["ra"], p["dec"]) == te.preset_position("eps_indi_b") and p["detector"] == "all" and p["evidence"]["n_cutouts"] == 4
    st = te.status()
    assert st["targets"]["eps_indi_b"] == {"name": "Epsilon Indi B", "available": True, "reason": None, "n_files": 4, "verified_sha256": True}
    assert str(evdir) not in json.dumps(st), "the operator's path is never reported"
    assert te.match_position(*te.preset_position("r_dra")) == "r_dra" and te.match_position(331.04414659, -56.7828442) is None   # the J2000 position is 122 arcsec away


def test_a_changed_file_fails_its_sha256_and_that_target_is_not_shown(evdir):
    victim = evdir / "cutouts" / "synthetic01.fits"
    raw = bytearray(victim.read_bytes())
    raw[-10] ^= 0xFF                                           # one flipped byte, same size
    victim.write_bytes(bytes(raw))
    te.reset_for_tests()
    st = te.status()["targets"]
    assert st["eps_indi_b"]["available"] is False and "synthetic01.fits" in st["eps_indi_b"]["reason"] and "SHA-256" in st["eps_indi_b"]["reason"]
    assert "is not shown" in st["eps_indi_b"]["reason"]
    assert st["r_dra"]["available"] is True, "the other target is verified on its own files"
    with pytest.raises(te.Unavailable, match="synthetic01.fits"):
        te.get_analysis("eps_indi_b")
    assert [p["id"] for p in te.presets()] == ["r_dra"]
    assert te.support_levels("eps_indi_b")["OBSERVATIONS_AVAILABLE"]["value"] is False


def test_a_change_after_the_first_verification_is_noticed_without_a_reset(evdir):
    assert te.verify("r_dra")["available"] is True
    f = evdir / "cutouts" / "synthetic04.fits"
    raw = bytearray(f.read_bytes()); raw[-5] ^= 0x01
    f.write_bytes(bytes(raw))                                  # a new mtime: the cache signature changes
    assert te.verify("r_dra")["available"] is False


def test_a_missing_file_makes_the_target_unavailable_and_nothing_partial_is_built(evdir):
    (evdir / "cutouts" / "synthetic02.fits").unlink()
    te.reset_for_tests()
    r = te.status()["targets"]["eps_indi_b"]
    assert r["available"] is False and "synthetic02.fits is listed in the ledger but missing" in r["reason"] and "no partial series" in r["reason"]
    with pytest.raises(te.Unavailable):
        te.get_analysis("eps_indi_b")


def test_a_wrong_size_a_missing_ledger_and_a_corrupt_ledger_are_refused(evdir):
    (evdir / "cutouts" / "synthetic03.fits").write_bytes(b"short")
    te.reset_for_tests()
    assert "5 bytes, the ledger says" in te.status()["targets"]["eps_indi_b"]["reason"]
    (evdir / "retrieval_ledger.json").write_text("{not json")
    te.reset_for_tests()
    assert "not a valid ledger" in te.status()["targets"]["r_dra"]["reason"]
    (evdir / "retrieval_ledger.json").unlink()
    te.reset_for_tests()
    assert "no retrieval_ledger.json" in te.status()["targets"]["r_dra"]["reason"]


def test_a_ledger_cannot_point_outside_the_cutouts_directory(evdir):
    led = json.loads((evdir / "retrieval_ledger.json").read_text())
    led["files"][0]["file"] = "../retrieval_ledger.json"
    (evdir / "retrieval_ledger.json").write_text(json.dumps(led))
    te.reset_for_tests()
    assert "not a valid ledger" in te.status()["targets"]["eps_indi_b"]["reason"]


def test_a_directory_that_does_not_exist_is_reported(monkeypatch, tmp_path):
    monkeypatch.setenv(te.ENV_DIR, str(tmp_path / "nope"))
    assert "does not exist" in te.status()["reason"] and te.presets() == []


def test_public_mode_ignores_the_directory_unless_the_operator_accepts_it(evdir, monkeypatch):
    monkeypatch.setenv("HIPPARCHUS_PUBLIC", "1")
    te.reset_for_tests()
    s = te.status()
    assert s["directory_configured"] is False and "redistribution terms of these cutouts are unverified" in s["reason"] and "HIPPARCHUS_" not in s["reason"] and te.presets() == []
    monkeypatch.setenv(te.ENV_ALLOW_PUBLIC, "1")
    te.reset_for_tests()
    assert te.status()["directory_configured"] is True and len(te.presets()) == 2


# ---------------------------------------------------------------- the analysis

def test_the_analysis_has_the_structure_the_pipeline_makes_and_unique_epoch_ids(evdir):
    r = te.get_analysis("eps_indi_b")
    assert r["n_epochs"] == 4 and r["n_usable"] == 3 and r["archive_status"] == "cached" and r["failed_downloads"] == []
    assert all(isinstance(e, quality.Epoch) for e in r["_epochs"])
    ids = [e["obs_id"] for e in r["epochs"]]
    assert len(set(ids)) == 4 and all("-D" in i for i in ids)
    assert [e["mjd"] for e in r["epochs"]] == sorted(e["mjd"] for e in r["epochs"])
    for e in r["epochs"]:
        assert set(("obs_id", "mjd", "date_obs", "wavelength_um", "bandwidth_um", "usable", "issues", "provenance", "wavelength_source")) <= set(e)
        assert e["provenance"]["cutout"]["sha256"] and e["provenance"]["obs"]["doi"] == "10.26131/IRSA678"
    assert (r["ra"], r["dec"]) == pytest.approx(position.propagate(*[te.catalog()["eps_indi_b"][k] for k in ("ra_j2000", "dec_j2000", "pmra_masyr", "pmdec_masyr")], 2000.0, 2026.0))
    assert r["analysis_id"] == te.analysis_id("eps_indi_b", te.verify("eps_indi_b")["ledger_sha256"], quality.DEFAULT_WAVELENGTH_SOURCE)
    assert te.get_analysis("eps_indi_b") is r, "built once"
    assert te.lookup(r["analysis_id"]) is r and te.lookup("0123456789abcdef") is None and te.lookup("nope") is None


def test_every_epoch_keeps_its_own_target_pixel_the_position_of_its_own_date(evdir):
    r = te.get_analysis("eps_indi_b")
    rec = te.motion_record("eps_indi_b")
    ra26, dec26 = r["ra"], r["dec"]
    far = 0
    for ep in r["_epochs"]:
        ra, dec = predicted_motion.predict(rec, ep.mjd)
        px, py = ep.wcs.world_to_pixel_values(ra, dec)
        assert (ep.x, ep.y) == pytest.approx((float(px), float(py)), abs=0.05), "the target pixel is the per-exposure position (the cutout is centred on it)"
        if ep.usable:
            yy, xx = np.unravel_index(np.nanargmax(np.where(ep.bad, np.nan, ep.image)), ep.image.shape)
            assert np.hypot(xx - ep.x, yy - ep.y) < 1.0, "the synthetic star is where the epoch says the target is"
        # ONE position for all epochs (the 2026.0 one) would be off at the dates far from 2026.0
        sx, sy = ep.wcs.world_to_pixel_values(ra26, dec26)
        far = max(far, float(np.hypot(sx - ep.x, sy - ep.y)))
    assert far > 0.5, "a single 2026.0 position cannot serve every exposure of this target (it moves ~1 pixel in 533 days: each end of the series is ~0.55 px from the 2026.0 position)"
    assert r["target_evidence"]["max_centre_vs_prediction_arcsec"] < 1e-3
    assert "moved linearly to 2026" in r["target_evidence"]["position"]["note"] and "own exposure" in r["target_evidence"]["position"]["note"]


def test_the_quality_rules_are_the_repositorys_and_a_saturated_epoch_is_displayed_not_measured(evdir):
    r = te.get_analysis("eps_indi_b")
    by = {e["detector"]: e for e in r["epochs"] if e["mjd"] == 60791.0}
    sat = by["SPHEREx-D2"]
    assert sat["usable"] is False and any(i["code"] == "flagged_pixels" and i["severity"] == "reject" for i in sat["issues"])
    assert [f["name"] for f in sat["flags"]] == ["OVERFLOW"] and "saturation" in sat["flags"][0]["meaning"] and sat["flags"][0]["pipeline_definition"] == "synthetic flag plane OVERFLOW"   # the file's own MSKD line
    assert sat["centroid_vs_prediction"] is None, "no centroid and no measurement of a rejected epoch"
    assert r["target_evidence"]["display_only"] is False and r["target_evidence"]["n_flagged"] == 1
    assert "OVERFLOW" in r["target_evidence"]["flag_glossary"] and r["target_evidence"]["policy"]["disabled"] == []


def test_a_series_with_no_usable_epoch_is_display_only_with_every_measurement_panel_disabled(evdir, monkeypatch):
    r = te.get_analysis("r_dra")
    assert r["n_epochs"] == 2 and r["n_usable"] == 0
    b = r["target_evidence"]
    assert b["display_only"] is True and r["_display_only_reason"] and "nothing valid to measure" in r["_display_only_reason"]
    assert [d["feature"] for d in b["policy"]["disabled"]] == ["photometry", "pair_comparison", "spectrum_points", "combine_images", "coadd_spectrum"]
    assert all(not e["usable"] and e["flags"] for e in r["epochs"]) and r["comparisons"] == [] and r["null_tests"] == []
    assert b["identification"] is None and any("Not measured" in n for n in b["notes"])
    assert r["_limits"][0] < r["_limits"][1], "a display scale exists although no epoch is usable"
    # The spectrum route never photometers a display-only analysis (it would only discard the number).
    def boom(*a, **k):
        raise AssertionError("photometry was computed for a display-only analysis")
    monkeypatch.setattr(compare, "photometry", boom)
    monkeypatch.setattr(compare, "photometry_v2", boom)
    from hipparchus import api
    monkeypatch.setattr(api, "_get", lambda aid: r)
    sp = api_explore.spectrum(r["analysis_id"])
    assert sp["measurement_disabled"] == r["_display_only_reason"] and all(p["flux"] is None and p["flux_mjy"] is None and not p["measured"] for p in sp["points"])


def test_a_moving_target_refuses_every_pair_except_a_same_visit_null_test(evdir):
    r = te.get_analysis("eps_indi_b")
    ids = {(round(e["mjd"], 1), e["detector"]): e["obs_id"] for e in r["epochs"]}
    a, b, c = ids[(60790.0, "SPHEREx-D1")], ids[(60790.2, "SPHEREx-D1")], ids[(61323.0, "SPHEREx-D1")]
    assert r["comparisons"] == [] and [(x["a"], x["b"]) for x in r["null_tests"]] == [(a, b)], "0.2 day apart: a same-visit null test, measured by compare.compare"
    # (a,c), (b,c) are compatible by the wavelength rule but would be aligned at one fixed position: refused for the moving target, with the plain reason
    assert r["refused_pairs"]["target_moved"] == 2
    p = r["target_evidence"]["pairs"]
    assert p["n_compatible_by_wavelength_rule"] == 3 and p["n_measured"] == 1 and "refused (target_moved)" in p["rule"] and "max_motion_px_for_a_pair" not in p
    assert not hasattr(te, "MAX_PAIR_MOTION_PX"), "no invented motion threshold"
    assert te.get_analysis("r_dra")["target_evidence"]["pairs"]["rule"].startswith("A target with a stored proper motion"), "R Draconis also has a stored (small) proper motion: same conservative rule"


def test_an_unreadable_file_is_listed_not_hidden(evdir):
    # A file that passes its hash but is not a SPHEREx cutout: it is listed in failed_downloads, the others are still built.
    led = json.loads((evdir / "retrieval_ledger.json").read_text())
    bad = next(f for f in led["files"] if f["file"] == "synthetic01.fits")
    (evdir / "cutouts" / "synthetic01.fits").write_bytes(b"not a fits file")
    bad["sha256"] = hashlib.sha256(b"not a fits file").hexdigest(); bad["bytes"] = len(b"not a fits file")
    (evdir / "retrieval_ledger.json").write_text(json.dumps(led))
    te.reset_for_tests()
    r = te.get_analysis("eps_indi_b")
    assert r["n_epochs"] == 3 and len(r["failed_downloads"]) == 1 and r["failed_downloads"][0]["obs"]["file"] == "synthetic01.fits"


def test_no_outbound_connection_is_attempted(evdir, fresh):
    te.status(); te.presets(); te.get_analysis("eps_indi_b"); te.get_analysis("r_dra"); te.support_levels("r_dra")
    assert fresh == [], "the stored-only mode made 0 network attempts"


def test_the_browser_levels_are_true_only_for_the_ledger_the_browser_suite_saw(evdir):
    e, d = te.support_levels("eps_indi_b"), te.support_levels("r_dra")
    assert tuple(e) == te.LEVELS == tuple(d)
    # a synthetic (or any other) directory was never seen in a browser: the two view levels are NOT claimed for it
    for lv in (e, d):
        assert lv["TEMPORAL_VIEW_VERIFIED"]["value"] is False and "different ledger" in lv["TEMPORAL_VIEW_VERIFIED"]["evidence"]
        assert lv["OBSERVATIONS_AVAILABLE"]["value"] is True and lv["SCIENTIFIC_MEASUREMENT_VALIDATED"]["value"] is False
    assert te.verify("eps_indi_b")["ledger_sha256"] != te.BROWSER_TESTED_LEDGER_SHA256
    assert all(v["evidence"] for v in list(e.values()) + list(d.values()))


@pytest.mark.parametrize("offline,expected", [(True, False), (False, True)])
def test_search_supported_is_claimed_only_when_a_stored_listing_is_served_or_the_server_is_live(monkeypatch, offline, expected):
    from hipparchus import archive
    monkeypatch.setattr(archive, "OFFLINE", offline)
    lv = te.support_levels("eps_indi_b")["SEARCH_SUPPORTED"]       # no evidence directory configured (the fixture unsets it)
    assert lv["value"] is expected
    if offline:
        assert "stored-only/offline mode" in lv["evidence"] and "no verified stored listing" in lv["evidence"] and "works in stored-only mode" not in lv["evidence"]
    else:
        assert "live" in lv["evidence"]


def test_search_supported_with_a_synthetic_directory_has_no_stored_listing_so_stored_only_says_no(evdir, monkeypatch):
    from hipparchus import archive
    monkeypatch.setattr(archive, "OFFLINE", True)
    assert te.stored_listing(*te.preset_position("eps_indi_b")) is None          # the synthetic directory has no MANIFEST.sha256 and no listing
    assert te.support_levels("eps_indi_b")["SEARCH_SUPPORTED"]["value"] is False


# ---------------------------------------------------------------- a misconfigured directory never breaks anything else

# Read the retrieval ledger of an evidence directory.
def _ledger(d):
    return json.loads((d / "retrieval_ledger.json").read_text())


# Write a modified ledger back and reset the evidence module.
def _write_ledger(d, led):
    (d / "retrieval_ledger.json").write_text(json.dumps(led))
    te.reset_for_tests()


@pytest.mark.parametrize("field,value", [("bytes", "3965760"), ("bytes", -1), ("bytes", True), ("mjd_mid", "60790"), ("mjd_mid", None), ("sha256", "XYZ"), ("sha256", 12),
                                         ("file", "a/b.fits"), ("file", 5), ("detector", "D1"), ("center_ra", float("nan")), ("obs_id", ["x"]), ("target", None)])
def test_a_ledger_with_a_wrong_type_or_form_is_refused_without_an_exception(evdir, field, value):
    led = _ledger(evdir)
    led["files"][0][field] = value
    (evdir / "retrieval_ledger.json").write_text(json.dumps(led, allow_nan=True))
    te.reset_for_tests()
    st = te.status()                                    # never raises
    assert all(t["available"] is False and "not a valid ledger" in t["reason"] for t in st["targets"].values())
    assert str(evdir) not in json.dumps(st)
    assert te.presets() == [] and te.lookup("0123456789abcdef") is None


def test_a_ledger_that_is_not_a_json_object_or_has_a_bad_list_or_is_huge_is_refused(evdir):
    for body in ("[]", "null", '{"files": 3}', '{"files": [1]}', '{"files": {}}'):
        (evdir / "retrieval_ledger.json").write_text(body)
        te.reset_for_tests()
        assert "not a valid ledger" in te.status()["targets"]["eps_indi_b"]["reason"], body
    (evdir / "retrieval_ledger.json").write_bytes(b" " * (te.MAX_LEDGER_BYTES + 1))
    te.reset_for_tests()
    assert "larger than" in te.status()["targets"]["eps_indi_b"]["reason"]


def test_a_ledger_with_more_than_the_allowed_number_of_files_or_a_duplicate_exposure_is_refused(evdir):
    led = _ledger(evdir)
    big = {"files": [dict(led["files"][0], obs_id=f"x{i}", file=f"x{i}.fits") for i in range(te.MAX_FILES + 1)]}
    _write_ledger(evdir, big)
    assert "longer than" in te.status()["targets"]["eps_indi_b"]["reason"]
    dup = _ledger(evdir)
    dup = {"files": [led["files"][0], dict(led["files"][0], file="other.fits")]}
    _write_ledger(evdir, dup)
    assert "listed twice" in te.status()["targets"]["eps_indi_b"]["reason"]


def test_an_unreadable_file_makes_the_target_unavailable_with_a_path_free_reason(evdir):
    victim = evdir / "cutouts" / "synthetic02.fits"
    victim.chmod(0)
    try:
        if os.access(victim, os.R_OK):
            pytest.skip("the file is readable although its mode is 000 (running as root): this check needs an unprivileged user")
        te.reset_for_tests()
        r = te.status()["targets"]["eps_indi_b"]
        assert r["available"] is False and "synthetic02.fits cannot be read" in r["reason"] and str(evdir) not in r["reason"]
        with pytest.raises(te.Unavailable):
            te.get_analysis("eps_indi_b")
        assert te.lookup("0123456789abcdef") is None
    finally:
        victim.chmod(0o644)


def test_a_symbolic_link_in_place_of_a_cutout_is_refused(evdir, tmp_path):
    real = tmp_path / "elsewhere.fits"
    target = evdir / "cutouts" / "synthetic01.fits"
    real.write_bytes(target.read_bytes())
    target.unlink()
    target.symlink_to(real)
    te.reset_for_tests()
    assert "symbolic link" in te.status()["targets"]["eps_indi_b"]["reason"]


def test_a_file_that_changes_between_verification_and_the_build_refuses_the_whole_target(evdir):
    v = te.verify("eps_indi_b")
    assert v["available"]
    f = evdir / "cutouts" / "synthetic00.fits"
    raw = bytearray(f.read_bytes()); raw[-7] ^= 0xFF
    f.write_bytes(bytes(raw))
    with pytest.raises(te.Unavailable, match="changed after it was verified"):
        te._build("eps_indi_b", v, quality.DEFAULT_WAVELENGTH_SOURCE)        # the stale verification result is what a race would leave us with


def test_lookup_turns_an_unavailable_target_into_none_not_an_exception(evdir, monkeypatch):
    aid = te.get_analysis("r_dra")["analysis_id"]
    assert te.lookup(aid) is not None
    monkeypatch.setattr(te, "get_analysis", lambda *a, **k: (_ for _ in ()).throw(te.Unavailable("gone")))
    assert te.lookup(aid) is None


def test_a_build_with_a_failed_file_is_listed_but_never_cached_and_names_no_path(evdir):
    led = _ledger(evdir)
    bad = next(f for f in led["files"] if f["file"] == "synthetic01.fits")
    body = b"not a fits file at all"
    (evdir / "cutouts" / "synthetic01.fits").write_bytes(body)
    bad["sha256"] = hashlib.sha256(body).hexdigest(); bad["bytes"] = len(body)
    _write_ledger(evdir, led)
    r = te.get_analysis("eps_indi_b")
    assert r["failed_downloads"] and r["target_evidence"]["all_files_sha256_verified"] is True
    assert str(evdir) not in json.dumps(r["failed_downloads"])
    assert te.get_analysis("eps_indi_b") is not r, "a build with a failure is not kept"
    assert te.get_analysis("r_dra") is te.get_analysis("r_dra"), "a clean build is kept"


# ---------------------------------------------------------------- display and compatibility facts

def test_the_notes_and_reasons_are_derived_from_the_loaded_flags_not_written_in_advance(evdir):
    r = te.get_analysis("r_dra")
    b = r["target_evidence"]
    assert "OVERFLOW" in r["_display_only_reason"] and "flagged pixels" in r["_display_only_reason"]
    assert any(n.startswith("In all 2 stored epochs") and "flag planes present in every epoch: OVERFLOW" in n for n in b["notes"])
    assert not any("saturates the detector" in n for n in b["notes"])
    e = te.get_analysis("eps_indi_b")["target_evidence"]
    assert any("mix exposures on six detectors" in n and "mostly wavelength, not time" in n for n in e["notes"])


def test_a_combination_with_an_unknown_wavelength_has_no_span_whatever_the_order(evdir):
    import dataclasses

    from hipparchus import api_combine
    r = te.get_analysis("eps_indi_b")
    ok = [e for e in r["_epochs"] if e.usable][:2]
    nan = dataclasses.replace(ok[0], obs_id="nan-epoch", wavelength_um=float("nan"), bandwidth_um=float("nan"))
    for order in ([nan, ok[1]], [ok[1], nan], [ok[0], nan, ok[1]]):
        facts, warnings = api_combine._compat(order)
        assert facts.wavelength_span_um is None and facts.half_channel_limit_um is None and facts.passes_measurement_rule is False and facts.mixes_wavelengths is True
        assert any("unknown for nan-epoch" in w for w in warnings)
        assert all(p.dlambda_um is None for p in facts.pairs if "nan-epoch" in (p.a, p.b))
        json.dumps(facts.model_dump(), allow_nan=False)          # valid JSON: no NaN reaches the page
    facts, _ = api_combine._compat(ok)
    assert facts.wavelength_span_um is not None and facts.half_channel_limit_um > 0


# ---------------------------------------------------------------- the real 23 files

@real_dir
def test_real_every_file_matches_the_ledger_sha256_independently_of_our_verifier():
    led = json.loads((Path(REAL) / "retrieval_ledger.json").read_text())
    assert len(led["files"]) == 23 and sum(f["target"] == "epsilon_indi_B" for f in led["files"]) == 12 and sum(f["target"] == "r_draconis" for f in led["files"]) == 11
    for f in led["files"]:
        data = (Path(REAL) / "cutouts" / f["file"]).read_bytes()
        assert len(data) == f["bytes"] and hashlib.sha256(data).hexdigest() == f["sha256"], f["file"]
    manifest = dict(reversed(line.split(None, 1)) for line in (Path(REAL) / "MANIFEST.sha256").read_text().splitlines() if line.strip())
    assert all(manifest[f"cutouts/{f['file']}"].strip() == f["sha256"] for f in led["files"]), "MANIFEST.sha256 agrees with the ledger"
    os.environ[te.ENV_DIR] = REAL
    te.reset_for_tests()
    try:
        assert all(te.verify(t)["available"] for t in te.target_ids())
    finally:
        del os.environ[te.ENV_DIR]


# Point the evidence module at the real cutouts.
@pytest.fixture
def real(monkeypatch):
    monkeypatch.setenv(te.ENV_DIR, REAL)
    te.reset_for_tests()
    return te


@real_dir
def test_real_epsilon_indi_b_has_8_usable_epochs_at_the_8_wavelengths(real):
    r = real.get_analysis("eps_indi_b")
    assert (r["n_epochs"], r["n_usable"]) == (12, 8)
    lam = sorted(round(e["wavelength_um"], 3) for e in r["epochs"] if e["usable"])
    assert lam == [1.352, 1.562, 1.641, 1.933, 2.419, 4.122, 4.341, 4.427]
    flagged = [(e["detector"], None if not np.isfinite(e["wavelength_um"]) else round(e["wavelength_um"], 2)) for e in r["epochs"] if not e["usable"]]
    assert sorted(flagged, key=str) == sorted([("SPHEREx-D1", 0.75), ("SPHEREx-D1", 0.74), ("SPHEREx-D4", None), ("SPHEREx-D6", 4.66)], key=str)
    assert r["refused_pairs"].get("flagged_pixels") and r["comparisons"] == [] and r["target_evidence"]["pairs"]["n_same_detector"] == 6
    assert r["target_evidence"]["pairs"]["n_compatible_by_wavelength_rule"] == 0, "0 of 6 same-detector pairs are compatible, as the coordinator's report says"
    assert r["target_evidence"]["display_only"] is False
    assert max(e["centre_vs_prediction_arcsec"] for e in r["epochs"]) < 0.1


@real_dir
def test_real_epsilon_indi_b_identification_is_positional_agreement_and_never_confirmed(real):
    r = real.get_analysis("eps_indi_b")
    i = r["target_evidence"]["identification"]
    assert i["n_usable_epochs"] == 8 and i["n_centroids"] == 8 and 0.0 <= i["offset_px_min"] and i["offset_px_max"] < 0.25
    assert 6.8 < i["predicted_shift_arcsec"] < 6.9 and 1.0 < i["static_source_offset_px"] < 1.2 and 530 < i["baseline_days"] < 535
    text = json.dumps(r["target_evidence"]).lower()
    assert "confirmed" not in text and "does not prove" in i["statement"] and "consistent with" in i["statement"]
    assert any("Ba/Bb" in x and "6.15" in x for x in i["limits"]) and any("6.7 arcmin" in x for x in i["limits"]) and any("not a simultaneous spectrum" in x for x in i["limits"])
    # the overlay of the stored proper motion: 6.84 arcsec between the first and the last exposure, a track across ~1 pixel
    m = predicted_motion.overlay(r["_epochs"], r["_epochs"][0], r["_motion_records"])
    assert [o["id"] for o in m["objects"]] == ["eps_indi_b"] and m["objects"][0]["shift_first_to_last"]["total_arcsec"] == pytest.approx(6.84, abs=0.02)
    print("REAL eps_indi_b centroid offsets (px): %.3f to %.3f" % (i["offset_px_min"], i["offset_px_max"]))


@real_dir
def test_real_r_draconis_is_all_saturated_and_display_only(real):
    r = real.get_analysis("r_dra")
    assert (r["n_epochs"], r["n_usable"]) == (11, 0) and r["target_evidence"]["display_only"] is True and r["comparisons"] == []
    for e in r["epochs"]:
        names = {f["name"] for f in e["flags"]}
        assert {"OVERFLOW", "SUR_ERROR", "BLOOM"} <= names, e["obs_id"]
        assert {i["code"] for i in e["issues"] if i["severity"] == "reject"} >= {"flagged_pixels", "nan_pixels", "bad_variance"}
        assert all(f["pipeline_definition"] for f in e["flags"]), "the file's own flag definition is carried next to ours"
    assert [d["feature"] for d in r["target_evidence"]["policy"]["disabled"]][0] == "photometry"
    print("REAL r_dra wavelengths:", sorted(round(e["wavelength_um"], 3) for e in r["epochs"]))


@real_dir
def test_real_stored_listings_are_the_coordinators_and_verified(real):
    for tid, rows, exposures in (("eps_indi_b", 495, 258), ("r_dra", 539, 273)):
        sl = real.stored_listing(*real.preset_position(tid))
        assert sl and len(sl["observations"]) == rows and sl["target_evidence"]["n_exposures"] == exposures and sl["archive_status"] == "cached"
    (Path(REAL) / "x").exists()
    lv = real.support_levels("eps_indi_b")
    assert lv["OBSERVATIONS_AVAILABLE"]["value"] is True and "258 exposures" in lv["OBSERVATIONS_AVAILABLE"]["evidence"]


@real_dir
def test_real_the_catalogue_agrees_with_the_stored_sesame_answers(real):
    for tid, c in real.catalog().items():
        parsed = api_explore.parse_sesame((Path(REAL) / c["source_file"]).read_text())
        assert hashlib.sha256((Path(REAL) / c["source_file"]).read_bytes()).hexdigest() == c["source_sha256"]
        assert parsed["ra_j2000"] == pytest.approx(c["ra_j2000"]) and parsed["dec_j2000"] == pytest.approx(c["dec_j2000"])
        assert parsed["pm_ra_masyr"] == pytest.approx(c["pmra_masyr"]) and parsed["pm_dec_masyr"] == pytest.approx(c["pmdec_masyr"])


@real_dir
def test_real_series_make_no_network_attempt(real, fresh):
    real.get_analysis("eps_indi_b"); real.get_analysis("r_dra"); real.stored_listing(*real.preset_position("r_dra"))
    assert fresh == []


@real_dir
def test_real_the_browser_levels_are_true_for_the_ledger_the_browser_suite_exercised(real):
    assert real.verify("eps_indi_b")["ledger_sha256"] == real.BROWSER_TESTED_LEDGER_SHA256 == real.verify("r_dra")["ledger_sha256"]
    e, d = real.support_levels("eps_indi_b"), real.support_levels("r_dra")
    assert [e[k]["value"] for k in real.LEVELS] == [True, True, True, True, False]
    assert [d[k]["value"] for k in real.LEVELS] == [True, True, True, False, False]
    from hipparchus import archive
    assert "stored listing" in e["SEARCH_SUPPORTED"]["evidence"] or archive.OFFLINE is False

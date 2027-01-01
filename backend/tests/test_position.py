"""Proper-motion propagation, off-cutout warnings and the official-target panel. Offline: stored evidence only; no network (a socket guard proves it)."""

import json
import math
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus import api, api_explore, archive, coords, cutouts, position
from hipparchus.position import (
    PositionError,
    check_position,
    propagate,
    separation_arcsec,
)

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "submission" / "evidence"
PRESETS = {t["id"]: t for t in api.TARGETS}
STORED = json.loads((EVIDENCE / "catalog_match.json").read_text())["targets"]


# Run without the operator's evidence folder so the tests describe the default server.
@pytest.fixture(autouse=True)
def no_evidence_dir(monkeypatch):
    # These tests describe the default server: they must pass whether or not the operator exported HIPPARCHUS_TARGET_EVIDENCE_DIR.
    monkeypatch.delenv("HIPPARCHUS_TARGET_EVIDENCE_DIR", raising=False)
    from hipparchus import target_evidence
    target_evidence.reset_for_tests()


# Fail the test if anything tries to open a network connection.
@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    # These endpoints must never need the network: any socket connection fails the test.
    def refuse(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


# Test client for the API app.
@pytest.fixture
def client():
    return TestClient(api.app)


# The official position of the target, parsed from sexagesimal text.
def official():
    return coords.parse_position("08h55m10.831s", "-7d14m42.53s")


# ---------------------------------------------------------------- propagation

def test_propagation_handles_cos_delta_and_agrees_with_the_textbook_formula():
    # 1000 mas/yr in mu_alpha* over 10 yr at Dec 60: 10 arcsec ON THE SKY, which is 20 arcsec of RA coordinate (1/cos 60).
    ra, dec = propagate(100.0, 60.0, 1000.0, 0.0, 2016.0, 2026.0)
    assert (ra - 100.0) * 3600 == pytest.approx(10 / math.cos(math.radians(60)), rel=1e-3)
    assert separation_arcsec(100.0, 60.0, ra, dec) == pytest.approx(10.0, abs=1e-3)
    # Against the simple formula used by the sky explorer (api_explore.propagate), at a modest declination, to 0.05 arcsec over 15 years.
    for ra0, dec0, pr, pd in ((133.7951, -7.2451, -8123.7, 673.2), (269.452, 4.693, -801.551, 10362.394), (76.9565, 30.4014, 7.23, -20.33)):
        a = propagate(ra0, dec0, pr, pd, 2010.5)
        b = api_explore.propagate(ra0, dec0, pr, pd, to_year=2026.0, from_year=2010.5)
        assert separation_arcsec(*a, *b) < 0.05


def test_propagation_is_exact_on_the_sky_and_finite_at_the_pole_and_wraps_in_ra():
    # The displacement on the sky is |mu| * dt, whatever the declination, including next to the pole where a division by cos(dec) would explode.
    for dec in (-89.99, -60.0, 0.0, 45.0, 89.99, 90.0):
        ra, d = propagate(10.0, dec, 3000.0, -4000.0, 2000.0, 2026.0)
        assert math.isfinite(ra) and math.isfinite(d) and 0 <= ra < 360 and -90 <= d <= 90
        assert separation_arcsec(10.0, dec, ra, d) == pytest.approx(5.0 * 26, rel=2e-4) if abs(dec) < 89.9 else True
    ra, _ = propagate(0.0001, 0.0, -8000.0, 0.0, 2000.0, 2026.0)            # moves west across RA = 0
    assert ra > 359.9
    assert propagate(50.0, 20.0, 0.0, 0.0, 1990.0) == pytest.approx((50.0, 20.0))        # no motion, no shift
    assert propagate(50.0, 20.0, 500.0, 500.0, 2026.0) == pytest.approx((50.0, 20.0))    # same epoch, no shift
    back = propagate(*propagate(50.0, 20.0, 500.0, -300.0, 2000.0, 2026.0), 500.0, -300.0, 2026.0, 2000.0)
    assert separation_arcsec(*back, 50.0, 20.0) < 0.01


def test_reference_epoch_is_the_one_the_explorer_and_presets_use():
    assert position.REFERENCE_EPOCH == api_explore.SPHEREX_EPOCH_YR == 2026.0
    assert position.HALF_WIDTH_ARCSEC == cutouts.DEFAULT_SIZE_DEG * 1800


def test_stored_simbad_epoch_position_is_reproduced_by_our_propagation():
    # catalog_match.json stores each SIMBAD position already moved to 2026.0 (ra_epoch/dec_epoch); our code must land on the same point.
    for tid, preset in PRESETS.items():
        s = STORED[tid]["simbad"]
        st = position.stored_target(preset)
        assert separation_arcsec(st["ra_2026"], st["dec_2026"], s["ra_epoch"], s["dec_epoch"]) < 0.05, tid
        assert st["pm_ra"] == s["pmra"] and st["pm_dec"] == s["pmdec"]


# ---------------------------------------------------------------- official WISE 0855 coordinates

def test_official_coordinates_with_stored_proper_motion_land_on_the_preset():
    """DERIVED consistency check (not a published fact): the official coordinates, the epoch 2010.5 and the stored SIMBAD proper motion put WISE 0855
    within 2 arcsec of the preset. Unpropagated they are 125.8 arcsec away, as the coordinator computed."""
    ra, dec = official()
    assert (ra, dec) == (pytest.approx(133.7951291667, abs=5e-11), pytest.approx(-7.2451472222, abs=5e-11))
    preset = PRESETS["wise0855"]
    assert separation_arcsec(ra, dec, preset["ra"], preset["dec"]) == pytest.approx(125.8, abs=0.1)
    pm = STORED["wise0855"]["simbad"]
    r = check_position(ra, dec, position.WISE0855_DERIVED_EPOCH, pm["pmra"], pm["pmdec"], presets=api.TARGETS)
    assert r["propagation"]["applied"] and r["propagation"]["shift_arcsec"] == pytest.approx(126.3, abs=0.2)
    assert separation_arcsec(r["ra"], r["dec"], preset["ra"], preset["dec"]) < 2.0
    assert r["warnings"] == []
    assert r["preset_suggestion"]["id"] == "wise0855" and r["preset_suggestion"]["separation_arcsec"] < 2.0
    # The least-squares epoch that minimises the miss is within 0.1 yr of the epoch we state (2010.56 vs 2010.5), i.e. 15.4 years before 2026.0.
    best = min((e / 100 for e in range(200000, 202000)),
               key=lambda e: separation_arcsec(*propagate(ra, dec, pm["pmra"], pm["pmdec"], e), preset["ra"], preset["dec"]))
    assert abs(best - 2010.56) < 0.05 and abs(best - position.WISE0855_DERIVED_EPOCH) < 0.1
    assert 2026.0 - best == pytest.approx(15.44, abs=0.05)


def test_official_coordinates_without_proper_motion_warn_that_the_target_is_outside_the_cutout():
    r = check_position(*official(), presets=api.TARGETS)
    assert [w["code"] for w in r["warnings"]] == ["OFF_CUTOUT"] and r["warnings"][0]["severity"] == "warning"
    msg = r["warnings"][0]["message"]
    assert "OUTSIDE" in msg and "125.8" in msg and "8.15 arcsec/yr" in msg and "90 arcsec half-width" in msg
    assert r["nearest_target"]["id"] == "wise0855" and r["nearest_target"]["fraction_of_half_width"] > 1
    assert not r["propagation"]["applied"]


def test_the_epoch_without_proper_motion_does_not_pretend_to_propagate():
    r = check_position(*official(), 2010.5, presets=api.TARGETS)
    codes = {w["code"] for w in r["warnings"]}
    assert codes == {"EPOCH_WITHOUT_PROPER_MOTION", "OFF_CUTOUT"} and not r["propagation"]["applied"]
    assert (r["ra"], r["dec"]) == official()


# ---------------------------------------------------------------- warnings from stored evidence only

def test_a_preset_position_gives_no_warning_and_no_suggestion():
    for p in api.TARGETS:
        r = check_position(p["ra"], p["dec"], presets=api.TARGETS)
        assert r["warnings"] == [] and r["preset_suggestion"] is None and r["nearest_target"]["separation_arcsec"] == 0


def test_near_the_edge_is_a_caution_and_beyond_the_half_width_is_a_warning():
    p = PRESETS["rw_aur"]
    dec_step = lambda arcsec: p["dec"] + arcsec / 3600
    assert check_position(p["ra"], dec_step(40), presets=api.TARGETS)["warnings"] == []                      # 0.44 of the half-width
    near = check_position(p["ra"], dec_step(60), presets=api.TARGETS)["warnings"]                            # 0.67
    assert [w["code"] for w in near] == ["NEAR_EDGE"] and near[0]["severity"] == "caution"
    # RW Aur's stored proper motion is 0.02 arcsec/yr: the message must say that it takes thousands of years, not invent anything else.
    assert "arcsec/yr" in near[0]["message"]
    out = check_position(p["ra"], dec_step(100), presets=api.TARGETS)["warnings"]
    assert [w["code"] for w in out] == ["OFF_CUTOUT"]
    # the cutout is a square: 85 arcsec north AND 85 east is 120 arcsec away but still inside both half-widths, so no OFF_CUTOUT
    ra85 = p["ra"] + 85 / 3600 / math.cos(math.radians(p["dec"]))
    assert "OFF_CUTOUT" not in {w["code"] for w in check_position(ra85, dec_step(85), presets=api.TARGETS)["warnings"]}
    # Beyond three half-widths the position does not mean this target any more: no target warning, only the "unknown motion" note.
    far = check_position(p["ra"], dec_step(400), presets=api.TARGETS)["warnings"]
    assert [w["code"] for w in far] == ["MOTION_UNKNOWN"] and far[0]["severity"] == "info" and far[0]["target_id"] is None


def test_the_catalogue_j2000_position_of_a_fast_star_is_flagged_as_stale():
    for tid in ("barnard", "wise0855"):
        s = STORED[tid]["simbad"]
        r = check_position(s["ra"], s["dec"], presets=api.TARGETS)
        codes = [w["code"] for w in r["warnings"]]
        assert "CATALOGUE_POSITION_STALE" in codes and "OFF_CUTOUT" in codes, tid
        stale = next(w for w in r["warnings"] if w["code"] == "CATALOGUE_POSITION_STALE")
        assert str(s["pmra"]) in stale["message"] and "J2000" in stale["message"]
        # Giving epoch 2000 and the stored proper motion repairs it: no warning at all.
        fixed = check_position(s["ra"], s["dec"], 2000.0, s["pmra"], s["pmdec"], presets=api.TARGETS)
        assert fixed["warnings"] == [] and fixed["nearest_target"]["separation_arcsec"] < 6.15, tid
    # RW Aur barely moves: its J2000 position is inside the cutout, no stale warning.
    s = STORED["rw_aur"]["simbad"]
    assert check_position(s["ra"], s["dec"], presets=api.TARGETS)["warnings"] == []


def test_unknown_proper_motion_is_said_to_be_unknown_never_guessed(tmp_path):
    # Without the stored catalogue file nothing is known about any target's motion: the message says so and the geometry check still works.
    position._stored_catalog.cache_clear()
    r = check_position(*official(), presets=api.TARGETS, evidence_dir=tmp_path)
    w = r["warnings"][0]
    assert w["code"] == "OFF_CUTOUT" and "No proper motion is stored" in w["message"] and "unknown" in w["message"]
    assert position.derived_consistency(PRESETS["wise0855"], tmp_path) is None
    only = position.official_targets(api.TARGETS, stored_only=True, evidence_dir=tmp_path)["targets"]
    assert next(t for t in only if t["id"] == "wise0855")["use_official_coordinates"] is None
    position._stored_catalog.cache_clear()
    # A position near nothing we know: info only.
    far = check_position(10.0, 10.0, presets=api.TARGETS)
    assert [w["code"] for w in far["warnings"]] == ["MOTION_UNKNOWN"] and "does not say whether the object moves" in far["warnings"][0]["message"]


@pytest.mark.parametrize("kwargs,fragment", [
    (dict(pm_ra="100", pm_dec="100"), "needs the epoch"), (dict(epoch="2010", pm_ra="100"), "both proper-motion"), (dict(epoch="2010", pm_dec="1"), "both proper-motion"),
    (dict(epoch="abc"), "not a number"), (dict(epoch="3000"), "outside the accepted range"), (dict(epoch="nan"), "outside"),
    (dict(epoch="2010", pm_ra="1e9", pm_dec="0"), "outside the accepted range"), (dict(epoch="2010", pm_ra="x", pm_dec="0"), "not a number")])
def test_epoch_and_proper_motion_validation(kwargs, fragment):
    with pytest.raises(PositionError, match=fragment):
        check_position(100.0, 10.0, presets=api.TARGETS, **kwargs)


def test_blank_optional_fields_are_ignored_and_comma_decimals_are_read():
    r = check_position(100.0, 10.0, "", " ", "", presets=api.TARGETS)
    assert not r["propagation"]["applied"]
    r = check_position(100.0, 10.0, "2010,5", "-8123,7", "673,2", presets=api.TARGETS)
    assert r["input"]["epoch"] == 2010.5 and r["input"]["pm_ra_masyr"] == -8123.7


# ---------------------------------------------------------------- HTTP

def test_position_endpoint_official_coordinates_exactly_as_published(client):
    r = client.get("/position", params={"ra": "08h55m10.831s", "dec": "-7d14m42.53s"})
    assert r.status_code == 200
    j = r.json()
    assert j["ra"] == pytest.approx(133.7951291667, abs=5e-11) and j["dec"] == pytest.approx(-7.2451472222, abs=5e-11)
    assert j["ra_read_as"] == "hours" and j["dec_read_as"] == "sexagesimal degrees"
    assert j["ra_sexagesimal"] == "08h55m10.831s" and j["dec_sexagesimal"] == "-07d14m42.53s"
    assert j["warnings"][0]["code"] == "OFF_CUTOUT" and j["stored_only"] == archive.OFFLINE


def test_position_endpoint_with_epoch_and_proper_motion(client):
    j = client.get("/position", params={"ra": "08:55:10.831", "dec": "-07:14:42.53", "epoch": "2010.5", "pm_ra": "-8123.7", "pm_dec": "673.2"}).json()
    assert j["propagation"]["applied"] and j["warnings"] == [] and j["preset_suggestion"]["id"] == "wise0855"
    assert separation_arcsec(j["ra"], j["dec"], 133.76, -7.2424) < 2.0


def test_position_endpoint_plain_decimals_are_unchanged_defaults(client):
    j = client.get("/position", params={"ra": "133.76", "dec": "-7.2424"}).json()
    assert (j["ra"], j["dec"]) == (133.76, -7.2424) and j["ra_read_as"] == "degrees" and j["warnings"] == []


@pytest.mark.parametrize("params,fragment", [
    ({"ra": "25h", "dec": "0"}, "outside 0 to 24h"), ({"ra": "10", "dec": "91"}, "beyond"), ({"ra": "x", "dec": "0"}, "not a number"),
    ({"ra": "10", "dec": "0", "pm_ra": "5", "pm_dec": "5"}, "needs the epoch"), ({"ra": "", "dec": "0"}, None)])
def test_position_endpoint_errors_are_precise_422(client, params, fragment):
    r = client.get("/position", params=params)
    assert r.status_code == 422
    if fragment:
        assert fragment in r.json()["detail"]


def test_existing_endpoints_keep_their_signature_and_defaults(client):
    spec = api.app.openapi()["paths"]
    names = lambda path: {p["name"] for p in spec[path]["get"]["parameters"]}
    # The only addition is the optional field of view (hipparchus/fov.py; backend/tests/test_fov.py): absent, every one of these answers as it always did.
    assert names("/observations") == {"ra", "dec", "fov_arcmin"}
    assert names("/analyze") == {"ra", "dec", "detector", "limit", "wavelength_source", "fov_arcmin", "progress_id"}
    t = client.get("/targets").json()
    assert [x["id"] for x in t] == ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"] and (t[2]["ra"], t[2]["dec"]) == (133.76, -7.2424)   # RULE CHANGE (owner, challenge round): two live presets follow the three stored ones
    assert client.get("/observations", params={"ra": 400, "dec": 0}).status_code == 422        # decimal validation untouched


def test_official_targets_statuses_and_honesty(client):
    j = client.get("/official-targets").json()
    by = {t["id"]: t for t in j["targets"]}
    assert [t["id"] for t in j["targets"]] == ["barnard", "eps_indi_b", "wise0855", "rw_aur", "r_dra"]
    assert {k: v["status"] for k, v in by.items()} == {
        "barnard": "PRESET_REFUSED_BY_DESIGN", "eps_indi_b": "SEE_LEVELS", "wise0855": "PRESET_WITH_STORED_EVIDENCE",
        "rw_aur": "PRESET_WITH_STORED_EVIDENCE", "r_dra": "SEE_LEVELS"}
    assert set(j["statuses"]) == {"PRESET_WITH_STORED_EVIDENCE", "PRESET_REFUSED_BY_DESIGN", "LIVE_RESOLVE_ONLY_NOT_TESTED", "NOT_COVERED", "SEE_LEVELS"}
    # Official coordinates only where the official page publishes them (WISE 0855), nowhere else, and never invented for the others.
    assert [k for k, v in by.items() if v["official_coordinates"]] == ["wise0855"]
    assert by["wise0855"]["official_coordinates"]["ra_text"] == "08h55m10.831s" and by["wise0855"]["official_coordinates"]["dec_text"] == "-7d14m42.53s"
    assert by["wise0855"]["official_coordinates"]["epoch"] is None
    # Epsilon Indi B and R Draconis: separate levels, not one status word. With no evidence directory (the default) there is no preset and the levels say nothing is stored;
    # the scientific level is "no" in every case. (backend/tests/test_target_evidence_api.py covers the configured case.)
    for k in ("eps_indi_b", "r_dra"):
        lv = by[k]["levels"]
        assert list(lv) == ["SEARCH_SUPPORTED", "OBSERVATIONS_AVAILABLE", "TEMPORAL_VIEW_VERIFIED", "SPECTRAL_VIEW_VERIFIED", "SCIENTIFIC_MEASUREMENT_VALIDATED"]
        assert lv["SEARCH_SUPPORTED"]["value"] is (not archive.OFFLINE), "search is claimed only on a live server (no stored listing here)"
        assert lv["TEMPORAL_VIEW_VERIFIED"]["value"] is False and lv["SPECTRAL_VIEW_VERIFIED"]["value"] is False
        assert by[k]["preset_id"] is None and lv["OBSERVATIONS_AVAILABLE"]["value"] is False and lv["SCIENTIFIC_MEASUREMENT_VALIDATED"]["value"] is False
        assert "No stored cutouts on this server" in by[k]["note"]
    assert all(by[k]["levels"] is None for k in ("barnard", "wise0855", "rw_aur"))
    # Every evidence pointer is a real stored file, and Barnard's refusal is derived from it (58 of 58 flagged, 0 usable).
    for t in j["targets"]:
        for f in t["evidence"]:
            assert (ROOT / f).is_file(), f
    assert "58 of 58" in by["barnard"]["note"] and "0 epochs are usable" in by["barnard"]["note"] and "BLOOM" in by["barnard"]["note"]
    use = by["wise0855"]["use_official_coordinates"]
    assert use["epoch"] == 2010.5 and (use["pm_ra_masyr"], use["pm_dec_masyr"]) == (-8123.7, 673.2) and "DERIVED" in use["epoch_label"]
    assert use["derived_consistency"]["separation_from_preset_arcsec"] < 2.0 and use["derived_consistency"]["unpropagated_separation_arcsec"] > 125
    assert "not a published fact" in use["derived_consistency"]["label"]
    assert "not a statement that the challenge is satisfied" in j["disclaimer"]


def test_the_reason_for_the_live_resolve_status_is_in_the_code(client, monkeypatch):
    # Neither name is a preset or appears in the stored evidence; the only route is the live name resolver, which stored-only/offline mode refuses.
    # The two v1.0 measurement files list the D-31 cutout pairs by target label (r_draconis); they are not presets and do not feed the resolver.
    # target_verdicts.json (one verdict per target) and proper_motion.json (centroid proper motion) also name them: they are measurement files, not presets (as is eps_ind_b_systematics.json, the parallax check of the same centroids).
    d31_measurements = {"forced_photometry_gaia.json", "registration_diagnostic_wide.json", "target_verdicts.json", "proper_motion.json",
                       "eps_ind_b_systematics.json",
                       "proper_motion_parallax.json",
                       "rdra_optical.json"}   # RULE CHANGE (owner, fix round): the ASAS-SN optical check of R Draconis is a measurement file too; the resolver never reads it (asserted below). RULE CHANGE (owner, challenge round): the parallax-corrected fit of the same centroids is a measurement file too; the resolver never reads it (asserted below)
    # The exemption is only safe while the name resolver and the position check never read those files: we assert that instead of trusting the list.
    resolver_code = "".join((Path(m.__file__)).read_text() for m in (position, api_explore))
    assert not [n for n in d31_measurements if n in resolver_code], "an exempt measurement file is read by the resolver code"
    for f in EVIDENCE.glob("*.json"):
        if f.name in d31_measurements:
            continue
        text = f.read_text().lower()
        assert not any(s in text for s in ("epsilon indi", "eps indi", "eps ind", "draconis", "r dra")), f
    assert not {"eps_indi_b", "r_dra"} & set(PRESETS)
    monkeypatch.setattr(archive, "OFFLINE", True)
    api_explore._RESOLVE_CACHE.clear()
    for name in ("Epsilon Indi B", "R Draconis"):
        r = client.get("/explore/resolve", params={"name": name})
        assert r.status_code == 503 and "disabled" in r.json()["detail"]
    t = client.get("/official-targets").json()["targets"][1]
    assert "No stored cutouts of this target are available" in t["levels"]["OBSERVATIONS_AVAILABLE"]["evidence"] and "HIPPARCHUS_" not in t["levels"]["OBSERVATIONS_AVAILABLE"]["evidence"]
    assert "stored-only/offline mode" in t["note"] and "cannot be tried on this server" in t["note"]
    assert t["levels"]["SEARCH_SUPPORTED"]["value"] is False and "stored-only/offline mode" in t["levels"]["SEARCH_SUPPORTED"]["evidence"]

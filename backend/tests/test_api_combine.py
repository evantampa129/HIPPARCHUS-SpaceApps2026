"""The combine router mounted on its own test app (api.py does not include it). Synthetic epochs only: no file, no network."""

import socket
from pathlib import Path

import numpy as np
import pytest
from astropy.wcs import WCS
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api, api_combine, compare, predicted_motion, quality

app = FastAPI()
app.include_router(api_combine.router)
client = TestClient(app)

N = 21
RA0, DEC0 = 76.956, 30.401
AID, AID2 = "0123456789abcdef", "fedcba9876543210"


# Build a small tangent-plane sky projection, optionally shifted or rotated.
def make_wcs(ra, dec, shift=(0.0, 0.0), rot_deg=0.0, scale=6.15, n=N):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [ra, dec]
    w.wcs.crpix = [(n + 1) / 2 + shift[0], (n + 1) / 2 + shift[1]]
    c, s = np.cos(np.radians(rot_deg)), np.sin(np.radians(rot_deg))
    w.wcs.pc = [[c, -s], [s, c]]
    w.wcs.cdelt = [-scale / 3600, scale / 3600]
    return w


# Sky values linear in position, so resampling must reproduce them exactly.
def sky_function(w, n=N):
    # A function that is linear in tangent-plane offsets (arcsec), so bilinear resampling reproduces it exactly: f = 100 + 2 east + 3 north.
    yy, xx = np.mgrid[0:n, 0:n]
    ra, dec = w.pixel_to_world_values(xx, yy)
    east = (ra - RA0) * np.cos(np.radians(DEC0)) * 3600
    north = (dec - DEC0) * 3600
    return 100 + 2 * east + 3 * north


# Build a fake epoch on the linear sky, with an optional star.
def epoch(obs_id, mjd, wl=1.10, det=1, wcs=None, image=None, var=None, bad=None, bw=0.04, usable=True, star=0.0, centre=(RA0, DEC0)):
    wcs = wcs or make_wcs(*centre)
    img = sky_function(wcs) if image is None else image
    if star:
        yy, xx = np.mgrid[0:N, 0:N]
        img = img + star * np.exp(-((xx - (N - 1) / 2) ** 2 + (yy - (N - 1) / 2) ** 2) / 2)
    issues = [] if usable else [quality.Issue("saturated", "reject", "saturated pixels at the target")]
    return quality.Epoch(obs_id=obs_id, detector=det, mjd=mjd, date_obs="2026-01-01T00:00:00", image=img,
                         variance=np.full((N, N), 4.0) if var is None else var, bad=np.zeros((N, N), bool) if bad is None else bad,
                         wcs=wcs, x=(N - 1) / 2, y=(N - 1) / 2, wavelength_um=wl, bandwidth_um=bw, psf_fwhm_arcsec=6.0, issues=issues)


# Store a fake analysis with these epochs in the API's result table.
def install(aid, eps, comparisons=(), extra=None):
    full = {"ra": RA0, "dec": DEC0, "detector": "SPHEREx-D1", "_epochs": eps,
            "epochs": [{"obs_id": e.obs_id, "provenance": {"obs": {"release": "DR1", "doi": "10.26131/IRSA678"}, "cutout": {"sha256": "x"}}} for e in eps],
            "comparisons": list(comparisons), "null_tests": [], "refused_pairs": {}}
    with api._LOCK:
        api._RESULTS[aid] = {"full": full, "public": {}}


# Three epochs with different shifts and rotations of the same field.
@pytest.fixture
def three():
    a = epoch("A", 60000.0)
    b = epoch("B", 60100.0, wcs=make_wcs(RA0, DEC0, shift=(2.4, -1.7), rot_deg=7.0), var=np.full((N, N), 1.0))
    c = epoch("C", 60200.0, wcs=make_wcs(RA0, DEC0, shift=(-1.2, 0.8)))
    install(AID, [a, b, c])
    yield a, b, c
    with api._LOCK:
        api._RESULTS.pop(AID, None)
        api._RESULTS.pop(AID2, None)


# GET a combine route of the test analysis.
def get(path, **params):
    return client.get(f"/combine/{AID}{path}", params=params)


def test_reprojection_identity_is_exact_in_the_interior():
    a = epoch("A", 60000.0)
    img, fp, var, bad = compare.reproject_epoch(a, a)
    inner = (slice(2, -2), slice(2, -2))
    np.testing.assert_allclose(img[inner], a.image[inner], rtol=1e-9)
    np.testing.assert_allclose(var[inner], a.variance[inner], rtol=1e-9)
    assert (fp[inner] > 0).all() and (bad[inner] == 0).all()


def test_sum_of_two_epochs_matches_the_hand_computed_coadd(three):
    a, b, _ = three
    d = get("", epochs="A,B", op="sum", include_pixels="true").json()
    assert d["is_measurement"] is False and d["notice"].startswith("EXPLORATORY VISUALISATION, not a measurement")
    res = np.array([[np.nan if v is None else v for v in row] for row in d["pixels"]["result"]])
    n_used = np.array(d["pixels"]["n_used"])
    # b is resampled onto a's grid; its sky function is exactly reproduced inside b's footprint, so a and b agree there and the co-add is the same function.
    # Variances: a has 4, b has 1 x bilinear_var_factor (between 1/4 and 1), the weights are 1/var: the result is the function itself everywhere both cover.
    inner = n_used == 2
    assert inner.sum() > 100
    np.testing.assert_allclose(res[inner], a.image[inner], atol=2e-3)
    # where only a covers (b's footprint ends), the result is a alone
    only_a = n_used == 1
    assert only_a.any() and np.allclose(res[only_a], a.image[only_a])
    assert d["weights_used"] == "ivar" and d["shape"] == [N, N]
    assert d["stats"]["n_pixels"] == N * N and 0 < d["stats"]["valid_fraction"] <= 1
    assert d["ref"] == "A" and d["compat"]["passes_measurement_rule"] is True and d["visual_only"] is False


def test_difference_is_the_variance_weighted_zero_for_identical_sky(three):
    a, b, c = three
    d = get("", epochs="A,C", op="difference", background="none", include_pixels="true").json()
    res = np.array([[np.nan if v is None else v for v in row] for row in d["pixels"]["result"]])
    ok = np.isfinite(res)
    assert ok.sum() > 100 and np.abs(res[ok]).max() < 1e-3                          # the same sky function seen through two grids
    z = get("", epochs="A,C", op="significance", background="none").json()
    assert z["stats"]["robust_sigma"] < 1e-3 and z["display"]["kind"] == "z" and z["display"]["lo"] == -5.0


def test_flagged_pixels_are_excluded_and_reported(three):
    a, _, _ = three
    a.bad[10, 10] = True
    a.bad[3, 4] = True
    d = get("", epochs="A,C", op="mean", include_pixels="true").json()
    rep = {x["obs_id"]: x for x in d["excluded_pixels"]}
    assert rep["A"]["flagged"] == 2 and rep["A"]["outside_footprint"] == 0
    assert rep["C"]["outside_footprint"] > 0                                  # shifted grid: some pixels fall outside its footprint
    assert d["pixels"]["n_used"][10][10] == 1                                 # only C contributes at the flagged pixel
    assert "OUTLIER" in d["bad_planes"] and "HOT" in d["bad_planes"]


def test_mixed_detectors_and_wavelengths_are_labelled_visual_only(three):
    a, b, c = three
    d6 = epoch("D", 60300.0, det=6, wl=4.6, bw=0.1)
    install(AID, [a, b, c, d6])
    d = get("", epochs="A,D", op="mean").json()
    assert d["visual_only"] is True and d["compat"]["mixes_detectors"] is True and d["compat"]["passes_measurement_rule"] is False
    assert any("mixes detectors" in w and "Visual only" in w for w in d["warnings"])
    assert "VISUAL ONLY" in d["notice"] and d["is_measurement"] is False
    assert {p["codes"][0] for p in d["compat"]["pairs"]} <= {"different_detector", "wavelength_mismatch"}
    e = epoch("E", 60400.0, wl=1.20)                                          # same detector, 0.1 um away with 0.04 um channels
    install(AID, [a, b, c, e])
    d2 = get("", epochs="A,E", op="sum").json()
    assert d2["compat"]["mixes_wavelengths"] and d2["compat"]["mixes_detectors"] is False and d2["visual_only"]
    assert any("half a channel" in w for w in d2["warnings"])


def test_a_pair_that_passes_the_rule_points_to_the_measured_pair(three):
    a, b, c = three
    install(AID, [a, b, c], comparisons=[{"a": "A", "b": "C", "pair_id": 5}])
    d = get("", epochs="A,C", op="difference").json()
    assert d["measured_pair_id"] == 5 and d["visual_only"] is False and d["compat"]["pairs"][0]["kind"] == "comparison"
    assert get("", epochs="A,B,C", op="mean").json()["measured_pair_id"] is None


def test_rejected_epoch_is_flagged_in_the_response(three):
    a, b, c = three
    r = epoch("R", 60500.0, usable=False)
    install(AID, [a, b, c, r])
    d = get("", epochs="A,R", op="mean").json()
    assert d["compat"]["rejected_epochs"] == ["R"] and d["visual_only"] is True and any("Rejected by the quality checks" in w for w in d["warnings"])


@pytest.mark.parametrize("params,code", [
    ({"epochs": "A"}, 422), ({"epochs": ",".join(f"E{i}" for i in range(13))}, 422), ({"epochs": "A,A"}, 422), ({"epochs": "A,ZZ"}, 404),
    ({"epochs": "A,B", "op": "product"}, 422), ({"epochs": "A,B,C", "op": "difference"}, 422), ({"epochs": "A,B,C", "op": "significance"}, 422),
    ({"epochs": "A,B", "ref": "C"}, 422), ({"epochs": "A,<b>"}, 422), ({"epochs": "A,B", "weights": "x"}, 422), ({"epochs": "A,B", "background": "x"}, 422)])
def test_refusal_paths(three, params, code):
    r = get("", **{"op": "sum", **params})
    assert r.status_code == code, r.text


def test_payload_bound_on_grid_size(three, monkeypatch):
    monkeypatch.setattr(api_combine, "MAX_GRID_PIXELS", 100)
    assert get("", epochs="A,B").status_code == 413
    assert client.get(f"/combine/{'0' * 16}", params={"epochs": "A,B"}).status_code == 404       # unknown analysis
    assert client.get("/combine/not-hex", params={"epochs": "A,B"}).status_code == 422


def test_png_endpoints(three):
    for op in ("sum", "mean", "difference", "significance"):
        for kind in ("result", "valid"):
            r = get("/image.png", epochs="A,C", op=op, kind=kind, common_scale="true")
            assert r.status_code == 200 and r.content[:4] == b"\x89PNG", (op, kind)
    assert get("/image.png", epochs="A,B,C", op="difference").status_code == 422
    # the common scale is the epochs' own scale: the response says which one was used
    assert get("", epochs="A,C", op="mean", common_scale="true").json()["display"]["scale"] == "common"
    assert get("", epochs="A,C", op="mean").json()["display"]["scale"] == "own"


def test_deterministic_response(three):
    assert get("", epochs="A,B,C", op="sum", include_pixels="true").json() == get("", epochs="A,B,C", op="sum", include_pixels="true").json()


def test_rw_aur_field_shows_its_small_stored_motion(three):
    m = get("/motion").json()
    assert [o["id"] for o in m["objects"]] == ["rw_aur"] and m["objects"][0]["shift_first_to_last"]["total_arcsec"] == pytest.approx(0.02158 * 200 / 365.25, rel=2e-3)


def test_motion_endpoint_uses_stored_proper_motion_only():
    wise = next(r for r in predicted_motion.stored_records() if r["id"] == "wise0855")
    ra0, dec0 = predicted_motion.predict(wise, 60000.0)
    a = epoch("W1", 60000.0, wcs=make_wcs(ra0, dec0))
    b = epoch("W2", 60000.0 + 365.25, wcs=make_wcs(ra0, dec0))
    install(AID, [a, b])
    try:
        m = get("/motion").json()
        assert m["label"] == "prediction from stored proper motion, not a detection"
        (o,) = m["objects"]
        assert o["id"] == "wise0855" and o["pm_ra_masyr"] == -8123.7 and o["source"].endswith("catalog_match.json")
        assert o["positions"][1]["x"] - o["positions"][0]["x"] == pytest.approx(8.1237 / 6.15, abs=3e-3)
        assert o["shift_first_to_last"]["total_arcsec"] == pytest.approx(8.1513, abs=3e-3)
        full = get("", epochs="W1,W2", op="mean").json()
        assert full["motion"]["objects"][0]["id"] == "wise0855"
    finally:
        with api._LOCK:
            api._RESULTS.pop(AID, None)


def test_motion_endpoint_says_why_when_nothing_is_stored():
    a = epoch("F1", 60000.0, wcs=make_wcs(10.0, 10.0))
    install(AID, [a, epoch("F2", 60100.0, wcs=make_wcs(10.0, 10.0))])
    try:
        m = get("/motion").json()
    finally:
        with api._LOCK:
            api._RESULTS.pop(AID, None)
    assert m["objects"] == [] and "No overlay" in m["reason"] and "Nothing is estimated" in m["reason"]


# Five epochs with a bright star: three close in time, two much later, one at another wavelength.
def _spec_epochs():
    eps = [epoch(f"S{i}", 60000.0 + d, wl=wl, star=500.0 * (1 + 0.1 * i), var=np.full((N, N), 2.0))
           for i, (d, wl) in enumerate([(0, 1.100), (2, 1.102), (4, 1.101), (200, 1.100), (202, 1.250)])]
    return eps


def test_spectrum_coadd_endpoint(three):
    eps = _spec_epochs()
    install(AID, eps)
    d = get("/spectrum", bin_um=0.04).json()
    assert d["is_snapshot"] is False and d["notice"].startswith("CO-ADD OF MEASUREMENTS TAKEN AT DIFFERENT TIMES")
    assert d["n_input"] == 5 and d["n_used"] == 5
    first = d["bins"][0]
    assert first["n"] == 4 and set(first["obs_ids"]) == {"S0", "S1", "S2", "S3"}
    assert first["flux_err_mjy"] < min(b["flux_err_mjy"] for b in d["bins"][1:])           # more exposures -> smaller error
    assert d["date_min"] == "2023-02-25" and d["releases"] == ["DR1"] and d["dois"] == ["10.26131/IRSA678"]
    assert [w["n"] for w in d["windows"]] == [3, 2]                                        # a 196 day gap splits the visits
    # restricting to one window leaves only those exposures and says what was left out
    w = d["windows"][0]
    one = get("/spectrum", bin_um=0.04, mjd_min=w["mjd_min"], mjd_max=w["mjd_max"]).json()
    assert one["n_used"] == 3 and len([x for x in one["excluded"] if x["reason"] == "outside the time window"]) == 2
    assert get("/spectrum", mjd_min=5, mjd_max=1).status_code == 422
    assert get("/spectrum", bin_um=0).status_code == 422


def test_spectrum_extra_analysis_rules(three):
    install(AID, _spec_epochs()[:2])
    other = [epoch("T0", 60010.0, det=2, wl=1.5, star=300.0)]
    install(AID2, other)
    d = get("/spectrum", extra=AID2, bin_um=0.04).json()
    assert d["analysis_ids"] == [AID, AID2] and d["n_input"] == 3
    assert get("/spectrum", extra="zz").status_code == 422
    with api._LOCK:
        api._RESULTS[AID2]["full"]["ra"] = 1.0
        api._RESULTS[AID2]["full"].pop("_explore_spectrum")        # api_explore caches the spectrum with the position it was made at
    r = get("/spectrum", extra=AID2)
    assert r.status_code == 422 and "same position" in r.json()["detail"]


def test_no_network_is_touched(three, monkeypatch):
    # Stand-in for a network call; it fails the test if reached.
    def boom(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)
    assert get("", epochs="A,B,C", op="sum").status_code == 200
    assert get("/motion").status_code == 200


def test_the_module_does_not_import_the_network_stack_or_edit_api():
    src = Path(api_combine.__file__).read_text()
    assert "httpx" not in src and "requests" not in src and "urllib" not in src
    # The router is mounted by api.py (coordinator integration), exactly once, and the module itself never edits api.py.
    assert Path(api.__file__).read_text().count("app.include_router(api_combine.router)") == 1


def test_real_fixture_pair_agrees_with_the_existing_comparison():
    # Two stored RW Aur cutouts (committed fixtures, no download). Our A - B without background removal must equal the comparison's own
    # difference, up to the sky levels it removes and with the sign flipped (compare.compare computes b - a), on every pixel we keep.
    fx = Path(__file__).parent / "fixtures"
    a = quality.load(str(fx / "rwaur_d1_2025.fits"), "2025W36_1A_0233_3", 76.956, 30.401)
    b = quality.load(str(fx / "rwaur_d1_2026.fits"), "2026W37_1A_0234_3", 76.956, 30.401)
    c = compare.compare(a, b)
    install(AID, [a, b], comparisons=[{**c, "pair_id": 0}])
    try:
        d = get("", epochs=f"{a.obs_id},{b.obs_id}", op="difference", background="none", include_pixels="true").json()
        mine = np.array([[np.nan if v is None else v for v in row] for row in d["pixels"]["result"]])
        theirs = -c["_arrays"]["diff"] - c["flux_b"]["sky"] + c["flux_a"]["sky"]
        keep = np.isfinite(mine)
        assert keep.sum() > 0.5 * keep.size
        assert not (keep & c["_arrays"]["bad"]).any()                      # we never keep a pixel the comparison masks
        np.testing.assert_allclose(mine[keep], theirs[keep], rtol=2e-5, atol=1e-9)      # the JSON carries 6 significant digits
        assert d["measured_pair_id"] == 0 and d["visual_only"] is False
    finally:
        with api._LOCK:
            api._RESULTS.pop(AID, None)


def test_the_detector_coadd_lists_detectors_and_draws_a_median_png(three):
    # A median image per detector, from the usable epochs only; display only.
    lst = get("/detector_coadds").json()
    assert lst["detectors"] == [{"detector": 1, "n_epochs": 3}] and "not a brightness" in lst["note"]
    # the other five detectors are listed with the reason they have no image (none of their cutouts is stored for this test position)
    assert [o["detector"] for o in lst["others"]] == [2, 3, 4, 5, 6] and all(o["n_epochs"] == 0 and o["reason"] for o in lst["others"])
    r = get("/detector_coadd.png", detector=1)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"


def test_the_detector_coadd_refuses_a_detector_without_two_usable_epochs(three):
    assert get("/detector_coadd.png", detector=2).status_code == 422


def test_a_live_analysis_gets_the_path_of_its_target_from_the_proper_motion_given_with_it(three):
    r = client.get(f"/combine/{AID}/motion", params={"pm_ra": 1000.0, "pm_dec": 0.0, "at_year": 2026.0})
    assert r.status_code == 200
    m = r.json()
    assert "proper motion given with the position" in m["label"] and len(m["objects"]) == 1
    o = m["objects"][0]
    assert (o["pm_ra_masyr"], o["pm_dec_masyr"]) == (1000.0, 0.0) and len(o["positions"]) == 3
    assert o["shift_first_to_last"]["east_arcsec"] == pytest.approx(200 / 365.25, rel=1e-3)   # 1 arcsec/yr over 200 days
    assert abs(o["shift_first_to_last"]["north_arcsec"]) < 1e-3   # only the tiny curvature of the sky


def test_the_proper_motion_for_the_path_must_come_complete(three):
    assert client.get(f"/combine/{AID}/motion", params={"pm_ra": 10.0}).status_code == 422
    assert client.get(f"/combine/{AID}/motion", params={"pm_ra": 1e9, "pm_dec": 0, "at_year": 2026}).status_code == 422


def test_a_proper_motion_stored_for_a_known_star_is_labelled_as_stored_and_draws_the_same_path(three):
    given = client.get(f"/combine/{AID}/motion", params={"pm_ra": 1000.0, "pm_dec": 0.0, "at_year": 2026.0}).json()
    stored = client.get(f"/combine/{AID}/motion", params={"pm_ra": 1000.0, "pm_dec": 0.0, "at_year": 2026.0, "pm_source": "stored"}).json()
    assert "stored proper motion of this star" in stored["label"] and "given with the position" not in stored["label"]
    assert stored["objects"][0]["positions"] == given["objects"][0]["positions"]
    assert client.get(f"/combine/{AID}/motion", params={"pm_ra": 1.0, "pm_dec": 0.0, "at_year": 2026.0, "pm_source": "other"}).status_code == 422


def test_the_targets_say_which_presets_are_stored_and_carry_their_stored_proper_motion():
    from hipparchus.api import app
    from fastapi.testclient import TestClient
    t = {x["id"]: x for x in TestClient(app).get("/targets").json()}
    assert t["barnard"]["proper_motion"]["pm_dec"] == pytest.approx(10362.394) and t["barnard"]["proper_motion"]["at_year"] == 2026.0
    assert t["rw_aur"]["proper_motion"]["main_id"].startswith("V* RW Aur")
    assert all("stored_epochs" not in x or x["stored_epochs"] > 0 for x in t.values())

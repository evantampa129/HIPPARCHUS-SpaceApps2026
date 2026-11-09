"""ADV-06 display overlays (hipparchus/overlays.py and GET /explore/pixels/{aid}/epoch/{obs_id}/overlays): hand-computed arrays, the run-length
round trip, the API on a SYNTHETIC cutout (generated pixels, no network), and the contract with the TypeScript types of the page."""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import (
    api,
    api_explore,
    compare,
    cutouts,
    overlays,
    quality,
    target_evidence,
)
from pydantic import TypeAdapter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import synthetic_cutouts as synth
import test_api_contracts as contracts

app = FastAPI()
app.include_router(api_explore.router)
client = TestClient(app)


# ---------- the uncertainty map: hand-computed ----------

def test_sigma_is_the_square_root_of_the_stored_variance_with_units():
    # variance [[4, 9], [nan, -1]] -> sigma [[2, 3], [none, none]]: NaN is counted, a negative variance has no square root and is counted apart.
    u = overlays.uncertainty_map(np.array([[4.0, 9.0], [np.nan, -1.0]]))
    assert u.available and u.unit == "MJy/sr" and u.grid == [[2.0, 3.0], [None, None]]
    assert (u.min, u.median, u.max) == (2.0, 2.5, 3.0)
    assert (u.n_finite, u.n_nonfinite, u.n_negative) == (2, 1, 1)
    assert "not a measurement" in u.note and "not a calibrated error bar" in u.note


def test_infinite_and_all_missing_variance_never_reach_json_as_nan():
    u = overlays.uncertainty_map(np.array([[np.inf, np.nan], [-np.inf, np.nan]]))
    assert not u.available and u.grid is None and u.min is None and u.n_nonfinite == 4 and "no uncertainty map" in u.message
    json.dumps(u.model_dump(), allow_nan=False)
    v = overlays.uncertainty_map(np.array([[0.0, 1e-4]]))
    assert v.grid == [[0.0, 0.01]] and v.min == 0.0                         # a stored zero is shown as stored, not repaired
    json.dumps(v.model_dump(), allow_nan=False)


# ---------- run-length code ----------

@pytest.mark.parametrize("seed", range(5))
def test_runs_round_trip_on_random_masks(seed):
    rng = np.random.default_rng(seed)
    m = rng.random((7, 11)) < 0.4
    assert np.array_equal(overlays.decode_runs(overlays.encode_runs(m), m.shape), m)


def test_runs_hand_computed_and_edges():
    m = np.zeros((3, 4), dtype=bool)
    m[0, 3] = m[1, 0] = m[1, 1] = True                                      # flat indices 3, 4, 5: one run that crosses the row end
    m[2, 2] = True                                                          # flat index 10
    assert overlays.encode_runs(m) == [3, 3, 10, 1]
    assert overlays.encode_runs(np.zeros((3, 4), bool)) == []
    assert overlays.encode_runs(np.ones((2, 2), bool)) == [0, 4]
    for bad in ([0], [0, 0], [-1, 2], [3, 3, 11, 2]):
        with pytest.raises(ValueError):
            overlays.decode_runs(bad, (3, 4))


# ---------- the flag planes: hand-computed counts ----------

# Flag array with a few flagged pixels at known distances from the target.
def _flags():
    # 9 x 9, target at (4, 4): the aperture is d2 <= 2^2, the annulus 4^2 <= d2 <= 7^2 (read from compare, see the assertions below).
    f = np.zeros((9, 9), dtype=np.int64)
    for row, col in ((4, 4), (4, 5), (4, 0), (0, 0)):                       # d2 = 0, 1, 16, 32
        f[row, col] |= 4                                                    # HOT
    f[4, 4] |= 8                                                            # COLD, also on the centre
    f[8, 8] |= 32                                                           # a bit the header does not name (d2 = 32)
    return f


def test_plane_counts_inside_and_outside_the_aperture_and_unnamed_bits():
    assert (compare.SKY_INNER, compare.SKY_OUTER, quality.APERTURE_PX) == (4.0, 7.0, 2.0)
    ap, sky = compare._rings((9, 9), 4.0, 4.0)
    fl = overlays.flag_overlays(_flags(), {"COLD": 8, "HOT": 4, "DICHROIC": 128, "SOURCE": 1 << 21}, {"HOT": "pipeline words"}, ap, sky)
    by = {p.name: p for p in fl.planes}
    assert list(by) == ["HOT", "COLD", "DICHROIC", "SOURCE", "unnamed bit 5"]        # named planes in bit order, then the unnamed bits
    hot = by["HOT"]
    assert (hot.bit, hot.n_set, hot.n_in_aperture, hot.n_in_annulus, hot.named, hot.role) == (4, 4, 2, 2, True, "reject")
    assert hot.pipeline_definition == "pipeline words" and "Hot pixel" in hot.meaning
    assert decode(hot.runs).sum() == 4 and decode(hot.runs)[0, 0] and decode(hot.runs)[4, 5] and not decode(hot.runs)[5, 5]
    cold = by["COLD"]
    assert (cold.n_set, cold.n_in_aperture, cold.n_in_annulus) == (1, 1, 0)
    dich = by["DICHROIC"]
    assert (dich.n_set, dich.runs, dich.role) == (0, [], "warning")         # a named plane with no pixel is still listed (and says so)
    src = by["SOURCE"]
    assert src.role == "other" and src.n_set == 0 and src.meaning == overlays.NO_MEANING   # no glossary entry: nothing is invented
    un = by["unnamed bit 5"]
    assert (un.named, un.bit, un.n_set, un.n_in_annulus, un.role, un.meaning) == (False, 32, 1, 1, "other", overlays.UNNAMED_MEANING)
    assert fl.n_named_in_header == 4 and fl.available


# Decode run-length data on the 9 x 9 test grid.
def decode(runs):
    return overlays.decode_runs(runs, (9, 9))


def test_the_glossary_words_are_reused_not_copied():
    ap, sky = compare._rings((3, 3), 1.0, 1.0)
    fl = overlays.flag_overlays(np.zeros((3, 3), np.int64), {n: 1 << i for i, n in enumerate(target_evidence.FLAG_GLOSSARY)}, {}, ap, sky)
    assert all(p.meaning == target_evidence.FLAG_GLOSSARY[p.name] for p in fl.planes)


def test_an_empty_flags_plane_with_no_named_planes_says_so():
    ap, sky = compare._rings((3, 3), 1.0, 1.0)
    fl = overlays.flag_overlays(np.zeros((3, 3), np.int64), {}, {}, ap, sky)
    assert fl.available and fl.planes == [] and "names no plane" in fl.message


# ---------- the API on a SYNTHETIC cutout ----------

RA, DEC = 76.956, 30.401


# Analysis stored in a temporary cache with a synthetic cutout that is never fetched.
@pytest.fixture
def analysis(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setattr(cutouts, "CACHE_DIR", cache)
    url = "https://example.invalid/synthetic/spx.fits"                      # never fetched: only the key of the cached file is derived from it
    key = cutouts._key(url, RA, DEC, 0.05)
    cache.mkdir()
    synth.write_cutout(cache / f"{key}.fits", obs_id="SYN_1", detector=1, mjd=60900.0, centre=(RA, DEC), stars=[(RA, DEC)], nside=29, wavelength_um=1.1)
    sha = cutouts.hashlib.sha256((cache / f"{key}.fits").read_bytes()).hexdigest()
    ep = quality.load(str(cache / f"{key}.fits"), "SYN_1", RA, DEC)
    aid = "00112233445566aa"
    full = {"ra": RA, "dec": DEC, "detector": "SPHEREx-D1", "_epochs": [ep], "config": {"cutout_size_deg": 0.05},
            "epochs": [{"obs_id": "SYN_1", "provenance": {"obs": {"access_url": url}, "cutout": {"sha256": sha}}}],
            "comparisons": [], "null_tests": [], "refused_pairs": {}}
    with api._LOCK:
        api._RESULTS[aid] = {"full": full, "public": {}}
    yield aid, ep, cache / f"{key}.fits"
    with api._LOCK:
        api._RESULTS.pop(aid, None)


def test_endpoint_returns_sigma_planes_and_geometry_from_the_constants(analysis):
    aid, ep, _ = analysis
    r = client.get(f"/explore/pixels/{aid}/epoch/SYN_1/overlays")
    assert r.status_code == 200
    d = r.json()
    json.loads(r.text, parse_constant=lambda c: pytest.fail(f"non-finite constant {c} in the JSON"))
    assert d["shape"] == [29, 29] and d["origin"] == "lower" and d["display_only"] is True
    g = d["geometry"]
    assert g["aperture_radius_px"] == quality.APERTURE_PX and g["sky_annulus_px"] == [compare.SKY_INNER, compare.SKY_OUTER]
    ap, sky = compare._rings((29, 29), ep.x, ep.y)
    assert g["n_aperture_px"] == ap.sum() and np.array_equal(overlays.decode_runs(g["aperture_runs"], (29, 29)), ap)
    assert np.array_equal(overlays.decode_runs(g["annulus_runs"], (29, 29)), sky)
    u = d["uncertainty"]
    assert u["available"] and u["unit"] == "MJy/sr"
    sig = np.sqrt(ep.variance)
    assert np.allclose(np.array(u["grid"], dtype=float), sig, rtol=1e-4)
    assert u["max"] == pytest.approx(float(sig.max()), rel=1e-5) and u["min"] == pytest.approx(float(sig.min()), rel=1e-5)
    assert u["median"] == pytest.approx(float(np.median(sig)), rel=1e-5) and u["n_nonfinite"] == 0
    # The planes are read back from the very file and agree with the raw bits, plane by plane.
    raw = synth.fits.getdata(analysis[2], "FLAGS").astype(np.int64)
    by = {p["name"]: p for p in d["flags"]["planes"]}
    assert d["flags"]["available"] and len(by) == len(synth.PLANES)
    for name, bit in synth.PLANES.items():
        m = (raw & (1 << bit)) != 0
        p = by[name]
        assert (p["bit"], p["n_set"], p["n_in_aperture"], p["n_in_annulus"]) == (1 << bit, m.sum(), (m & ap).sum(), (m & sky).sum())
        assert np.array_equal(overlays.decode_runs(p["runs"], (29, 29)), m)
    assert by["SOURCE"]["n_in_aperture"] > 0 and by["HOT"]["n_in_aperture"] == 0       # the generator keeps pipeline-rejecting planes off the target
    assert by["HOT"]["role"] == "reject" and by["DICHROIC"]["role"] == "warning" and by["SOURCE"]["role"] == "other"
    assert by["SOURCE"]["meaning"] == overlays.NO_MEANING and by["SOURCE"]["pipeline_definition"] == "synthetic flag plane SOURCE"


def test_the_existing_pixel_response_is_unchanged(analysis):
    aid, _, _ = analysis
    e = client.get(f"/explore/pixels/{aid}/epoch/SYN_1").json()
    assert set(e) == {"kind", "unit", "shape", "image", "masked", "x", "y", "aperture_radius_px", "sky_annulus_px", "pixel_arcsec", "origin", "meta"}


def test_a_file_that_changed_or_vanished_hides_the_planes_not_the_variance(analysis):
    aid, _, path = analysis
    data = bytearray(path.read_bytes())
    data[-1] ^= 0xFF
    path.write_bytes(bytes(data))                                           # the checksum no longer matches the provenance
    d = client.get(f"/explore/pixels/{aid}/epoch/SYN_1/overlays").json()
    assert d["flags"]["available"] is False and d["flags"]["planes"] == [] and "SHA-256" in d["flags"]["message"]
    assert d["uncertainty"]["available"] is True
    path.unlink()
    assert client.get(f"/explore/pixels/{aid}/epoch/SYN_1/overlays").json()["flags"]["available"] is False


def test_routes_validate_ids(analysis):
    aid, _, _ = analysis
    assert client.get(f"/explore/pixels/{aid}/epoch/nope/overlays").status_code == 404
    assert client.get("/explore/pixels/NOT-AN-ID/epoch/SYN_1/overlays").status_code == 422
    assert client.get(f"/explore/pixels/{aid}/epoch/a%20b/overlays").status_code == 422
    assert client.get("/explore/pixels/ffffffffffffffff/epoch/SYN_1/overlays").status_code == 404


def test_overlays_do_not_change_what_the_quality_rules_decide(analysis):
    aid, ep, _ = analysis
    before = (ep.usable, [i.code for i in ep.issues], dict(ep.flag_counts), ep.bad.copy())
    client.get(f"/explore/pixels/{aid}/epoch/SYN_1/overlays")
    assert (ep.usable, [i.code for i in ep.issues], dict(ep.flag_counts)) == before[:3] and np.array_equal(ep.bad, before[3])


# ---------- contract with api.ts (same reader as test_api_contracts) ----------

# The app's OpenAPI document.
def _spec():
    return app.openapi()


PAIRS = {"api.ts": {"OverlayGeometry": "OverlayGeometry", "UncertaintyMap": "UncertaintyMap", "FlagPlaneOverlay": "FlagPlaneOverlay",
                    "FlagOverlays": "FlagOverlays", "EpochOverlays": "EpochOverlays"}}


def test_typescript_types_match_the_overlay_models():
    spec = _spec()
    problems = [p for ts, py in PAIRS["api.ts"].items() for p in contracts.compare("api.ts", ts, py, spec)]
    assert problems == []
    ifaces, _ = contracts.parse_ts((contracts.SRC / "api.ts").read_text())
    assert set(PAIRS["api.ts"]) <= set(ifaces)


def test_every_number_that_can_be_non_finite_is_nullable_or_guarded():
    spec = _spec()
    names = [n for n in PAIRS["api.ts"].values()]
    for n in names:
        sch = contracts.model(spec, n)
        for pname, ps in (sch.get("properties") or {}).items():
            for hit in contracts._non_nullable_floats(spec, ps, pname):
                top = hit.split("[")[0].split(".")[0]
                # a non-nullable float is allowed only where the model rejects NaN/inf (allow_inf_nan=False)
                info = getattr(overlays, n).model_fields[top]
                ad = TypeAdapter(info.rebuild_annotation())
                for bad in (math.nan, math.inf):
                    with pytest.raises(Exception):
                        ad.validate_python((bad, bad) if top == "sky_annulus_px" else bad)
    # and the nullable ones reject it as well, so a bad value is a server error, never invalid JSON
    for fld in ("x", "y"):
        with pytest.raises(Exception):
            overlays.OverlayGeometry(x=math.nan, y=1.0, aperture_radius_px=2.0, sky_annulus_px=(4.0, 7.0), n_aperture_px=0, n_annulus_px=0,
                                     aperture_runs=[], annulus_runs=[])


def test_the_new_route_is_modelled_so_the_legacy_inventory_does_not_change():
    ops = api.app.openapi()["paths"]["/explore/pixels/{aid}/epoch/{obs_id}/overlays"]["get"]
    assert ops["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith("/EpochOverlays")

"""The stored example of "Find moving objects": the known asteroid (216) Kleopatra in seven stored cutouts (hipparchus/mover_example.py)."""
import json

import pytest

from hipparchus import archive, cutouts, mover_example


def test_the_example_definition_names_seven_exposures_with_stored_horizons_positions():
    d = mover_example.definition()
    assert d["object"] == "(216) Kleopatra" and d["size_deg"] == cutouts.DEFAULT_SIZE_DEG
    assert len(d["exposures"]) == 7 and len({e["obs_id"] for e in d["exposures"]}) == 7
    for e in d["exposures"]:
        assert e["detector"] == d["detector"] and -90 < e["horizons_dec"] < 90
        assert e["cache_file"] == f"{cutouts._key(e['access_url'], d['ra'], d['dec'], d['size_deg'])}.fits"
    man = json.loads((archive.DATA_DIR.parent / "deploy" / "cutouts_manifest.json").read_text())
    assert set(mover_example.cutout_files()) <= set(man["files"]) and man["presets"]["kleopatra_example"] == 7


def test_the_tracked_listing_of_the_example_position_holds_only_the_seven_stored_exposures():
    d = mover_example.definition()
    m = json.loads(archive._manifest_path(d["ra"], d["dec"]).read_text())
    assert {o["obs_id"] for o in m["observations"]} == {e["obs_id"] for e in d["exposures"]} and "trimmed_to" in m


def test_without_the_stored_cutouts_the_example_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(cutouts, "CACHE_DIR", tmp_path)
    r = mover_example.search()
    assert r["status"] == "unavailable" and r["tracks"] == [] and "not on this server" in r["reason"]


def test_the_stored_cutouts_give_one_track_that_follows_kleopatra():
    if not all((cutouts.CACHE_DIR / n).exists() for n in mover_example.cutout_files()):
        pytest.skip("the seven stored cutouts are not in this cache (they are baked into the Space image)")
    r = mover_example.search()
    assert r["status"] == "ok" and r["n_frames"] == 7 and len(r["tracks"]) == 1 and r["shape"]
    t = r["tracks"][0]
    assert t["n_visits"] >= 3 and 4.0 < t["speed_arcsec_per_hour"] < 5.5 and len(t["frames"]) == 7
    assert t["match"]["status"] == "matched" and t["match"]["name"] == "(216) Kleopatra" and t["match"]["separation_arcsec"] < 2.0


# The Space opens the example through its own route, never through /analyze: it must not depend on the archive, on the server mode or on a network.
def _client():
    from fastapi.testclient import TestClient
    from hipparchus.api import app
    return TestClient(app)


# True when every cutout of the example is already in the cache.
def _stored() -> bool:
    return all((cutouts.CACHE_DIR / n).exists() for n in mover_example.cutout_files())


@pytest.mark.parametrize("mode", ["public_stored_only", "live_space", "dev"])
def test_the_example_analysis_is_built_from_the_seven_stored_frames_in_every_server_mode(mode, monkeypatch):
    if not _stored():
        pytest.skip("the seven stored cutouts are not in this cache (they are baked into the Space image)")
    # Network stand-in that fails the test if it is called.
    def no_network(*a, **k):
        raise AssertionError("the example must never query the archive or download a file")
    monkeypatch.setattr(archive.httpx, "get", no_network)
    monkeypatch.setattr(cutouts.httpx, "stream", no_network, raising=False)
    monkeypatch.setattr(archive, "OFFLINE", mode == "public_stored_only")
    monkeypatch.setattr(archive, "PUBLIC_STORED_ONLY", mode == "public_stored_only")
    r = _client().get("/explore/mover_example/analysis")
    assert r.status_code == 200
    a = r.json()
    d = mover_example.definition()
    assert len(a["epochs"]) == 7 and not a["failed_downloads"] and a["archive_status"] == "cached"
    assert a["stored_example"]["name"] == d["object"] and (a["ra"], a["dec"], a["detector"]) == (d["ra"], d["dec"], d["detector"])
    assert {e["obs_id"] for e in a["epochs"]} == {e["obs_id"] for e in d["exposures"]}
    m = _client().get("/explore/mover_example").json()   # the track the page draws on these frames (the finder keeps the OUTLIER plane, as in the validation)
    assert m["status"] == "ok" and m["n_frames"] == 7 and m["tracks"] and m["tracks"][0]["match"]["status"] == "matched"
    assert (m["ra"], m["dec"], m["detector"]) == (a["ra"], a["dec"], a["detector"])
    assert _client().get("/explore/mover_example/analysis").json()["analysis_id"] == a["analysis_id"]   # asked again: the same stored answer


def test_a_missing_stored_cutout_is_refused_plainly_and_nothing_is_downloaded(tmp_path, monkeypatch):
    # Network stand-in that fails the test if it is called.
    def no_network(*a, **k):
        raise AssertionError("nothing may be downloaded")
    monkeypatch.setattr(archive.httpx, "get", no_network)
    monkeypatch.setattr(cutouts, "CACHE_DIR", tmp_path)
    r = _client().get("/explore/mover_example/analysis")
    assert r.status_code == 503 and r.json()["code"] == "example_unavailable" and "not available on this server" in r.json()["detail"]
    assert mover_example.missing_cutouts() and len(mover_example.missing_cutouts()) == 7

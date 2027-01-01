"""Field of view of the image series (official consideration P4): parsing, key separation, stored-only refusal, the guard allow-list, the byte accounting.

No network: the fail-closed guard (network_guard.py) is installed for every test here, and a test that could reach a download proves it did not (ATTEMPTS stays empty).
"""

import hashlib
import json
import shutil
from pathlib import Path

import httpx
import network_guard as G
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api, archive, compare, cutouts, fov
from hipparchus import budget as B
from hipparchus.fov import FovError, parse_fov
from hipparchus.guard import ALLOWED_PARAMS, PublicGuard, Settings, validate_query

ROOT = Path(__file__).resolve().parents[2]
RW = {"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}
LISTING = ROOT / "data" / "manifests" / "obs_76.9560_+30.4010.json"
URL = "https://irsa.example.invalid/a.fits"


# Install the network guard for every test and fail the test if anything tried to go online.
@pytest.fixture(autouse=True)
def no_network():
    G.install(); G.ATTEMPTS.clear()
    yield
    attempts = list(G.ATTEMPTS)
    G.uninstall()
    assert attempts == [], f"a test of the field of view attempted network access: {attempts}"


@pytest.fixture
def client():
    return TestClient(api.app)


@pytest.fixture
def stored_only(tmp_path, monkeypatch):
    """An offline server (the stored-only situation): the RW Aur listing is stored, no cutout of any size is."""
    runtime = tmp_path / "manifests"; runtime.mkdir()
    shutil.copy(LISTING, runtime / LISTING.name)
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", runtime)
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(cutouts, "OFFLINE", True)
    monkeypatch.setattr(cutouts, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(api, "_RESULTS", {})
    # Fail loudly if any HTTP call is made.
    def boom(*a, **k):
        raise AssertionError("an outbound HTTP request was attempted")
    monkeypatch.setattr(httpx, "get", boom); monkeypatch.setattr(httpx, "stream", boom)
    return tmp_path


# ---------------------------------------------------------------- the parser

def test_absent_is_the_default_and_the_default_is_the_stored_size():
    d = parse_fov(None)
    assert d.is_default and d.arcmin == 3.0 and d.size_deg == cutouts.DEFAULT_SIZE_DEG
    assert fov.DEFAULT_FOV_ARCMIN / 60 == pytest.approx(cutouts.DEFAULT_SIZE_DEG, abs=1e-12)
    for same in ("3", "3.0", " 3 ", "3,0", 3, 3.0, "03"):
        assert parse_fov(same) is fov.DEFAULT, same            # the stored request, whichever way it is written


@pytest.mark.parametrize("raw,arcmin,size", [("2", 2.0, 0.033333), ("6.5", 6.5, 0.108333), ("12", 12.0, 0.2), ("5.1", 5.1, 0.085), ("4.", 4.0, 0.066667)])
def test_valid_fields_give_the_size_the_cutout_is_requested_with(raw, arcmin, size):
    f = parse_fov(raw)
    assert f.arcmin == arcmin and f.size_deg == pytest.approx(size, abs=1e-6) and not f.is_default
    assert f.pixel_ratio == pytest.approx((arcmin / 3) ** 2)


@pytest.mark.parametrize("raw,part", [
    ("", "not a number"), ("abc", "not a number"), ("nan", "not a number"), ("inf", "not a number"), ("1e1", "not a number"), ("1_0", "not a number"),
    ("３", "not a number"), ("3 arcmin", "not a number"), ("0x3", "not a number"), ("--3", "not a number"), ("9" * 40, "not a number"),
    ("1.9", "outside the accepted range 2 to 12"), ("12.1", "outside the accepted range 2 to 12"), ("0", "outside"), ("-3", "outside"), ("1000", "outside"),
    ("3.05", "multiple of 0.1"), ("6.123456", "multiple of 0.1"), ("2.0000001", "multiple of 0.1")])
def test_invalid_fields_are_refused_with_a_precise_message(raw, part):
    with pytest.raises(FovError, match=part):
        parse_fov(raw)


def test_a_boolean_or_a_list_is_not_a_field():
    for bad in (True, ["3"], {"a": 1}):
        with pytest.raises(FovError):
            parse_fov(bad)


def test_the_minimum_leaves_room_for_the_sky_annulus_and_the_maximum_is_the_documented_one():
    pixel = 6.15                                                   # api_explore.NATIVE_PIXEL_ARCSEC
    assert fov.MIN_FOV_ARCMIN * 60 / 2 / pixel > compare.SKY_OUTER + 1, "the smallest field must contain the whole sky annulus plus a margin"
    assert 1.0 * 60 / 2 / pixel < compare.SKY_OUTER, "1 arcmin would not (this is why the minimum is 2)"
    assert (fov.MIN_FOV_ARCMIN, fov.MAX_FOV_ARCMIN, fov.STEP_ARCMIN) == (2.0, 12.0, 0.1)


# ---------------------------------------------------------------- keys: two sizes never collide

def test_the_default_cutout_key_is_the_one_every_stored_file_was_written_under():
    legacy = hashlib.sha256(f"{URL}|{RW['ra']:.6f}|{RW['dec']:.6f}|0.0500".encode()).hexdigest()[:24]
    assert cutouts._key(URL, RW["ra"], RW["dec"], parse_fov("3").size_deg) == legacy == cutouts._key(URL, RW["ra"], RW["dec"], cutouts.DEFAULT_SIZE_DEG)


def test_every_accepted_field_has_its_own_cutout_key():
    values = [round(2.0 + 0.1 * i, 1) for i in range(101)]
    assert values[-1] == 12.0
    keys = {cutouts._key(URL, RW["ra"], RW["dec"], parse_fov(str(v)).size_deg) for v in values}
    assert len(keys) == len(values), "two different fields must never share a stored cutout"


def test_a_cutout_stored_at_one_size_is_never_served_for_another(tmp_path):
    a, b = parse_fov("6"), parse_fov("6.1")
    key = cutouts._key(URL, 1.0, 2.0, a.size_deg)
    data = b"SIMPLE  = T" + b"0" * 50
    (tmp_path / f"{key}.fits").write_bytes(data)
    (tmp_path / f"{key}.json").write_text(json.dumps({"url": "u", "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}))
    assert cutouts.is_cached(URL, 1.0, 2.0, a.size_deg, cache_dir=tmp_path)
    for other in (b.size_deg, cutouts.DEFAULT_SIZE_DEG, parse_fov("12").size_deg):
        assert not cutouts.is_cached(URL, 1.0, 2.0, other, cache_dir=tmp_path)
        with pytest.raises(FileNotFoundError):
            cutouts.fetch(URL, 1.0, 2.0, other, offline=True, cache_dir=tmp_path)
    assert cutouts.fetch(URL, 1.0, 2.0, a.size_deg, offline=True, cache_dir=tmp_path)["cached"] is True


def test_the_archive_request_carries_the_size_of_the_field(tmp_path, monkeypatch):
    seen = []
    # Fake streaming response that delivers a tiny file.
    class Resp:
        request = type("R", (), {"url": "https://irsa.example.invalid/x"})()
        def raise_for_status(self): pass
        def iter_bytes(self): yield b"SIMPLE" + b"0" * 10
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(httpx, "stream", lambda method, url, params=None, **k: seen.append(params) or Resp())
    for text in ("3", "5.1", "12"):
        cutouts.fetch(URL, 1.0, 2.0, parse_fov(text).size_deg, offline=False, cache_dir=tmp_path)
    assert [p["size"] for p in seen] == ["0.05", "0.085", "0.2"]


# ---------------------------------------------------------------- the API: results are keyed by the field

# A stand-in for the analysis that records which field size it was asked for.
def _fake_analyze(calls):
    def analyze(ra, dec, detector, limit, wavelength_source=None, **kw):
        calls.append(kw.get("size", "default"))
        size = kw.get("size", cutouts.DEFAULT_SIZE_DEG)
        return {"archive_status": "live", "comparisons": [], "null_tests": [], "failed_downloads": [], "marker": size,
                **({"fov_arcmin": round(size * 60, 1)} if "size" in kw else {})}
    return analyze


def test_two_fields_never_share_a_stored_result(client, monkeypatch):
    calls = []
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(api, "analyze", _fake_analyze(calls))
    p = {"ra": 20, "dec": 30, "detector": "SPHEREx-D1"}
    d1 = client.get("/analyze", params=p).json()
    d1b = client.get("/analyze", params={**p, "fov_arcmin": "3"}).json()
    f6 = client.get("/analyze", params={**p, "fov_arcmin": "6"}).json()
    f65 = client.get("/analyze", params={**p, "fov_arcmin": "6.5"}).json()
    f6b = client.get("/analyze", params={**p, "fov_arcmin": "6"}).json()
    assert calls == ["default", 0.1, 0.108333], "the explicit default and the absent parameter share one result; each other field computes once"
    assert d1b["analysis_id"] == d1["analysis_id"] and f6b["analysis_id"] == f6["analysis_id"]
    assert len({d1["analysis_id"], f6["analysis_id"], f65["analysis_id"]}) == 3
    assert "fov_arcmin" not in d1 and f6["fov_arcmin"] == 6.0 and f65["fov_arcmin"] == 6.5
    assert d1["config"]["cutout_size_deg"] == cutouts.DEFAULT_SIZE_DEG and f6["config"]["cutout_size_deg"] == 0.1 and f65["config"]["cutout_size_deg"] == pytest.approx(0.108333)
    # the evidence of each analysis states its own field
    assert client.get(f"/analysis/{f65['analysis_id']}/evidence.json").json()["config"]["cutout_size_deg"] == pytest.approx(0.108333)


def test_the_request_key_of_a_default_analysis_is_unchanged(client, monkeypatch):
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(api, "analyze", _fake_analyze([]))
    client.get("/analyze", params={"ra": 20, "dec": 30, "detector": "SPHEREx-D1"})
    assert [v["request"] for v in api._RESULTS.values()] == [(20.0, 30.0, "SPHEREx-D1", None, "wcs")]


@pytest.mark.parametrize("value,part", [("1", "outside"), ("13", "outside"), ("abc", "not a number"), ("6.05", "multiple of 0.1"), ("", "not a number")])
def test_the_api_refuses_a_bad_field_with_422_and_the_message(client, value, part):
    for path, extra in (("/analyze", {"detector": "SPHEREx-D1"}), ("/observations", {}), ("/position", {})):
        params = {"ra": 20, "dec": 30, **extra, "fov_arcmin": value}
        r = client.get(path, params=params)
        assert r.status_code == 422 and part in json.dumps(r.json()), (path, r.text)


def test_the_field_limits_endpoint_tells_the_page_what_it_may_ask(client, stored_only):
    d = client.get("/fov").json()
    assert d == {"default_arcmin": 3.0, "min_arcmin": 2.0, "max_arcmin": 12.0, "step_arcmin": 0.1, "stored_arcmin": [3.0], "stored_only": True, "non_default_needs_live": True, "classroom": False}


# ---------------------------------------------------------------- stored-only: unavailable, nothing downloaded, nothing attempted

def test_stored_only_refuses_a_non_default_field_as_unavailable_without_any_attempt(client, stored_only):
    for text in ("6", "2", "12", "3.1"):
        r = client.get("/analyze", params={**RW, "fov_arcmin": text})
        assert r.status_code == 503, text
        msg = r.json()["detail"]
        assert f"{float(text):g} arcmin" in msg and "needs a live archive request" in msg and "nothing was downloaded" in msg and "default 3 arcmin" in msg
    assert not list((stored_only / "cache").glob("*")) if (stored_only / "cache").exists() else True
    assert G.ATTEMPTS == []                                                           # (the autouse fixture asserts it again at teardown)


def test_stored_only_does_not_fall_back_to_the_default_size(client, stored_only):
    # The default request is not refused with the field message: it keeps the behaviour it always had (here: no stored cutout, so every epoch fails to load).
    r = client.get("/analyze", params=RW)
    assert r.status_code == 200 and "fov_arcmin" not in r.json() and r.json()["n_epochs"] == 0
    r = client.get("/analyze", params={**RW, "fov_arcmin": "3"})
    assert r.status_code == 200 and r.json()["n_epochs"] == 0
    # and a refused field is not remembered as a result
    assert client.get("/analyze", params={**RW, "fov_arcmin": "6"}).status_code == 503
    assert all(v["request"][-1] != 6.0 for v in api._RESULTS.values())


def test_stored_only_in_public_mode_says_so(client, stored_only, monkeypatch):
    monkeypatch.setattr(archive, "PUBLIC_STORED_ONLY", True)
    assert "This public server is stored-only" in client.get("/analyze", params={**RW, "fov_arcmin": "6"}).json()["detail"]


def test_an_offline_server_that_does_hold_verified_cutouts_of_that_size_uses_them_and_only_them(client, stored_only, monkeypatch):
    # An operator who stored 6 arcmin cutouts really has them: the check looks for verified files of EXACTLY that size, never for "any size".
    listing = json.loads(LISTING.read_text())
    first = [o for o in listing["observations"] if o["detector"] == RW["detector"]][0]
    size = parse_fov("6").size_deg
    key = cutouts._key(first["access_url"], RW["ra"], RW["dec"], size)
    cache = stored_only / "cache"; cache.mkdir(exist_ok=True)
    data = b"SIMPLE  = T" + b"0" * 20
    (cache / f"{key}.fits").write_bytes(data)
    (cache / f"{key}.json").write_text(json.dumps({"url": "u", "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}))
    r = client.get("/analyze", params={**RW, "fov_arcmin": "6"})
    assert r.status_code == 200 and r.json()["fov_arcmin"] == 6.0          # not refused as unavailable: the file exists (it is not a valid cutout, so the epoch fails to load)
    assert r.json()["n_epochs"] == 0 and len(r.json()["failed_downloads"]) >= 1
    assert client.get("/analyze", params={**RW, "fov_arcmin": "6.1"}).status_code == 503       # another size: not served from the 6 arcmin file


def test_observations_listing_is_the_same_for_every_field_and_says_what_cannot_be_served(client, stored_only):
    base = client.get("/observations", params={"ra": RW["ra"], "dec": RW["dec"]}).json()
    assert "fov" not in base
    for text in ("3", "3.0"):
        assert client.get("/observations", params={"ra": RW["ra"], "dec": RW["dec"], "fov_arcmin": text}).json() == base
    big = client.get("/observations", params={"ra": RW["ra"], "dec": RW["dec"], "fov_arcmin": "8"}).json()
    block = big.pop("fov")
    assert big == base, "the listing is a position search: byte-for-byte the same listing whatever the field"
    assert block["fov_arcmin"] == 8.0 and block["cutouts_available"] is False and "needs a live archive request" in block["message"]


def test_observations_in_live_mode_only_announces_the_download(client, monkeypatch, tmp_path):
    monkeypatch.setattr(archive, "OFFLINE", False); monkeypatch.setattr(cutouts, "OFFLINE", False)
    monkeypatch.setattr(api.archive, "query", lambda ra, dec: {"archive_status": "live", "errors": [], "sources": [], "observations": []})
    b = client.get("/observations", params={"ra": 1, "dec": 2, "fov_arcmin": "8"}).json()
    assert b["fov"]["cutouts_available"] is True and "downloaded from the archive when you analyse" in b["fov"]["message"]


# ---------------------------------------------------------------- position: the cutout warnings follow the field

def test_position_warnings_use_the_chosen_field(client):
    off = ("08h55m10.831s", "-7d14m42.53s")                                       # the official WISE 0855 coordinates, 126 arcsec from the preset
    codes = lambda **x: {w["code"] for w in client.get("/position", params={"ra": off[0], "dec": off[1], **x}).json()["warnings"]}
    assert "OFF_CUTOUT" in codes() and "OFF_CUTOUT" in codes(fov_arcmin="3") and "OFF_CUTOUT" in codes(fov_arcmin="3.0")
    wide = client.get("/position", params={"ra": off[0], "dec": off[1], "fov_arcmin": "6"}).json()
    assert "OFF_CUTOUT" not in {w["code"] for w in wide["warnings"]} and wide["cutout"] == {"size_arcsec": 360.0, "half_width_arcsec": 180.0}
    assert client.get("/position", params={"ra": off[0], "dec": off[1]}).json()["cutout"] == {"size_arcsec": 180.0, "half_width_arcsec": 90.0}


# ---------------------------------------------------------------- the public guard

def test_the_allow_list_gained_exactly_the_field_and_unknown_parameters_are_still_refused():
    # RULE CHANGE (owner, final order 2): "Go back to 2010" added one route, "wise", with exactly these four names. The list stays exact.
    assert ALLOWED_PARAMS == {"analyze": {"ra", "dec", "detector", "limit", "wavelength_source", "fov_arcmin", "progress_id"}, "search": {"ra", "dec", "fov_arcmin"},
                              "wise": {"ra", "dec", "fov_arcmin", "progress_id"}}
    for unknown in ("limit=2", "detector=SPHEREx-D1", "size=0.1", "pm_ra=1"):
        err, _ = validate_query("wise", f"ra=1&dec=2&{unknown}", 8)
        assert err and err.startswith("Unknown parameter"), unknown
    base = "ra=1&dec=2&detector=SPHEREx-D1"
    for unknown in ("fov=6", "size=0.1", "fov_arcmin2=6", "FOV_ARCMIN=6", "fov_arcmin_=6", "cutout_size_deg=0.1", "fov-arcmin=6", "view=analysis", "embed=1", "pm_ra=1"):
        err, _ = validate_query("analyze", f"{base}&{unknown}", 8)
        assert err and err.startswith("Unknown parameter"), unknown
        err, _ = validate_query("search", f"ra=1&dec=2&{unknown}", 8)
        assert err and err.startswith("Unknown parameter"), unknown
    assert validate_query("analyze", f"{base}&fov_arcmin=6", 8)[0] is None
    assert validate_query("search", "ra=1&dec=2&fov_arcmin=6.5", 8)[0] is None
    assert validate_query("analyze", f"{base}&fov_arcmin=6&fov_arcmin=7", 8)[0] == "Parameter 'fov_arcmin' given twice."
    for bad, part in (("1", "outside"), ("13", "outside"), ("x", "not a number"), ("", "not a number"), ("6.05", "multiple of 0.1"), ("1e1", "not a number")):
        err, _ = validate_query("analyze", f"{base}&fov_arcmin={bad}", 8)
        assert err and part in err, bad


# The public guard around a tiny app, with generous limits; returns the client, the calls the app saw and the live budget.
def _guarded(tmp_path, **settings):
    inner = FastAPI(); seen = []

    @inner.get("/api/analyze")
    async def analyze(ra: float, dec: float, detector: str, limit: int | None = None, fov_arcmin: str | None = None):
        seen.append((limit, fov_arcmin)); return {"ok": True}

    @inner.get("/api/observations")
    async def obs(ra: float, dec: float, fov_arcmin: str | None = None):
        seen.append(("search", fov_arcmin)); return {"ok": True}
    s = Settings(); s.rates = {"analyze": (1000, 60), "search": (1000, 60), "other": (1000, 60)}; s.max_analyses = 50
    budget = B.LiveBudget(tmp_path / "live.json", **settings)
    return TestClient(PublicGuard(inner, s, budget=budget, presets=[(RW["ra"], RW["dec"], RW["detector"])]), headers={"x-forwarded-for": "1.2.3.4"}), seen, budget


def test_guard_rejects_unknown_parameters_and_bad_fields_before_the_app(tmp_path):
    c, seen, _ = _guarded(tmp_path)
    assert c.get("/api/analyze", params={**RW, "size": "0.1"}).status_code == 422
    assert c.get("/api/analyze", params={**RW, "fov_arcmin": "99"}).status_code == 422
    assert c.get("/api/observations", params={"ra": 1, "dec": 2, "fov": "6"}).status_code == 422
    assert seen == []


def test_a_non_default_field_of_a_preset_is_charged_and_limited_like_a_live_request(tmp_path):
    c, seen, budget = _guarded(tmp_path, live_limit=4)
    assert c.get("/api/analyze", params=RW).status_code == 200                       # the stored analysis: free, the public epoch cap only
    assert c.get("/api/analyze", params={**RW, "fov_arcmin": "3"}).status_code == 200  # explicitly the default: still the stored analysis
    assert budget.snapshot()["analyses"] == 0 and seen[0][0] == Settings().max_epochs
    assert c.get("/api/analyze", params={**RW, "fov_arcmin": "6"}).status_code == 200
    assert budget.snapshot()["analyses"] == 1, "a field that needs a download is charged as an analysis"
    assert seen[-1] == (4, "6"), "and limited to the live epoch cap"
    assert c.get("/api/analyze", params={**RW, "fov_arcmin": "6", "limit": "5"}).status_code == 422
    assert c.get("/api/observations", params={"ra": RW["ra"], "dec": RW["dec"], "fov_arcmin": "6"}).status_code == 200
    assert budget.snapshot()["searches"] == 0, "a listing does not depend on the field: a stored position stays free"


# ---------------------------------------------------------------- live mode: the bytes of a larger field are charged as received

def test_a_larger_field_is_charged_in_bytes_as_received_and_the_cap_still_stops_it(tmp_path, monkeypatch):
    b = B.LiveBudget(tmp_path / "s" / "b.json", max_bytes=100 * 1024 ** 2)
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
    # A fake streaming response that delivers the given number of bytes.
    def stream(sizes):
        class Resp:
            request = type("R", (), {"url": "https://irsa.example.invalid/x"})()
            def raise_for_status(self): pass
            def iter_bytes(self_inner):
                yield b"SIMPLE" + b"0" * (sizes - 6)
            def __enter__(self_inner): return self_inner
            def __exit__(self_inner, *a): return False
        return Resp()
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: stream(5000))
    cutouts.fetch(URL, 1.0, 2.0, parse_fov("3").size_deg, offline=False, cache_dir=tmp_path / "c")
    assert b.snapshot()["bytes"] == 5000
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: stream(80_000))          # what a larger field would deliver: charged what was received, not a flat rate
    cutouts.fetch(URL, 1.0, 2.0, parse_fov("12").size_deg, offline=False, cache_dir=tmp_path / "c")
    assert b.snapshot()["bytes"] == 85_000
    monkeypatch.setattr(cutouts, "MAX_BYTES", 2000)                              # the per-file hard stop applies to every field
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: stream(80_000))
    with pytest.raises(RuntimeError):
        cutouts.fetch(URL, 1.0, 2.0, parse_fov("8").size_deg, offline=False, cache_dir=tmp_path / "c", retries=0)


# ---------------------------------------------------------------- the TypeScript side says the same words (frontend/src/urlstate.ts: checkFov)

CASES = json.loads((Path(__file__).parent / "fixtures" / "fov_cases.json").read_text())["cases"]


@pytest.mark.parametrize("case", CASES, ids=[repr(c["input"])[:24] for c in CASES])
def test_shared_cases_give_the_verdict_and_the_words_the_page_expects(case):
    if case["ok"]:
        assert parse_fov(case["input"]).arcmin == case["arcmin"]
    else:
        with pytest.raises(FovError) as e:
            parse_fov(case["input"])
        assert str(e.value) == case["message"]

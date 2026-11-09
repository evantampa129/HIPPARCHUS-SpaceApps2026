"""Audit H3 (stored progress), H4 and L2 (stable error codes, no limit for stored-only refusals, name forms) and M10 (gzip and cache headers). No network."""

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.testclient import TestClient
from hipparchus import api, api_explore, archive, errors, pipeline, progress, serve
from hipparchus.guard import PublicGuard, Settings

client = TestClient(api.app)
# A fixed 16-character analysis id used in the requests.
PID = "0123456789abcdef"
# The RW Aur preset as (RA, Dec, detector).
RW = (76.956, 30.401, "SPHEREx-D1")


# ------------------------------------------------------------------ progress of a stored result

def test_a_live_request_has_stored_false_and_no_message_and_keeps_every_old_field(monkeypatch):
    monkeypatch.setattr(progress, "_ENTRIES", {})
    progress.Tracker(PID).stage("download", n=5, downloaded=1, checked=0)
    p = progress.read(PID)
    assert p["stored"] is False and p["message"] is None
    assert {"stage", "downloaded", "checked", "n", "pairs_done", "pairs_total"} <= set(p)
    assert progress.read("f" * 16) == {"stage": "unknown", "downloaded": 0, "checked": 0, "n": 0, "pairs_done": 0, "pairs_total": 0, "stored": False, "message": None}


def test_a_stored_result_says_so_with_only_the_current_step_and_never_downloading_or_minutes(monkeypatch):
    monkeypatch.setattr(progress, "_ENTRIES", {})
    t = progress.Tracker(PID, stored=True)
    t.stage("archive")
    assert progress.read(PID)["message"] == "Loading a stored result: reading the saved list of exposures."
    t.stage("download", n=56, downloaded=56, checked=12)
    assert progress.read(PID)["message"] == "Loading a stored result: reading the saved photos, 12 of 56."
    t.stage("pairs", pairs_done=8, pairs_total=1540)
    p = progress.read(PID)
    assert p["stored"] is True and p["message"] == "Loading a stored result: comparing pairs, 8 of 1540."
    t.stage("done")
    assert progress.read(PID)["message"] is None
    for stage, extra in (("archive", {}), ("download", {"n": 3, "checked": 1}), ("pairs", {"pairs_total": 3}), ("waiting", {})):
        t.stage(stage, **extra)
        m = progress.read(PID)["message"].lower()
        assert "download" not in m and "minute" not in m and "nasa" not in m and m.startswith("loading a stored result")


def test_the_endpoint_hints_stored_for_a_preset_whose_cutouts_are_all_present(monkeypatch, tmp_path):
    monkeypatch.setattr(progress, "_ENTRIES", {})
    monkeypatch.setattr(api, "_RESULTS", {})
    seen = {}

    def fake(*a, **kw):
        seen["stored"] = kw["progress"].stored
        return {"archive_status": "live", "comparisons": [], "null_tests": [], "failed_downloads": [], "_epochs": []}
    monkeypatch.setattr(api, "analyze", fake)
    names = {"a.fits", "b.fits"}
    monkeypatch.setattr(api.cutouts, "preset_cutout_files", lambda targets, size=0.05: frozenset(names))
    monkeypatch.setattr(api.cutouts, "CACHE_DIR", tmp_path)
    q = {"ra": RW[0], "dec": RW[1], "detector": RW[2], "progress_id": PID}
    client.get("/analyze", params=q)
    assert seen["stored"] is False                       # nothing in the cache yet
    for n in names:
        (tmp_path / n).write_bytes(b"x")
    monkeypatch.setattr(api, "_RESULTS", {})
    client.get("/analyze", params=q)
    assert seen["stored"] is True
    monkeypatch.setattr(api, "_RESULTS", {})
    client.get("/analyze", params={**q, "ra": 10.0, "dec": 10.0})
    assert seen["stored"] is False                       # not a preset position
    assert client.get(f"/progress/{PID}").json()["stored"] is False


# ------------------------------------------------------------------ stable codes next to the unchanged sentences

def test_the_error_codes_are_declared_and_the_dedicated_exception_keeps_the_old_body_shape():
    app = FastAPI()
    errors.install(app)

    @app.get("/x")
    def x():
        raise errors.CodedHTTPException(503, "stored_only", "Sentence.", headers={"Retry-After": "5"})
    r = TestClient(app).get("/x")
    assert r.status_code == 503 and r.json() == {"detail": "Sentence.", "code": "stored_only"} and r.headers["retry-after"] == "5"
    with pytest.raises(AssertionError):
        errors.CodedHTTPException(500, "made_up", "x")


def test_name_lookup_disabled_on_a_stored_only_server_is_503_with_its_code_and_the_old_sentence(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(api_explore, "_fetch", lambda *a, **k: pytest.fail("no connection may be made"))
    api_explore._RESOLVE_CACHE.clear()
    r = client.get("/explore/resolve", params={"name": "Zeta Test Star"})   # RULE CHANGE: a name in the stored table is answered even here
    assert r.status_code == 503 and r.json()["code"] == "name_lookup_disabled"
    assert r.json()["detail"].startswith("Name resolution needs an outgoing request to CDS Sesame, which is disabled") and "Enter the coordinates instead." in r.json()["detail"]


def test_not_found_bad_name_and_service_down_have_codes(monkeypatch):
    import httpx
    api_explore._RESOLVE_CACHE.clear()
    monkeypatch.setattr(archive, "OFFLINE", False)
    none = '<?xml version="1.0"?><Sesame><Target><name>x</name></Target></Sesame>'

    class R:
        text, status_code, url, content = none, 200, "https://cds.unistra.fr/x", none.encode()
    monkeypatch.setattr(api_explore, "_fetch", lambda *a, **k: R())
    r = client.get("/explore/resolve", params={"name": "nothing here"})
    assert (r.status_code, r.json()["code"]) == (404, "not_found")
    assert client.get("/explore/resolve", params={"name": "<b>"}).json()["code"] == "bad_name"

    def boom(*a, **k):
        raise httpx.ConnectTimeout("slow")
    monkeypatch.setattr(api_explore, "_fetch", boom)
    # RULE CHANGE: "RW Aur" is now in the local name table and still resolves when the network is down, so the outage case uses a name that is not in the table.
    r = client.get("/explore/resolve", params={"name": "Zeta Test Star"})
    assert (r.status_code, r.json()["code"]) == (504, "name_service_down")


def test_a_non_stored_position_on_a_stored_only_server_is_503_stored_only(monkeypatch):
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(archive, "PUBLIC_STORED_ONLY", True)
    monkeypatch.setattr(archive, "OFFLINE_MESSAGE", "Live archive access is disabled on this public server: only the stored targets are available.")
    monkeypatch.setattr(api, "analyze", lambda *a, **k: {"archive_status": "unavailable"})
    r = client.get("/analyze", params={"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1"})
    assert r.status_code == 503 and r.json()["code"] == "stored_only" and "only the stored targets" in r.json()["detail"]
    monkeypatch.setattr(archive, "PUBLIC_STORED_ONLY", False)
    r = client.get("/analyze", params={"ra": 10.0, "dec": 11.0, "detector": "SPHEREx-D1"})
    assert r.json()["code"] == "offline"


def test_archive_down_when_online_and_nothing_is_cached(monkeypatch):
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(archive, "OFFLINE", False)
    monkeypatch.setattr(api, "analyze", lambda *a, **k: {"archive_status": "unavailable"})
    r = client.get("/analyze", params={"ra": 10.0, "dec": 12.0, "detector": "SPHEREx-D1"})
    assert r.status_code == 503 and r.json()["code"] == "archive_down" and r.json()["detail"].startswith("The IRSA archive could not be reached")


# Build a guard around a dummy app with analyze and observations routes, with a given hourly limit.
def _guarded(stored_only, per_hour=2):
    inner = FastAPI()

    @inner.get("/api/analyze")
    async def analyze(ra: float, dec: float, detector: str):
        return JSONResponse({"detail": "Live archive access is disabled on this public server.", "code": "stored_only"}, status_code=503)

    @inner.get("/api/observations")
    async def observations(ra: float, dec: float):
        return {"observations": []}
    s = Settings()
    s.rates = {"analyze": (per_hour, 3600), "search": (per_hour, 3600), "other": (1000, 60)}
    s.max_analyses = 50
    return TestClient(PublicGuard(inner, s, presets=[RW], stored_only=stored_only), headers={"x-forwarded-for": "9.9.9.9"})


def test_refusals_of_a_stored_only_server_never_use_up_the_live_limit_L2():
    c = _guarded(stored_only=True)
    for i in range(8):
        r = c.get("/api/analyze", params={"ra": 10.0 + i, "dec": 10.0, "detector": "SPHEREx-D1"})
        assert r.status_code == 503 and r.json()["code"] == "stored_only"
        assert c.get("/api/observations", params={"ra": 10.0 + i, "dec": 10.0}).status_code == 200


def test_a_live_server_still_limits_live_analyses_and_the_429_has_a_code():
    c = _guarded(stored_only=False)
    codes = [c.get("/api/analyze", params={"ra": 10.0 + i, "dec": 10.0, "detector": "SPHEREx-D1"}) for i in range(4)]
    assert [r.status_code for r in codes] == [503, 503, 429, 429]
    assert codes[2].json()["code"] == "rate_limited" and "limit of live analyses" in codes[2].json()["detail"]


def test_the_guards_other_refusals_have_codes():
    c = _guarded(stored_only=False)
    assert c.post("/api/analyze").json()["code"] == "read_only"
    assert c.get("/api/analyze", params={"ra": 1, "dec": 2, "detector": "bad"}).json()["code"] == "bad_request"


# ------------------------------------------------------------------ names: case, spaces, Greek letters, catalogue numbers

@pytest.mark.parametrize("typed,sent", [
    ("alpha Lyr", "alf Lyr"), ("α Lyr", "alf Lyr"), ("alf  Lyr", "alf Lyr"), ("ALPHA  lyr", "alf lyr"), ("ε Indi", "eps Indi"), ("αLyr", "alf Lyr"),
    ("hd172167", "HD 172167"), ("HD  172167", "HD 172167"), ("hip 91262", "HIP 91262"), ("HIP0091262", "HIP 91262"), ("hr 7001", "HR 7001"),
    ("gaia dr3 4472832130942575872", "Gaia DR3 4472832130942575872"), ("Gaia 4472832130942575872", "Gaia DR3 4472832130942575872"),
    ("  RW   Aur ", "RW Aur"), ("Barnard's  Star", "Barnard's Star"), ("WISE 0855-0714", "WISE 0855-0714"),
])
def test_normalize_name(typed, sent):
    assert api_explore.normalize_name(typed) == sent


def test_the_forms_of_one_name_share_one_lookup_and_one_cache_entry(monkeypatch):
    api_explore._RESOLVE_CACHE.clear()
    monkeypatch.setattr(archive, "OFFLINE", False)
    sesame = ('<Sesame><Target><name>X</name><Resolver name="S=Simbad"><oname>* alf Lyr</oname><jradeg>279.234735</jradeg><jdedeg>38.783689</jdedeg>'
              '</Resolver></Target></Sesame>')
    urls = []

    class R:
        text, status_code, url, content = sesame, 200, "https://cds.unistra.fr/x", sesame.encode()
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: urls.append(url) or R())
    for typed in ("alpha Aql", "α Aql", "alf Aql", "ALF   AQL"):
        r = client.get("/explore/resolve", params={"name": typed})
        assert r.status_code == 200, typed
    assert len(urls) == 1 and urls[0].endswith("alf%20Aql")   # RULE CHANGE: alpha Lyr is Vega, now in the stored table and answered without a request
    assert client.get("/explore/resolve", params={"name": "hd172168"}).json()["query"] == "HD 172168"
    assert urls[-1].endswith("HD%20172168")
    assert client.get("/explore/resolve", params={"name": "Gaia DR3 4472832130942575872"}).status_code == 200


# ------------------------------------------------------------------ gzip and cache headers

# A small web folder (page, hashed asset, tiny stylesheet, image) served behind the gzip middleware with two API routes.
@pytest.fixture
def web(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><html>" + "x" * 3000 + "</html>")
    (tmp_path / "assets" / "main-Bm23FWTu.js").write_text("console.log(1);" * 400)
    (tmp_path / "assets" / "tiny.css").write_text("a{}")
    (tmp_path / "og.png").write_bytes(b"\x89PNG" + b"0" * 4000)
    app = FastAPI()
    app.add_middleware(serve.SelectiveGZip, minimum_size=serve.GZIP_MIN_BYTES)

    @app.get("/api/big")
    def big():
        return {"rows": ["abcdefghij"] * 500}

    @app.get("/api/small")
    def small():
        return {"ok": True}
    app.mount("/", serve.WebFiles(directory=tmp_path, html=True), name="web")
    return TestClient(app)


def _inner_app(app):
    """Follow the wrapper chain (PublicGuard, OperatorAuth ...: each keeps the app it wraps in .app) down to the FastAPI app."""
    seen = 0
    while not hasattr(app, "user_middleware"):
        assert hasattr(app, "app") and seen < 10, f"cannot find the inner app under {type(app).__name__}"
        app, seen = app.app, seen + 1
    return app


def test_the_served_app_has_the_gzip_middleware_with_a_one_kilobyte_minimum():
    mw = [m for m in _inner_app(serve.app).user_middleware if m.cls is serve.SelectiveGZip]
    assert mw and mw[0].kwargs["minimum_size"] == 1024 == serve.GZIP_MIN_BYTES


def test_the_served_app_gzips_an_answer_over_one_kilobyte_in_this_mode():
    """Behaviour, not structure: the app exactly as served here (public mode when HIPPARCHUS_PUBLIC is set, plain otherwise)."""
    c = TestClient(serve.app)
    r = c.get("/api/evidence", headers={"accept-encoding": "gzip"})
    assert r.status_code == 200
    raw_len = len(r.content)
    assert r.headers.get("content-encoding") == "gzip", f"{raw_len} bytes came back uncompressed"
    assert len(r.json()) > 0                                    # the client decoded it
    assert "content-encoding" not in c.get("/api/evidence", headers={"accept-encoding": "identity"}).headers


@pytest.mark.parametrize("public", ["1", "0"])
def test_gzip_works_in_public_and_in_non_public_mode(public, monkeypatch):
    """Reload the server module under each mode; the module is put back afterwards."""
    import importlib
    monkeypatch.setenv("HIPPARCHUS_PUBLIC", public)
    try:
        mod = importlib.reload(serve)
        assert (type(mod.app).__name__ == "PublicGuard") == (public == "1")
        r = TestClient(mod.app).get("/api/evidence", headers={"accept-encoding": "gzip"})
        assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip"
    finally:
        monkeypatch.undo()
        importlib.reload(serve)


def test_big_text_answers_are_gzipped_small_ones_and_images_are_not(web):
    r = web.get("/assets/main-Bm23FWTu.js", headers={"accept-encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip" and r.content.startswith(b"console.log(1);") and r.headers["vary"].lower().find("accept-encoding") >= 0
    assert web.get("/api/big", headers={"accept-encoding": "gzip"}).headers["content-encoding"] == "gzip"
    assert "content-encoding" not in web.get("/api/small", headers={"accept-encoding": "gzip"}).headers
    assert "content-encoding" not in web.get("/assets/tiny.css", headers={"accept-encoding": "gzip"}).headers
    assert "content-encoding" not in web.get("/og.png", headers={"accept-encoding": "gzip"}).headers
    assert "content-encoding" not in web.get("/assets/main-Bm23FWTu.js", headers={"accept-encoding": "identity"}).headers
    ranged = web.get("/assets/main-Bm23FWTu.js", headers={"accept-encoding": "gzip", "range": "bytes=0-9"})
    assert ranged.status_code == 206 and "content-encoding" not in ranged.headers and len(ranged.content) == 10
    page = web.get("/", headers={"accept-encoding": "gzip"})
    assert page.headers["content-encoding"] == "gzip" and page.content.startswith(b"<!doctype html>")   # the client decoded it


def test_hashed_assets_are_cached_for_a_year_the_page_is_revalidated(web):
    assert web.get("/assets/main-Bm23FWTu.js").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert web.get("/assets/tiny.css").headers["cache-control"] == "public, max-age=31536000, immutable"
    for path in ("/", "/index.html"):
        assert web.get(path).headers["cache-control"] == "no-cache", path
    assert web.get("/og.png").headers["cache-control"] == "public, max-age=3600"
    etag = web.get("/assets/main-Bm23FWTu.js").headers["etag"]
    again = web.get("/assets/main-Bm23FWTu.js", headers={"if-none-match": etag})
    assert again.status_code == 304 and "immutable" in again.headers["cache-control"]

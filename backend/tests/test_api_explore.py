"""Explorer endpoints, with no network: outgoing requests are replaced by fakes."""

from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api, api_explore, compare, quality

FX = Path(__file__).parent / "fixtures"
RW_AUR = (76.956, 30.401)

# We mount the router on its own app, so these tests do not depend on how api.py wires it.
app = FastAPI()
app.include_router(api_explore.router)
client = TestClient(app)

SESAME_RW = """<?xml version="1.0" encoding="UTF-8"?><Sesame><Target option="SNV"><name>RW Aur</name>
<Resolver name="S=Simbad"><oname>V* RW Aur</oname><otype>TT*</otype>
<jradeg>76.95652603458</jradeg><jdedeg>30.40143817389</jdedeg>
<pm><v>21.58</v><pmRA>7.23</pmRA><pmDE>-20.33</pmDE></pm></Resolver></Target></Sesame>"""
SESAME_NONE = """<?xml version="1.0"?><Sesame><Target><name>x</name><INFO> *** Nothing found *** </INFO></Target></Sesame>"""


# Fake HTTP response with a text, a status and a URL.
class _Fake:
    def __init__(self, text="", status=200, url="https://cds.unistra.fr/x"):
        self.text, self.status_code, self.url = text, status, url
        self.content = text.encode()


# Empty the name and sky-tile caches so tests do not see each other's answers.
@pytest.fixture(autouse=True)
def _clear_caches():
    api_explore._RESOLVE_CACHE.clear()
    api_explore._HIPS_CACHE.clear()


def test_resolver_rejects_bad_names(monkeypatch):
    monkeypatch.setattr(api_explore, "_fetch", lambda *a, **k: pytest.fail("must not reach the network"))
    assert client.get("/explore/resolve", params={"name": ""}).status_code == 422
    assert client.get("/explore/resolve", params={"name": "x" * 65}).status_code == 422
    assert client.get("/explore/resolve", params={"name": "<script>"}).status_code == 422
    assert client.get("/explore/resolve", params={"name": "a;rm -rf"}).status_code == 422


def test_resolver_parses_moves_and_caches(monkeypatch):
    # RULE CHANGE: the stored SIMBAD table is checked FIRST, so a listed name never reaches the network or the budget; this test uses a name that is not in the table.
    calls = []
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: calls.append(url) or _Fake(SESAME_RW))
    r = client.get("/explore/resolve", params={"name": "Zeta  Test Star"}).json()
    assert r["oname"] == "V* RW Aur" and r["epoch"] == 2026.0
    # 26 years of proper motion (~0.5") stays far below one 6.15" pixel.
    assert abs(r["ra"] - 76.95652603458) < 1e-3 and abs(r["dec"] - 30.40143817389) < 1e-3
    assert r["dec"] < r["dec_j2000"]  # pmDE is negative
    assert client.get("/explore/resolve", params={"name": "zeta test star"}).json()["cached"] is True
    assert len(calls) == 1


def test_proper_motion_puts_barnard_where_spherex_saw_it():
    # SIMBAD J2000 position and proper motion of Barnard's Star; the preset is the 2025.9 position.
    ra, dec = api_explore.propagate(269.45207696, 4.69336497, -801.551, 10362.394)
    assert abs(dec - 4.7667) < 0.003 and abs(ra - 269.4463) < 0.003


def test_resolver_not_found_and_outage(monkeypatch):
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: _Fake(SESAME_NONE))
    assert client.get("/explore/resolve", params={"name": "nothing here"}).status_code == 404

    # Stand-in fetch that always times out.
    def boom(url, t):
        raise httpx.ConnectTimeout("slow")
    monkeypatch.setattr(api_explore, "_fetch", boom)
    # RULE CHANGE: a name in the stored SIMBAD table (RW Aur, Vega, ...) now still resolves when the name service is down, so the outage
    # checks use a name that is not in the table; the table fallback has its own tests below.
    r = client.get("/explore/resolve", params={"name": "Zeta Test Star"})
    assert r.status_code == 504 and "RA/Dec" in r.json()["detail"]

    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: _Fake("bad", 502))
    assert client.get("/explore/resolve", params={"name": "Zeta Test Star"}).status_code == 502


def test_resolver_refuses_unknown_redirect_host(monkeypatch):
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: _Fake(SESAME_RW, url="https://evil.example/x"))
    # RULE CHANGE: RW Aur is in the stored table, so an unlisted name proves the redirect refusal.
    assert client.get("/explore/resolve", params={"name": "Zeta Test Star"}).status_code == 502


def test_hips_reports_irsa_502_honestly(monkeypatch):
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: _Fake("<html>bad gateway</html>", 502))
    d = client.get("/explore/hips").json()
    assert d["spherex_available"] is False
    sx = d["layers"][0]
    assert sx["label"] == "SPHEREx (NASA/IPAC IRSA)" and sx["status"]["http_status"] == 502
    assert "502" in sx["status"]["message"]
    assert d["judge_mode_url"].startswith("https://")
    # The channel list still comes back, from the saved copy, and says so.
    assert len(d["channels_um"]) == 102 and "saved" in d["channels_source"]


def test_hips_ok_parses_cube(monkeypatch):
    props = ("hips_order = 5\nhips_pixel_scale = 0.0035786\ndataproduct_type = cube\nhips_cube_depth = 102\n"
             "data_cube_crval3_arr = " + " ".join(str(v) for v in api_explore.SPHEREX_CHANNELS_UM_SAVED) + "\n")
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: _Fake(props))
    d = client.get("/explore/hips").json()
    assert d["spherex_available"] and d["channels_source"] == "live HiPS properties"
    sx = d["layers"][0]
    # HiPS pixels (12.9") are coarser than the native 6.15": the legend must not claim more.
    assert sx["hips_pixel_arcsec"] > d["native_pixel_arcsec"]
    assert all(layer["kind"] == "context" and "not SPHEREx" in layer["label"] for layer in d["layers"][1:])


# A real stored analysis of RW Aur built from two test cutouts.
@pytest.fixture
def analysis():
    a = quality.load(str(FX / "rwaur_d1_2025.fits"), "2025W36_1A_0233_3", *RW_AUR)
    b = quality.load(str(FX / "rwaur_d1_2026.fits"), "2026W37_1A_0234_3", *RW_AUR)
    c = compare.compare(a, b)
    c["pair_id"] = 0
    aid = "0123456789abcdef"
    full = {"ra": RW_AUR[0], "dec": RW_AUR[1], "detector": "SPHEREx-D1", "_epochs": [a, b],
            "epochs": [{"obs_id": e.obs_id, "provenance": {"obs": {"release": "DR1", "doi": "10.26131/IRSA678"},
                                                            "cutout": {"sha256": "abc"}}} for e in (a, b)],
            "comparisons": [c], "null_tests": [], "refused_pairs": {}}
    with api._LOCK:
        api._RESULTS[aid] = {"full": full, "public": {}}
    yield aid, c
    with api._LOCK:
        api._RESULTS.pop(aid, None)


def test_spectrum_is_per_epoch_and_matches_the_comparison(analysis):
    aid, c = analysis
    d = client.get(f"/explore/spectrum/{aid}").json()
    assert d["coadded"] is False and len(d["points"]) == 2
    p0 = d["points"][0]
    # Epoch a is measured on its own grid, exactly as in the comparison.
    assert p0["flux"] == pytest.approx(c["flux_a"]["flux"], rel=1e-4)
    assert p0["flux_mjy"] == pytest.approx(p0["flux"] * p0["sr_per_pixel"] * 1e9, rel=1e-3)
    assert "MJy/sr summed" in d["units"]["native"] and "NOT" in d["units"]["converted"]


def test_pixels_endpoints(analysis):
    aid, _ = analysis
    e = client.get(f"/explore/pixels/{aid}/epoch/2025W36_1A_0233_3").json()
    assert e["shape"] == [len(e["image"]), len(e["image"][0])] and e["unit"] == "MJy/sr"
    assert 6.0 < e["pixel_arcsec"] < 6.3 and e["aperture_radius_px"] == quality.APERTURE_PX
    p = client.get(f"/explore/pixels/{aid}/pair/0").json()
    assert {"a", "b", "diff", "z", "masked"} <= set(p) and p["meta_b"]["obs_id"] == "2026W37_1A_0234_3"
    assert client.get(f"/explore/pixels/{aid}/pair/5").status_code == 404
    assert client.get(f"/explore/pixels/{aid}/epoch/nope").status_code == 404
    assert client.get("/explore/pixels/NOT-AN-ID/pair/0").status_code == 422
    assert client.get("/explore/spectrum/ffffffffffffffff").status_code == 404


def test_a_listed_name_answers_from_the_table_without_any_network_call(monkeypatch):
    # On the live Space Vega, WISE 0855-0714 and RW Aur all ended in a 504 after 13 s. Names a visitor tries first are stored (from SIMBAD).
    # RULE CHANGE: the table is checked FIRST; a listed name makes no request at all (the old test only covered a fallback after every mirror failed).
    monkeypatch.setattr(api_explore, "_fetch", lambda *a, **k: pytest.fail("a listed name must not touch the network"))
    monkeypatch.setattr(api_explore.httpx, "get", lambda *a, **k: pytest.fail("a listed name must not touch the network"))
    api_explore._RESOLVE_CACHE.clear()
    for typed, simbad_id in (("Vega", "* alf Lyr"), ("hd172167", "* alf Lyr"), ("WISE 0855-0714", "WISEA J085510.74-071442.5"), ("RW Aur", "V* RW Aur"),
                             ("Barnard's Star", "NAME Barnard's star"), ("Proxima Cen", "NAME Proxima Centauri"), ("Betelgeuse", "* alf Ori"),
                             ("HIP 11767", "* alf UMi"), ("Sirius", "* alf CMa"), ("T Tau", "V* T Tau"), ("WASP-12", "WASP-12")):
        r = client.get("/explore/resolve", params={"name": typed})
        assert r.status_code == 200, typed
        j = r.json()
        assert j["oname"] == simbad_id and j["resolver"] == "SIMBAD (stored table)" and "no name service was asked" in j["note"] and "retrieved 2026-12-16" in j["note"], typed
    barnard = client.get("/explore/resolve", params={"name": "Barnard's Star"}).json()
    assert abs(barnard["dec"] - 4.7667) < 0.003 and abs(barnard["ra"] - 269.4463) < 0.003   # moved by its proper motion to 2026


def test_an_unlisted_name_still_uses_the_mirrors_in_order_and_a_failure_is_a_clear_504(monkeypatch):
    urls = []

    # Stand-in fetch that records the URL it was asked for, then times out.
    def boom(url, t):
        urls.append(url)
        raise httpx.ConnectTimeout("slow")
    monkeypatch.setattr(api_explore, "_fetch", boom)
    r = client.get("/explore/resolve", params={"name": "Zeta Test Star"})
    assert urls == [base + "zet%20Test%20Star" for base in api_explore.SESAME_URLS] and len(urls) == 3
    assert r.status_code == 504 and "two mirrors" in r.json()["detail"] and "Type the RA/Dec" in r.json()["detail"]
    assert api_explore.RESOLVE_TIMEOUT_S == 15.0


def test_a_listed_name_answers_on_a_stored_only_server_too(monkeypatch):
    monkeypatch.setattr(api_explore.archive, "OFFLINE", True)
    monkeypatch.setattr(api_explore, "_fetch", lambda *a, **k: pytest.fail("no connection may be made"))
    r = client.get("/explore/resolve", params={"name": "Vega"})
    assert r.status_code == 200 and r.json()["resolver"] == "SIMBAD (stored table)"


def test_the_table_is_read_from_simbad_not_typed_and_says_when():
    from hipparchus import name_table
    prov = name_table.provenance()
    assert "SIMBAD" in prov["source"] and prov["retrieved"] == "2026-12-16"
    assert name_table.lookup("nothing here") is None


def test_the_resolver_has_three_mirrors_and_a_15_second_budget():
    assert len(api_explore.SESAME_URLS) == 3 and api_explore.RESOLVE_TIMEOUT_S == 15.0
    assert api_explore.RESOLVE_ATTEMPT_MAX_S < api_explore.RESOLVE_TIMEOUT_S


@pytest.mark.parametrize("typed", ["279.23 38.78", "279.23, 38.78", "18:36:56.3 +38:47:01", "08h55m10.831s -7d14m42.53s", "18 36 56.3 +38 47 01"])
def test_numbers_are_never_sent_to_a_name_resolver(monkeypatch, typed):
    # Earlier bug: "279.23 38.78" in the name box went to Sesame and came back as Vega.
    monkeypatch.setattr(api_explore, "_fetch", lambda *a, **k: pytest.fail("coordinates must not reach a name service"))
    r = client.get("/explore/resolve", params={"name": typed})
    assert r.status_code == 422 and "coordinates" in r.json()["detail"]


@pytest.mark.parametrize("name", ["HD 10069", "47 Tuc", "3C 273", "WISE 0855-0714", "2MASS J12345678+1234567", "Gaia DR3 4472832130942575872", "HIP 91262"])
def test_names_with_digits_are_not_mistaken_for_coordinates(name):
    assert api_explore.COORD_LIKE_RE.fullmatch(api_explore.normalize_name(name)) is None


def test_the_meta_states_the_real_name_lookup_numbers():
    # Earlier bug: the All-Sky page said "a 6 s timeout" while the code used 15 s and three mirrors; the page now reads these numbers.
    m = client.get("/explore/meta").json()["name_lookup"]
    assert m == {"timeout_s": api_explore.RESOLVE_TIMEOUT_S, "mirrors": len(api_explore.SESAME_URLS)} and m["timeout_s"] == 15.0 and m["mirrors"] == 3


@pytest.mark.parametrize("typed,expected", [("Betelguese", "Betelgeuse"), ("Polaros", "Polaris"), ("Proxima Centuri", "Proxima Cen"), ("Sirus", "Sirius")])
def test_a_misspelled_name_gets_a_suggestion_from_the_stored_table_only(monkeypatch, typed, expected):
    from hipparchus import name_table
    assert any(expected.lower() in s.lower() or s.lower() in expected.lower() for s in name_table.suggest(typed)), name_table.suggest(typed)
    # the suggestion is added whether the name service answers "not found" or cannot be reached; the table itself never calls the network
    none = '<?xml version="1.0"?><Sesame><Target><name>x</name></Target></Sesame>'

    # Fake response whose body has no usable name match.
    class R:
        text, status_code, url, content = none, 200, "https://cds.unistra.fr/x", none.encode()
    monkeypatch.setattr(api_explore, "_fetch", lambda *a, **k: R())
    r = client.get("/explore/resolve", params={"name": typed})
    assert r.status_code == 404 and "Did you mean" in r.json()["detail"]


def test_identifiers_with_digits_are_never_fuzzed_and_far_names_get_no_suggestion():
    from hipparchus import name_table
    assert name_table.suggest("HD 10060") == [] and name_table.suggest("HIP 91263") == [] and name_table.suggest("Gaia DR3 4472832130942575873") == []
    assert name_table.suggest("zzzzzzzz") == [] and name_table.suggest("ab") == []


def test_stored_analyses_list_wasp18_and_wasp12_with_numbers_copied_from_the_evidence_file():
    r = client.get("/explore/stored").json()
    ids = {i["id"]: i for i in r["items"]}
    assert set(ids) == {"wasp18", "wasp12"} and r["match_arcsec"] == 10.0
    w = ids["wasp18"]
    assert w["chip"] == "No clear change" and w["kind"] == "notsig" and w["valid_pairs"] == 92 and w["n_epochs"] == 78 and w["n_usable"] == 66
    assert (w["flagged_no_floor"], w["flagged_central_floor"], w["flagged_conservative_floor"]) == (21, 0, 0)
    ev = __import__("json").loads((api_explore.archive.DATA_DIR.parent / "submission" / "evidence" / "fainter_stars.json").read_text())["wasp18"]
    assert (w["ra"], w["dec"], w["detector"]) == (ev["ra"], ev["dec"], ev["detector"])

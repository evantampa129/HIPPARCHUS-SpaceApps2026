"""Name search: a HIP or Gaia name comes back with its proper motion and is moved to the SPHEREx epoch (no network: Sesame is faked)."""
from urllib.parse import unquote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api_explore

app = FastAPI()
app.include_router(api_explore.router)
client = TestClient(app)

# Barnard's Star as SIMBAD gives it (J2000 position, proper motion in mas/yr).
SESAME_PM = """<?xml version="1.0"?><Sesame><Target option="SNV"><name>x</name><Resolver name="S=Simbad"><oname>V* V2500 Oph</oname><otype>BY*</otype>
<jradeg>269.45207696</jradeg><jdedeg>4.69336497</jdedeg><pm><v>10392</v><pmRA>-801.551</pmRA><pmDE>10362.394</pmDE></pm></Resolver></Target></Sesame>"""
SESAME_NO_PM = """<?xml version="1.0"?><Sesame><Target option="SNV"><name>x</name><Resolver name="S=Simbad"><oname>* test</oname><otype>*</otype>
<jradeg>10.0</jradeg><jdedeg>20.0</jdedeg></Resolver></Target></Sesame>"""


class _Fake:
    def __init__(self, text):
        self.text, self.status_code, self.content = text, 200, text.encode()
        self.url = "https://cds.unistra.fr/x"


@pytest.fixture(autouse=True)
def _clear():
    api_explore._RESOLVE_CACHE.clear()


@pytest.mark.parametrize("typed,sent", [("hip87937", "HIP 87937"), ("HIP 87937", "HIP 87937"),
                                         ("gaia 4472832130942575872", "Gaia DR3 4472832130942575872")])
def test_hip_and_gaia_names_carry_proper_motion_to_the_spherex_epoch(monkeypatch, typed, sent):
    seen = []
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: seen.append(unquote(url)) or _Fake(SESAME_PM))
    r = client.get("/explore/resolve", params={"name": typed}).json()
    assert seen[0].endswith(sent)
    assert r["pm_ra_masyr"] == -801.551 and r["pm_dec_masyr"] == 10362.394 and r["epoch"] == 2026.0
    # Barnard's Star moved about 270 arcsec north in 26 years: the returned position is the 2026 one, not the catalogue one.
    assert 4.7667 - 0.003 < r["dec"] < 4.7667 + 0.003 and r["dec"] > r["dec_j2000"] + 0.07


def test_a_name_without_proper_motion_is_not_moved_and_says_so(monkeypatch):
    monkeypatch.setattr(api_explore, "_fetch", lambda url, t: _Fake(SESAME_NO_PM))
    r = client.get("/explore/resolve", params={"name": "HIP 1"}).json()
    assert r["pm_ra_masyr"] is None and r["epoch"] == 2000.0 and r["ra"] == r["ra_j2000"]

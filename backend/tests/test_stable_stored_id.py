"""Round A7, item 7: a stored result always carries the same analysis id (the id used to change whenever the 15-minute memory cache expired or filled up)."""
import pytest
from fastapi.testclient import TestClient

from hipparchus import api, cutouts
from hipparchus.api import TARGETS, app


def test_the_stable_id_depends_only_on_its_parts():
    a = api.stable_aid("stored_preset", "barnard", "x.fits:1")
    assert a == api.stable_aid("stored_preset", "barnard", "x.fits:1") and len(a) == 16 and int(a, 16) >= 0
    assert a != api.stable_aid("stored_preset", "rw_aur", "x.fits:1") and a != api.stable_aid("stored_preset", "barnard", "x.fits:2")


def test_a_stored_result_keeps_its_id_after_the_memory_cache_is_emptied():
    client = TestClient(app)
    t = next((t for t in TARGETS if (n := cutouts.preset_cutout_files([t])) and all((cutouts.CACHE_DIR / f).is_file() for f in n)), None)
    if t is None:
        pytest.skip("the stored cutouts of the presets are not in this cache (they are baked into the Space image)")
    first = client.get(f"/explore/stored_preset/{t['id']}/analysis").json()["analysis_id"]
    with api._LOCK:
        api._RESULTS.clear()           # what expiry, eviction by other results or a restart does
    second = client.get(f"/explore/stored_preset/{t['id']}/analysis").json()["analysis_id"]
    assert first == second

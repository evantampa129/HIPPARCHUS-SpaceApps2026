"""Compass and scale of a frame, from its WCS. Synthetic WCS only: no file, no network."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.wcs import WCS
from fastapi.testclient import TestClient
from hipparchus import api, frame_geometry

client = TestClient(api.app)
N = 21


# A pixel-to-sky mapping with a chosen rotation and pixel scale, optionally mirrored.
def make_wcs(rot_deg=0.0, scale=6.15, flip=False):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [76.956, 30.401]
    w.wcs.crpix = [(N + 1) / 2, (N + 1) / 2]
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    cd = np.array([[-c, s], [s, c]]) * scale / 3600
    if flip:
        cd[:, 0] *= -1
    w.wcs.cd = cd
    return w


def test_north_up_east_left_for_a_standard_image():
    g = frame_geometry.frame_geometry(make_wcs(), 10, 10, (N, N))
    assert g["north"] == pytest.approx([0, 1], abs=1e-3) and g["east"] == pytest.approx([-1, 0], abs=1e-3)
    assert g["pixel_arcsec"] == pytest.approx(6.15, abs=1e-3) and g["shape"] == [N, N]


def test_the_compass_turns_with_the_frame():
    g = frame_geometry.frame_geometry(make_wcs(rot_deg=90), 10, 10, (N, N))
    assert math.hypot(*g["north"]) == pytest.approx(1) and math.hypot(*g["east"]) == pytest.approx(1)
    assert g["north"] == pytest.approx([1, 0], abs=1e-3)               # north now points to the right
    assert g["north"][0] * g["east"][0] + g["north"][1] * g["east"][1] == pytest.approx(0, abs=1e-3)   # still at right angles


def test_a_broken_wcs_gives_nothing_instead_of_a_wrong_compass():
    assert frame_geometry.frame_geometry(SimpleNamespace(), 10, 10, (N, N)) is None


def test_endpoint_has_an_entry_for_every_epoch():
    eps = [SimpleNamespace(obs_id=f"E{i}", wcs=make_wcs(rot_deg=10 * i), x=10.0, y=10.0, image=np.zeros((N, N))) for i in range(3)]
    aid = "00aa11bb22cc44ee"
    with api._LOCK:
        api._RESULTS[aid] = {"full": {"_epochs": eps}, "public": {}}
    try:
        r = client.get(f"/explore/frame_geometry/{aid}")
        assert r.status_code == 200 and sorted(r.json()["epochs"]) == ["E0", "E1", "E2"]
        assert r.json()["epochs"]["E0"]["north"] == pytest.approx([0, 1], abs=1e-3)
    finally:
        with api._LOCK:
            api._RESULTS.pop(aid, None)

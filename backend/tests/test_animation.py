"""The image series as an animation: the same frames as the player, in time order, with the date burned in. Synthetic epochs only; no file, no network."""

import io
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from hipparchus import animation, api
from PIL import Image

client = TestClient(api.app)
AID = "00aa11bb22cc33dd"
N = 21


# Make a fake epoch with a seeded random image.
def ep(obs_id, mjd, date, usable=True):
    rng = np.random.default_rng(int(mjd))
    return SimpleNamespace(obs_id=obs_id, mjd=mjd, date_obs=date + "T01:02:03", usable=usable, image=rng.normal(5, 1, (N, N)),
                           bad=np.zeros((N, N), bool), x=10.0, y=10.0)


# Register three fake epochs (one unusable, out of date order) as a stored result and clean up after.
@pytest.fixture
def series():
    eps = [ep("C", 60200.0, "2026-03-01"), ep("A", 60000.0, "2025-09-01"), ep("B", 60100.0, "2025-12-10", usable=False)]
    with api._LOCK:
        api._RESULTS[AID] = {"full": {"_epochs": eps}, "public": {}}
    yield eps
    with api._LOCK:
        api._RESULTS.pop(AID, None)


def test_sequence_is_chronological_and_can_leave_out_flagged_epochs(series):
    assert [e.obs_id for e in animation.sequence(series, True)] == ["A", "B", "C"]
    assert [e.obs_id for e in animation.sequence(series, False)] == ["A", "C"]


def test_gif_has_one_frame_per_epoch_at_the_player_pace(series):
    r = client.get(f"/analysis/{AID}/animation.gif")
    assert r.status_code == 200 and r.headers["content-type"] == "image/gif"
    gif = Image.open(io.BytesIO(r.content))
    assert gif.n_frames == 3 and gif.info["duration"] == animation.frame_delay_ms(1) == 700
    assert Image.open(io.BytesIO(client.get(f"/analysis/{AID}/animation.gif", params={"speed": 4, "flagged": "false"}).content)).n_frames == 2


def test_the_date_is_burned_into_the_frame():
    png = io.BytesIO(); Image.new("L", (50, 50), 0).save(png, format="PNG")
    plain = np.asarray(Image.open(io.BytesIO(png.getvalue())).convert("RGB").resize((animation.FRAME_PX,) * 2))
    burned = np.asarray(animation.burn_label(png.getvalue(), "2025-09-01", False))
    assert burned[:40, :160].max() == 255 and plain.max() == 0            # white text appears at the top left
    assert np.asarray(animation.burn_label(png.getvalue(), "2025-09-01", True))[-30:].max() == 255   # and the flagged banner at the bottom


def test_refusals(series):
    assert client.get(f"/analysis/{AID}/animation.webp").status_code == 404
    assert client.get("/analysis/ffffffffffffffff/animation.gif").status_code == 404
    with api._LOCK:
        api._RESULTS[AID]["full"]["_epochs"] = series[:1]
    assert client.get(f"/analysis/{AID}/animation.gif").status_code == 409


def test_mp4_is_made_where_ffmpeg_exists_and_refused_clearly_where_not(series, monkeypatch):
    if animation.ffmpeg_available():
        r = client.get(f"/analysis/{AID}/animation.mp4")
        assert r.status_code == 200 and r.headers["content-type"] == "video/mp4" and r.content[4:8] == b"ftyp"
    monkeypatch.setattr(animation, "ffmpeg_available", lambda: False)
    r = client.get(f"/analysis/{AID}/animation.mp4")
    assert r.status_code == 501 and "ffmpeg" in r.json()["detail"]

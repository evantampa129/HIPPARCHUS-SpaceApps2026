"""The mocked-service smoke test (the one the parity check runs inside the image) passes here and fails when a number is wrong."""
import httpx
import pytest

from hipparchus import smoke_mocked


def test_the_mocked_smoke_run_passes():
    r = smoke_mocked.run()
    assert r["listed"] == 56 and r["epoch_cap"]["used"] == 30 and r["epoch_cap"]["available"] == 56
    assert r["preset"] == {"epochs": 56, "usable_epochs": 18, "valid_comparisons": 8}
    assert r["sesame"] == {"answered": "ok", "down": "sesame_unreachable"}


def test_the_smoke_run_fails_when_the_listing_has_the_wrong_size(monkeypatch):
    original = smoke_mocked.fake_votable
    monkeypatch.setattr(smoke_mocked, "fake_votable", lambda n: original(39))
    with pytest.raises(AssertionError):
        smoke_mocked.run()


def test_the_smoke_run_restores_the_real_http_client_and_archive_switches():
    from hipparchus import archive
    before = (httpx.get, archive.OFFLINE, archive.LISTING_GATE)
    smoke_mocked.run()
    assert (httpx.get, archive.OFFLINE, archive.LISTING_GATE) == before


def test_the_parity_check_runs_the_smoke_module_inside_the_image():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "deploy" / "parity_check.sh").read_text()
    assert 'docker exec "$TAG" python -m hipparchus.smoke_mocked' in text

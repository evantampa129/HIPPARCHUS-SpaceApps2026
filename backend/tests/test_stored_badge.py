"""A preset analysed from stored files alone is marked as a stored result, so the page never calls it a live quick look."""
import pytest

from hipparchus import api

T = next(t for t in api.TARGETS if t["id"] == "rw_aur")


@pytest.fixture
def stored(monkeypatch):
    monkeypatch.setattr(api, "_stored_preset", lambda ra, dec, det: (ra, dec, det) == (T["ra"], T["dec"], T["detector"]))


def mark(**r):
    return api._stored_preset_target(T["ra"], T["dec"], T["detector"], {"archive_status": "cached", "failed_downloads": [], **r})


def test_stored_files_only_is_a_stored_result(stored):
    assert mark()["id"] == "rw_aur"
    assert mark(epoch_cap={"used": 56, "available": 56})["id"] == "rw_aur"


@pytest.mark.parametrize("r", [{"archive_status": "live"}, {"failed_downloads": ["x"]}, {"epoch_cap": {"used": 7, "available": 56}}])
def test_a_live_capped_or_incomplete_run_is_not(stored, r):
    assert mark(**r) is None


def test_another_position_is_not(stored):
    assert api._stored_preset_target(T["ra"] + 1, T["dec"], T["detector"], {"archive_status": "cached"}) is None

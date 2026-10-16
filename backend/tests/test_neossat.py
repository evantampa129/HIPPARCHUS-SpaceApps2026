"""C12: NEOSSat observations from CADC, metadata only; a failed query is "unavailable", never "none found"."""
import pytest

from hipparchus import archive, neossat

CSV = "observationID,time_bounds_lower,time_exposure\nNEOS_SCI_2023001000000,60000.5,100.0\n"


@pytest.fixture(autouse=True)
def _live(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", False)
    neossat._CACHE.clear()


class _R:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("bad status")


def test_the_query_asks_for_neossat_planes_that_overlap_the_circle():
    q = neossat.adql(269.45, 4.77)
    assert "o.collection = 'NEOSSAT'" in q and "INTERSECTS(CIRCLE('ICRS', 269.450000, 4.770000" in q and "TOP 25" in q


def test_rows_are_listed_with_date_exposure_and_link(monkeypatch):
    monkeypatch.setattr(neossat.httpx, "post", lambda *a, **k: _R(CSV))
    out = neossat.lookup(269.45, 4.77)
    o = out["observations"][0]
    assert out["status"] == "ok" and o["observation_id"] == "NEOS_SCI_2023001000000" and o["exposure_s"] == 100.0 and o["date"].startswith("2023-")
    assert o["url"].startswith("https://www.cadc-ccda.agency.gc.ca/")


def test_no_rows_says_so_plainly(monkeypatch):
    monkeypatch.setattr(neossat.httpx, "post", lambda *a, **k: _R("observationID,time_bounds_lower,time_exposure\n"))
    out = neossat.lookup(1.0, 1.0)
    assert out["status"] == "ok" and out["observations"] == [] and "no NEOSSat observation" in out["reason"]


def test_an_error_page_is_unavailable_not_none_found(monkeypatch):
    monkeypatch.setattr(neossat.httpx, "post", lambda *a, **k: _R("<html>Error</html>"))
    assert neossat.lookup(2.0, 2.0)["status"] == "unavailable"


def test_offline_says_so(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", True)
    out = neossat.lookup(3.0, 3.0)
    assert out["status"] == "unavailable" and "outgoing" in out["reason"]

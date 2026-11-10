"""C12: NEOSSat observations from CADC, metadata only; a failed query is "unavailable", never "none found"."""
import pytest

from hipparchus import archive, neossat

CSV = "observationID,time_bounds_lower,time_exposure\nNEOS_SCI_2023001000000,60000.5,100.0\n"


# Turn the archive switch on and clear the NEOSSat cache.
@pytest.fixture(autouse=True)
def _live(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", False)
    neossat._CACHE.clear()


# Minimal stand-in for an HTTP response.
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


PREVIEWS = "observationID,uri\nNEOS_SCI_2023001000000,cadc:NEOSSAT/NEOS_SCI_2023001000000_prev.jpg\nNEOS_SCI_2023001000000,cadc:NEOSSAT/other.fits\n"


def test_previews_are_cadc_image_addresses_and_anything_else_is_left_out():
    assert neossat.parse_previews(PREVIEWS) == {"NEOS_SCI_2023001000000": neossat.PREVIEW_BASE + "NEOSSAT/NEOS_SCI_2023001000000_prev.jpg"}
    assert neossat.parse_previews("observationID,uri\nX,cadc:OTHER/x.jpg\nY,https://evil.example/x.jpg\nZ,cadc:NEOSSAT/../x.jpg\n") == {}
    with pytest.raises(ValueError):
        neossat.parse_previews("<html>error</html>")


def test_the_preview_query_asks_only_for_preview_files_of_the_listed_observations():
    q = neossat.adql_previews(["A1", "B'2"])
    assert "IN ('A1', 'B2')" in q and "productType IN ('preview', 'thumbnail')" in q and "collection = 'NEOSSAT'" in q


def test_an_observation_gets_a_preview_address_when_cadc_lists_one_and_none_when_it_does_not(monkeypatch):
    answers = iter([_R(CSV), _R(PREVIEWS)])
    monkeypatch.setattr(neossat.httpx, "post", lambda *a, **k: next(answers))
    out = neossat.lookup(10.0, 10.0)
    assert out["observations"][0]["preview_url"].startswith("https://ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/")
    neossat._CACHE.clear()
    answers = iter([_R(CSV), _R("observationID,uri\n")])
    monkeypatch.setattr(neossat.httpx, "post", lambda *a, **k: next(answers))
    assert neossat.lookup(11.0, 11.0)["observations"][0]["preview_url"] is None


def test_a_failed_preview_query_never_breaks_the_list(monkeypatch):
    answers = iter([_R(CSV)])
    # Stand-in POST that serves the prepared answers one by one.
    def post(*a, **k):
        try:
            return next(answers)
        except StopIteration:
            raise RuntimeError("preview service down")
    monkeypatch.setattr(neossat.httpx, "post", post)
    out = neossat.lookup(12.0, 12.0)
    assert out["status"] == "ok" and out["observations"][0]["preview_url"] is None


def test_the_answer_carries_the_official_cadc_acknowledgement_word_for_word(monkeypatch):
    monkeypatch.setattr(neossat.httpx, "post", lambda *a, **k: _R(CSV))
    out = neossat.lookup(269.45, 4.77)
    assert out["acknowledgement"] == ("Based on data from the NEOSSat satellite, a joint mission of the Canadian Space Agency (CSA) and Defence Research and Development Canada (DRDC), "
                                      "with contributions from Microsat Systems Canada Inc. (MSCI), the University of Calgary, Bishop's University, and the National Research Council of Canada (NRC).")
    assert out["credit"] and out["note"].startswith("Metadata only")

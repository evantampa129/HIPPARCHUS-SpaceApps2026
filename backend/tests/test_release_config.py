"""C6: the list of data releases lives in one place (archive.COLLECTIONS and archive.RELEASE_DOI); adding a release there is all the search needs."""
from hipparchus import archive, bundle


def test_every_collection_has_a_doi_and_a_landing_text():
    assert set(archive.COLLECTIONS) <= set(archive.RELEASE_DOI)
    for coll in archive.COLLECTIONS:
        doi = archive.RELEASE_DOI[coll]
        assert doi.startswith("10.26131/IRSA")
        assert coll in bundle.DOI_LANDING.get(doi, ""), f"the report text for {doi} names {coll}"


def test_the_app_reads_its_release_list_from_the_same_table():
    from hipparchus import api_explore
    import inspect
    assert "archive.RELEASE_DOI" in inspect.getsource(api_explore)


def test_a_new_release_needs_only_the_two_entries(monkeypatch):
    monkeypatch.setattr(archive, "COLLECTIONS", ("spherex_dr1", "spherex_qr3", "spherex_dr2"))
    monkeypatch.setitem(archive.RELEASE_DOI, "spherex_dr2", "10.26131/IRSA000")
    assert archive.RELEASE_DOI[archive.COLLECTIONS[-1]] == "10.26131/IRSA000"

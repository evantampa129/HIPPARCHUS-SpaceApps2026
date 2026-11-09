"""Catalogue matching logic, offline (the network part is exercised by scripts/reproduce_catalogs.py)."""

from hipparchus import catalogs as c


def test_barnard_proper_motion_moves_it_by_a_hundred_arcsec():
    # Barnard's Star, Gaia DR3: pmra -801.6, pmdec 10362.4 mas/yr. Ten years
    # from 2016 to 2026 should move it ~104" north, i.e. ~17 SPHEREx pixels.
    ra, dec = 269.4486, 4.7394
    ra2, dec2 = c.propagate(ra, dec, -801.6, 10362.4, 2016.0, 2026.0)
    assert abs(c.sep_arcsec(ra, dec, ra2, dec2) - 103.9) < 0.5
    assert dec2 > dec


def test_missing_proper_motion_leaves_position_alone():
    assert c.propagate(10.0, 20.0, None, 5.0, 2000.0, 2026.0) == (10.0, 20.0)


def test_match_picks_named_object_and_lists_aperture_neighbours():
    simbad = {"rows": [
        {"main_id": "Other star", "ra": 50.0001, "dec": 10.0, "pmra": None, "pmdec": None, "otype": "*"},
        {"main_id": "V* Test", "ra": 50.0005, "dec": 10.0, "pmra": None, "pmdec": None, "otype": "TT*"},
    ]}
    gaia = {"rows": [
        {"source_id": "1", "ra": 50.0005, "dec": 10.0, "pmra": None, "pmdec": None, "g": 12.0},
        {"source_id": "2", "ra": 50.0005, "dec": 10.0025, "pmra": None, "pmdec": None, "g": 15.0},  # 9"
        {"source_id": "3", "ra": 50.0005, "dec": 10.01, "pmra": None, "pmdec": None, "g": 14.0},    # 36"
    ]}
    m = c.match("V* Test", 50.0, 10.0, simbad, gaia)
    assert m["simbad"]["main_id"] == "V* Test"          # by name, not the nearer star
    assert m["gaia_counterpart"]["source_id"] == "1"
    assert [s["source_id"] for s in m["gaia_in_aperture"]] == ["1", "2"]
    assert abs(m["preset_offset_arcsec"] - 1.77) < 0.05


def test_no_catalogue_answer_means_no_match():
    m = c.match("V* Test", 50.0, 10.0, {"rows": []}, {"rows": []})
    assert m["simbad"] is None and m["gaia_counterpart"] is None and m["preset_offset_arcsec"] is None


# ---- Gaia cone search: parsing and failure handling, offline ---------------------------------

from pathlib import Path

import httpx
import pytest

GATOR_SAMPLE = (Path(__file__).parent / "fixtures" / "gator_gaia_dr3_cone_sample.txt").read_text()
# The error text VizieR returned inside an HTTP 200 answer on 24 Nov 2026 (shortened).
VIZIER_ERROR = ("Content-Type: application/x-votable+xml\nContent-Disposition: attachment; filename=vizier_votable.vot\n"
                "DocumentRef: VOTx1433940\n#\n#INFO\tError=The database is not currently reachable.\t\n"
                "#INFO\tError= -- no connection\n#INFO\tError=Postgres connect error\n")
VIZIER_HEAD = "#\n# VizieR\nSource\tRA_ICRS\tDE_ICRS\tpmRA\tpmDE\tGmag\n\tdeg\tdeg\tmas/yr\tmas/yr\tmag\n-----\t---\t---\t---\t---\t---\n"
VIZIER_ROW = "2776162887566514560\t12.082954\t13.498788\t-0.592\t2.960\t19.73\n"


def _stub(monkeypatch, gator, vizier):
    """Replace the network call: each argument is a text to return or an exception to raise."""
    # Stand-in for the catalogue request: returns the stubbed answer or raises the stubbed error for each service.
    def fake(url, params, timeout):
        what = gator if url == c.GATOR_URL else vizier
        if isinstance(what, Exception):
            raise what
        return what, "sha"
    monkeypatch.setattr(c, "_get", fake)


def test_gator_table_parses_deterministically_and_keeps_missing_proper_motion():
    rows = c._parse_gator_gaia(GATOR_SAMPLE)
    assert [r["source_id"] for r in rows][:2] == ["2776162887566514560", "2776162853206776832"]
    assert len(rows) == 4
    assert rows[0]["ra"] == pytest.approx(12.08295408265) and rows[0]["g"] == pytest.approx(19.731678)
    assert rows[2]["pmra"] is None and rows[2]["pmdec"] is None  # null in the table, not a zero
    assert c._parse_gator_gaia(GATOR_SAMPLE) == rows


@pytest.mark.parametrize("text", ["<html><body>Service unavailable</body></html>", "", "ERROR: bad cone"])
def test_gator_non_table_is_a_failure_not_zero_rows(text):
    with pytest.raises(ValueError):
        c._parse_gator_gaia(text)


def test_vizier_error_inside_http_200_is_a_failure_not_zero_rows():
    with pytest.raises(ValueError):
        c._parse_vizier_gaia(VIZIER_ERROR)
    assert c._parse_vizier_gaia(VIZIER_HEAD) == []  # a real table with no rows is an empty result
    rows = c._parse_vizier_gaia(VIZIER_HEAD + VIZIER_ROW)
    assert rows[0]["source_id"] == "2776162887566514560" and rows[0]["pmra"] == pytest.approx(-0.592)


def test_cone_uses_gator_and_records_provenance(monkeypatch):
    _stub(monkeypatch, GATOR_SAMPLE, httpx.ConnectError("unused"))
    g = c.gaia_cone(12.08, 13.5, 60.0)
    assert g["status"] == "ok" and g["server"] == c.GATOR_URL and len(g["rows"]) == 4
    assert g["empty"] is False and g["errors"] == [] and g["sha256"] == "sha" and g["params"]["radius"] == 60.0


def test_cone_valid_empty_table_is_ok_and_marked_empty(monkeypatch):
    header_only = "\n".join(ln for ln in GATOR_SAMPLE.splitlines() if ln.startswith(("\\", "|")))
    header_only = header_only.replace("\\RowsRetrieved =                 4", "\\RowsRetrieved =                 0")  # a real empty answer says 0
    _stub(monkeypatch, header_only, httpx.ConnectError("unused"))
    g = c.gaia_cone(12.08, 13.5, 60.0)
    assert g["status"] == "ok" and g["rows"] == [] and g["empty"] is True


def test_cone_falls_back_to_vizier_and_keeps_the_gator_failure(monkeypatch):
    _stub(monkeypatch, httpx.ConnectTimeout("slow"), VIZIER_HEAD + VIZIER_ROW)
    g = c.gaia_cone(12.08, 13.5, 60.0)
    assert g["status"] == "ok" and g["server"] == c.VIZIER_URL and len(g["rows"]) == 1
    assert len(g["errors"]) == 1 and "ConnectTimeout" in g["errors"][0]


def test_cone_never_reports_a_failed_query_as_zero_sources(monkeypatch):
    # The case that went unnoticed: Gator cannot be read, VizieR answers 200 with an error message.
    _stub(monkeypatch, "<html>maintenance</html>", VIZIER_ERROR)
    g = c.gaia_cone(12.08, 13.5, 60.0)
    assert g["status"] == "unreachable" and g["rows"] == [] and "empty" not in g
    assert len(g["errors"]) == 2
    _stub(monkeypatch, httpx.ConnectError("down"), httpx.ReadTimeout("slow"))
    g2 = c.gaia_cone(12.08, 13.5, 60.0)
    assert g2["status"] == "unreachable" and len(g2["errors"]) == 2


def test_gator_one_line_body_is_never_read_as_a_file_name(tmp_path):
    table = tmp_path / "local_table.txt"
    table.write_text(GATOR_SAMPLE)
    with pytest.raises(ValueError):
        c._parse_gator_gaia(str(table))  # a path, not a table: it must not be opened


def test_gator_truncated_table_is_a_failure():
    lines = GATOR_SAMPLE.splitlines()
    with pytest.raises(ValueError, match="truncated"):
        c._parse_gator_gaia("\n".join(lines[:-1]))          # last data row missing, header says 4
    with pytest.raises(ValueError):
        c._parse_gator_gaia("\n".join(lines[:-1]) + "\n   277616")  # cut in the middle of a row


def test_gator_table_without_a_row_count_header_is_still_read():
    no_count = "\n".join(ln for ln in GATOR_SAMPLE.splitlines() if not ln.startswith("\\RowsRetrieved"))
    assert len(c._parse_gator_gaia(no_count)) == 4

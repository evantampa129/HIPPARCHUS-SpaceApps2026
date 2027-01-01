"""The VOTable the app offers under "Download data" is a valid IVOA VOTable, and its numbers equal the CSV (offline: astropy ships the schema).

The two sample files are written by frontend/tests/photometryExport.test.mjs, which also checks that the app's code still produces exactly these bytes."""
import csv
import io
import math
from pathlib import Path

from astropy.io.votable import parse, validate

FIX = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "fixtures"


def test_votable_validates_against_the_schema():
    buf = io.StringIO()
    assert validate(str(FIX / "photometry_sample.vot"), output=buf, xmllint=False), buf.getvalue()


def test_votable_parses_with_params_and_the_numbers_of_the_csv():
    vot = parse(str(FIX / "photometry_sample.vot"), verify="exception")
    params = {p.name: p.value for p in vot.resources[0].params}
    for k in ("target", "ra", "dec", "detector", "method_version", "citation", "provenance"):
        assert k in params, k
    assert params["method_version"] == "the frozen pair check"
    table = vot.get_first_table()
    rows = list(csv.DictReader((FIX / "photometry_sample.csv").open()))
    assert len(table.array) == len(rows) == 3
    for r, a in zip(rows, table.array):
        assert math.isclose(float(r["mjd"]), float(a["mjd"]))
        for csv_col, vo_col in (("flux_mjy_per_sr_aperture_sum", "flux_mjy_per_sr_aperture_sum"), ("m_ab", "m_ab"), ("m_ab_error", "m_ab_error")):
            if r[csv_col] == "":
                assert a[vo_col] is None or (hasattr(a[vo_col], "mask") and a[vo_col].mask) or math.isnan(float(a[vo_col]))
            else:
                assert math.isclose(float(r[csv_col]), float(a[vo_col]), rel_tol=1e-9)
        assert r["used"] == a["used"] and r["flag"] == a["flag"]

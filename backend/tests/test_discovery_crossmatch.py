"""Gaia crossmatch of discovery candidates: failure is not a non-match, ambiguity is kept, proper motion and wrap are handled."""

import math

import pytest
from hipparchus import discovery as D


# Make one catalogue row.
def row(i, ra, dec, g=15.0, pmra=None, pmdec=None):
    return {"source_id": str(i), "ra": ra, "dec": dec, "pmra": pmra, "pmdec": pmdec, "g": g}


# Make an "ok" catalogue answer with the given rows.
def ok(rows):
    return {"status": "ok", "rows": rows, "server": "test", "sha256": "abc", "errors": []}


# Slow reference nearest-neighbour search on the unit sphere.
def brute_nearest(ra, dec, rows):
    best = None
    for r in rows:
        u = [math.cos(math.radians(r["dec"])) * math.cos(math.radians(r["ra"])), math.cos(math.radians(r["dec"])) * math.sin(math.radians(r["ra"])), math.sin(math.radians(r["dec"]))]
        v = [math.cos(math.radians(dec)) * math.cos(math.radians(ra)), math.cos(math.radians(dec)) * math.sin(math.radians(ra)), math.sin(math.radians(dec))]
        d = math.degrees(math.acos(max(-1, min(1, sum(a * b for a, b in zip(u, v)))))) * 3600
        best = d if best is None or d < best else best
    return best


def test_a_failed_query_is_unknown_not_a_non_match():
    r = D.crossmatch_gaia(10.0, 5.0, {"status": "unreachable", "rows": [], "errors": ["x"]})
    assert r["status"] == "failed" and r["association"] == "unknown"
    assert D.crossmatch_gaia(10.0, 5.0, ok([]))["association"] == "none_in_answer"          # an answer with nothing is a different thing


def test_match_ambiguity_and_none_in_answer():
    one = D.crossmatch_gaia(10.0, 5.0, ok([row(1, 10.0 + 2 / 3600, 5.0)]))
    assert one["association"] == "matched" and one["gaia_source_id"] == "1" and one["separation_arcsec"] == pytest.approx(2.0, abs=0.05)
    two = D.crossmatch_gaia(10.0, 5.0, ok([row(1, 10.0 + 2 / 3600, 5.0, g=15.0), row(2, 10.0, 5.0 + 3 / 3600, g=15.4)]))
    assert two["association"] == "ambiguous" and two["n_within_match_radius"] == 2
    different = D.crossmatch_gaia(10.0, 5.0, ok([row(1, 10.0 + 2 / 3600, 5.0, g=12.0), row(2, 10.0, 5.0 + 3 / 3600, g=16.0)]))
    assert different["association"] == "matched" and different["gaia_source_id"] == "1"       # a 4 mag fainter neighbour is not a rival
    far = D.crossmatch_gaia(10.0, 5.0, ok([row(1, 10.0, 5.0 + 60 / 3600)]))
    assert far["association"] == "none_in_answer" and far["nearest_arcsec"] == pytest.approx(60.0, abs=0.1)


def test_proper_motion_is_applied_to_the_epoch_and_the_wrap_and_pole_are_spherical():
    moved = row(1, 10.0, 5.0, pmra=0.0, pmdec=1000.0)                              # 1 arcsec/yr north over 10 years
    assert D.crossmatch_gaia(10.0, 5.0 + 10 / 3600, ok([moved]), epoch=2026.0)["association"] == "matched"
    assert D.crossmatch_gaia(10.0, 5.0 + 10 / 3600, ok([moved]), epoch=2016.0)["association"] == "none_in_answer"
    wrap = D.crossmatch_gaia(359.9999, 0.0, ok([row(1, 0.0001, 0.0)]))
    assert wrap["association"] == "matched" and wrap["separation_arcsec"] == pytest.approx(0.72, abs=0.02)
    pole = D.crossmatch_gaia(10.0, 89.9997, ok([row(1, 190.0, 89.9997)]))                # opposite RA, 2.2 arcsec apart over the pole
    assert pole["association"] == "matched" and pole["separation_arcsec"] == pytest.approx(2.16, abs=0.1)


def test_separation_agrees_with_a_brute_force_great_circle_distance():
    import random
    rnd = random.Random(2)
    for _ in range(200):
        ra, dec = rnd.uniform(0, 360), rnd.uniform(-89.9, 89.9)
        rows = [row(i, (ra + rnd.uniform(-0.002, 0.002)) % 360, max(-90, min(90, dec + rnd.uniform(-0.002, 0.002)))) for i in range(4)]
        r = D.crossmatch_gaia(ra, dec, ok(rows), match_arcsec=1e5)
        assert r["separation_arcsec"] == pytest.approx(brute_nearest(ra, dec, rows), abs=0.02)


def test_isolation_and_missing_values_are_handled():
    r = D.crossmatch_gaia(10.0, 5.0, ok([row(1, 10.0, 5.0, g=14.0), row(2, 10.0, 5.0 + 20 / 3600, g=15.0)]))
    assert r["association"] == "matched" and r["isolated"] is False                           # a G 15 neighbour at 20 arcsec within G + 2.5
    r = D.crossmatch_gaia(10.0, 5.0, ok([row(1, 10.0, 5.0, g=14.0), row(2, 10.0, 5.0 + 20 / 3600, g=19.0)]))
    assert r["isolated"] is True
    r = D.crossmatch_gaia(10.0, 5.0, ok([{"source_id": "9", "ra": None, "dec": None, "pmra": None, "pmdec": None, "g": None}, row(1, 10.0, 5.0, g=None)]))
    assert r["association"] == "matched" and r["g"] is None

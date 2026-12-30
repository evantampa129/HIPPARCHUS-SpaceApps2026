# Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
"""Known-object predictions for the sky film (hipparchus.known_objects). No network."""

import pytest

from hipparchus import archive, known_objects as k

FIELDS = ["Object name", "Astrometric RA (hh:mm:ss)", "Astrometric Dec (dd mm'ss\")", "Dist. from center RA (\")", "Dist. from center Dec (\")",
          "Dist. from center Norm (\")", "Visual magnitude (V)", "RA rate (\"/h)", "Dec rate (\"/h)"]
# The row JPL returned on 2026-12-27 for the Kleopatra field of submission/evidence/motion_check.json.
ROW = ["216 Kleopatra (A880 GB)", "13:25:36.02", "-08 12'45.1\"", "-.031", "-.245", ".2467", "12.8", "3.435E+00", "1.713E+01"]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    k._DONE.clear()
    k._RUNNING.clear()
    monkeypatch.setattr(archive, "OFFLINE", False)


def test_the_answer_agrees_with_the_stored_ephemeris_position():
    got = k.parse({"n_second_pass": 1, "fields_second": FIELDS, "data_second_pass": [ROW]})[0]
    assert abs(got["ra"] - 201.400084) * 3600 < 0.5 and abs(got["dec"] + 8.212448) * 3600 < 0.5
    assert got["v"] == 12.8 and got["rate_arcsec_h"] == pytest.approx(17.47, abs=0.01)


def test_sexagesimal_keeps_the_sign_near_zero_and_never_prints_sixty_seconds():
    assert k.sexagesimal(-0.5, False) == "M00-30-00.00"
    assert k.sexagesimal(9.9999999, False) == "10-00-00.00"
    assert k.parse_dec("-00 30'00\"") == -0.5


def test_an_empty_field_is_empty_and_an_unknown_answer_raises():
    assert k.parse({"n_second_pass": 0}) == []
    with pytest.raises(KeyError):
        k.parse({"message": "no"})


def test_one_lookup_at_a_time_and_a_failure_is_not_an_empty_field(monkeypatch):
    started = []
    args = (201.4, -8.2, 6.0, 60843.5)
    assert k.lookup(*args, start=started.append)["status"] == "working"
    assert k.lookup(*args, start=started.append)["status"] == "working"
    assert k.lookup(10.0, 1.0, 6.0, 60843.5, start=started.append)["status"] == "busy"
    assert len(started) == 1

    def fail(*a):
        raise RuntimeError("down")

    monkeypatch.setattr(k, "query", fail)
    k._run(started[0])
    assert k.lookup(*args, start=started.append)["status"] == "unavailable"
    assert k.lookup(*args, start=started.append)["status"] == "working"       # asked again afterwards


def test_offline_asks_nothing(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", True)
    assert k.lookup(1.0, 2.0, 6.0, 60843.5, start=lambda key: pytest.fail("no network offline"))["status"] == "unavailable"

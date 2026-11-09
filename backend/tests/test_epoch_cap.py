"""A capped analysis names its cap; an uncapped one keeps exactly the keys it always had."""
from hipparchus import pipeline


# A fake archive listing with n exposures of one detector.
def _obs(n):
    return {"archive_status": "cached", "sources": [], "observations": [
        {"obs_id": f"E{i}", "detector": "SPHEREx-D1", "access_url": f"u{i}"} for i in range(n)]}


# Run the analysis on a fake listing where every cutout fails, so only the epoch-cap bookkeeping shows.
def _run(n, limit):
    def fail(*a, **k):
        raise RuntimeError("no cutout in this test")          # every epoch fails to load: only the bookkeeping is under test
    return pipeline.analyze(1.0, 2.0, "SPHEREx-D1", limit, query_archive=lambda ra, dec: _obs(n), fetch_cutout=fail)


def test_a_capped_analysis_reports_used_and_available():
    assert _run(56, 30)["epoch_cap"] == {"used": 30, "available": 56}


def test_an_uncapped_analysis_has_no_cap_key():
    assert "epoch_cap" not in _run(10, 30)
    assert "epoch_cap" not in _run(10, None)
    assert "epoch_cap" not in _run(30, 30)


# ---- which epochs a capped analysis keeps (hipparchus.epoch_select) ----
from hipparchus import epoch_select  # noqa: E402


# A fake listing of n dated exposures, optionally labelled with the release each one came from.
def _listing(n, releases=None):
    releases = releases or ["spherex_qr_dr1"] * n
    return [{"obs_id": f"E{i}", "detector": "SPHEREx-D1", "access_url": f"u{i}", "release": releases[i],
             "utc_mid": f"2025-{1 + i // 28:02d}-{1 + i % 28:02d}T00:00:00"} for i in range(n)]


def test_the_first_and_the_last_epoch_are_always_kept():
    obs = _listing(56)
    got = epoch_select.select(obs, 30)
    assert len(got) == 30 and got[0] is obs[0] and got[-1] is obs[-1]


def test_the_rest_is_spread_evenly_not_taken_from_the_start():
    got = [int(o["obs_id"][1:]) for o in epoch_select.select(_listing(56), 30)]
    assert got == sorted(got) and len(set(got)) == 30
    assert max(got) == 55, "the latest epochs must not be dropped"
    gaps = [b - a for a, b in zip(got, got[1:], strict=False)]
    assert max(gaps) - min(gaps) <= 1, gaps


def test_every_release_is_represented_even_when_one_is_short():
    rel = ["dr1"] * 54 + ["qr3"] * 2
    got = epoch_select.select(_listing(56, rel), 30)
    assert {o["release"] for o in got} == {"dr1", "qr3"} and len(got) == 30
    rel2 = ["dr1"] * 40 + ["qr3"] * 10 + ["dr1"] * 6
    assert {o["release"] for o in epoch_select.select(_listing(56, rel2), 12)} == {"dr1", "qr3"}


def test_the_choice_is_deterministic_and_a_short_list_is_kept_whole():
    assert epoch_select.select(_listing(56), 30) == epoch_select.select(_listing(56), 30)
    assert len(epoch_select.select(_listing(10), 30)) == 10


def test_a_capped_analysis_names_the_dates_it_spans():
    cap = _run_dated(56, 30)["epoch_cap"]
    assert cap["used"] == 30 and cap["available"] == 56
    assert cap["first_date"] == "2025-01-01" and cap["last_date"] == "2025-02-28"


# Same as _run, but over the dated listing and with extra analysis options passed through.
def _run_dated(n, limit, **kw):
    def fail(*a, **k):
        raise RuntimeError("no cutout in this test")
    man = {"archive_status": "cached", "sources": [], "observations": _listing(n)}
    return pipeline.analyze(1.0, 2.0, "SPHEREx-D1", limit, query_archive=lambda ra, dec: man, fetch_cutout=fail, **kw)


def test_stored_cutouts_are_all_used_without_a_cap(monkeypatch):
    monkeypatch.setattr(pipeline.cutouts, "is_cached", lambda *a, **k: True)
    loaded = pipeline.load_epochs(1.0, 2.0, "SPHEREx-D1", 30, query_archive=lambda ra, dec: {"archive_status": "cached", "sources": [], "observations": _listing(56)},
                                  fetch_cutout=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")), all_if_cached=True)
    assert loaded["n_requested"] == 56 and loaded["cap_dates"] == {}
    monkeypatch.setattr(pipeline.cutouts, "is_cached", lambda u, *a, **k: u != "u7")
    loaded = pipeline.load_epochs(1.0, 2.0, "SPHEREx-D1", 30, query_archive=lambda ra, dec: {"archive_status": "cached", "sources": [], "observations": _listing(56)},
                                  fetch_cutout=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")), all_if_cached=True)
    assert loaded["n_requested"] == 30, "one missing cutout means a download, so the cap applies"

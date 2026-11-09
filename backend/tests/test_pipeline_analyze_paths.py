"""Pair bookkeeping of pipeline.analyze with stubbed loading, comparison and compatibility (no network, no files)."""
from types import SimpleNamespace as NS

from hipparchus import pipeline


# Minimal epoch record with the given index.
def _ep(i):
    return NS(obs_id=f"o{i}", mjd=60000.0 + i, date_obs="d", wavelength_um=1.0, bandwidth_um=0.01,
              wavelength_source="header", usable=True, issues=[])


def test_analyze_sorts_pairs_and_counts_refusals(monkeypatch):
    epochs = [_ep(3), _ep(1), _ep(2)]  # deliberately unsorted
    loaded = {"manifest": {"archive_status": "ok"}, "epochs": epochs,
              "provenance": {e.obs_id: {} for e in epochs}, "failed": []}
    monkeypatch.setattr(pipeline, "load_epochs", lambda *a, **k: loaded)

    # Comparability check that accepts one fixed pair as a null test and no other.
    def fake_compat(a, b):
        pair = (a.obs_id, b.obs_id)
        if pair == ("o1", "o2"):
            return NS(comparable=True, kind="null_test", codes=[])
        if pair == ("o1", "o3"):
            return NS(comparable=False, kind=None, codes=["WAVELENGTH", "WAVELENGTH"])
        return NS(comparable=True, kind="comparison", codes=[])  # o2-o3 is refused only after alignment

    monkeypatch.setattr(pipeline, "compatibility", fake_compat)
    monkeypatch.setattr(pipeline, "compare", lambda a, b, v=None: {"verdict": {"comparable": False, "codes": ["NO_SKY"]}}
                        if (a.obs_id, b.obs_id) == ("o2", "o3") else {"verdict": {"comparable": True}, "pair": (a.obs_id, b.obs_id)})
    out = pipeline.analyze(10.0, 20.0, "D1")
    assert [e["obs_id"] for e in out["epochs"]] == ["o1", "o2", "o3"]
    assert out["n_epochs"] == 3 and out["n_usable"] == 3
    assert out["refused_pairs"] == {"WAVELENGTH": 1, "NO_SKY": 1}
    assert len(out["null_tests"]) == 1 and out["comparisons"] == []
    assert "fov_arcmin" not in out

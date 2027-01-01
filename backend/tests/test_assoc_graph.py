"""The EXPERIMENTAL graph association: same interface as the default linking, no false tracklets, evidence file consistent."""
import json
from pathlib import Path

import numpy as np

from hipparchus import assoc_graph as AG
from hipparchus import linking as LK

ROOT = Path(__file__).resolve().parents[2]


# Linking limits used by the synthetic fields.
def _params():
    return LK.LinkParams(v_max_arcsec_h=50, dt_max_hours=30, stationary_dt_hours=6, v_min_arcsec_h=2.0)


# Synthetic field with two movers, static sources and a few spurious detections.
def _field(seed=0):
    mv = [dict(rate_arcsec_h=10.0, pa_deg=40.0, ra=200.0, dec=-8.0),
          dict(rate_arcsec_h=20.0, pa_deg=130.0, ra=200.01, dec=-8.01)]
    return LK.synthetic_field(np.random.default_rng(seed), movers=mv, n_static=20, n_spurious_per_exposure=2)


def test_prune_completes_the_movers_without_false_tracklets():
    det, truth = _field()
    sc = LK.score_against_truth(AG.link_graph(det, _params()), truth)
    assert sc["n_complete"] == sc["n_findable"] == 2
    assert sc["n_false"] == 0


def test_chains_variant_reports_no_false_tracklets_even_when_it_fragments():
    det, truth = _field()
    sc = LK.score_against_truth(AG.link_graph(det, _params(), use="chains"), truth)
    assert sc["n_false"] == 0


def test_prune_only_removes_edges():
    src = np.array([0, 1, 2]); dst = np.array([1, 2, 3]); succ = np.array([1, -1, -1])
    s, d = AG.prune_edges(src, dst, succ)
    assert list(zip(s, d)) == [(0, 1), (1, 2)]


def test_evidence_file_is_labelled_and_summary_matches_rows():
    ev = json.loads((ROOT / "submission/evidence/assoc_graph_comparison.json").read_text())
    assert ev["label"] == "SIMULATED / EXPERIMENTAL"
    for name, s in ev["summary"].items():
        rows = [r for r in ev["rows"] if r["method"] == name]
        assert s["complete"] == sum(r["complete"] for r in rows)
        assert s["false"] == sum(r["false"] for r in rows)

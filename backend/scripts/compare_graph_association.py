"""EXPERIMENTAL: graph-based association (ADV-16) against the default linking, on identical SIMULATED fields.

Stage: Link (a comparison of two association methods; the default linking stays the default).
Inputs : none (synthetic fields from hipparchus.linking.synthetic_field, fixed seeds).
Outputs: submission/evidence/assoc_graph_comparison.json and a short table on stdout.

Three methods run on every field:
* default : linking.link_detections (grow search over the triple-compatible edge graph).
* chains  : assoc_graph.link_graph(use="chains"): one minimum-cost assignment per middle node; the chains of chosen links are the candidates.
* prune   : assoc_graph.link_graph(use="prune"): the assignment removes edges nobody chose, then the usual grow search runs on the rest.

SIMULATED data only. No real-field comparison was made (that needs stored detections and Horizons ephemerides).
Run:  python scripts/compare_graph_association.py     (about 1-2 min, offline)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import assoc_graph as AG  # noqa: E402
from hipparchus import linking as LK  # noqa: E402

OUT = ROOT / "submission" / "evidence" / "assoc_graph_comparison.json"
# Fixed settings: seeds, clutter levels, simulated movers, link parameters and the methods compared.
SEEDS = (0, 1, 2, 3, 4)
CLUTTER = (2, 6, 12)            # spurious detections per exposure
MOVERS = [dict(rate_arcsec_h=10.0, pa_deg=40.0, ra=200.0, dec=-8.0),
          dict(rate_arcsec_h=20.0, pa_deg=130.0, ra=200.01, dec=-8.01),
          dict(rate_arcsec_h=6.0, pa_deg=250.0, ra=199.99, dec=-7.99)]
PARAMS = dict(v_max_arcsec_h=50, dt_max_hours=30, stationary_dt_hours=6, v_min_arcsec_h=2.0)
METHODS = {"default": LK.link_detections,
           "chains": lambda d, p: AG.link_graph(d, p, "chains"),
           "prune": AG.link_graph}


# Run every method on every simulated field and total the scores per method.
def run() -> dict:
    p = LK.LinkParams(**PARAMS)
    rows = []
    for clutter in CLUTTER:
        for seed in SEEDS:
            det, truth = LK.synthetic_field(np.random.default_rng(seed), movers=MOVERS, n_static=60,
                                            n_spurious_per_exposure=clutter)
            for name, fn in METHODS.items():
                t0 = time.perf_counter()
                res = fn(det, p)
                dt = time.perf_counter() - t0
                sc = LK.score_against_truth(res, truth)
                rows.append(dict(clutter=clutter, seed=seed, method=name, status=res.status,
                                 findable=sc["n_findable"], complete=sc["n_complete"], reported=sc["n_reported"],
                                 false=sc["n_false"], contaminated=sc["n_contaminated"], junk=sc["n_junk"],
                                 seconds=round(dt, 3)))
    # Totals per method over all fields.
    summary = {}
    for name in METHODS:
        r = [x for x in rows if x["method"] == name]
        summary[name] = dict(fields=len(r), findable=sum(x["findable"] for x in r),
                             complete=sum(x["complete"] for x in r), reported=sum(x["reported"] for x in r),
                             false=sum(x["false"] for x in r), contaminated=sum(x["contaminated"] for x in r),
                             seconds_total=round(sum(x["seconds"] for x in r), 2))
    return dict(label="SIMULATED / EXPERIMENTAL", note="Synthetic fields only. The default linking remains the default; "
                "no real-field comparison was made.", params=PARAMS, seeds=list(SEEDS), clutter_per_exposure=list(CLUTTER),
                n_movers=len(MOVERS), summary=summary, rows=rows)


# Run the comparison, write the JSON and print one line per method.
def main() -> None:
    out = run()
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    for k, v in out["summary"].items():
        print(f"{k:8s} complete {v['complete']}/{v['findable']}  reported {v['reported']}  false {v['false']}  "
              f"contaminated {v['contaminated']}  {v['seconds_total']} s")
    print("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()

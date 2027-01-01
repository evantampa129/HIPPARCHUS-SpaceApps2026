"""Can the retained data support time-series methods? (real data, descriptive)

SPHEREx sees a star at a different wavelength on every visit, and our pair rule
only compares exposures within half a channel width. For each benchmark object
we count, per detector, the visits (exposures > 0.5 d apart) and the largest set
of exposures whose wavelengths all lie within half the narrowest channel width
of each other: that is the longest series of repeated measurements of one
physical quantity. Lomb-Scargle or a Gaussian process needs far more than the
handful of points this produces. Offline, from data/cache/benchmark/results.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

# Cached per-object benchmark results in, cadence audit file out.
ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "data" / "cache" / "benchmark" / "results"
OUT = ROOT / "submission" / "benchmark" / "cadence_audit.json"


# Longest run of visits that all sit at one wavelength, returned as (visit count, span in days).
def longest_same_wavelength_series(lam, band, mjd):
    # We slide a window in wavelength; a window holds exposures whose wavelengths
    # are all within half of the smallest channel width among them.
    order = np.argsort(lam)
    lam, band, mjd = lam[order], band[order], mjd[order]
    best = (0, 0.0)
    for i in range(len(lam)):
        for j in range(i, len(lam)):
            if lam[j] - lam[i] > 0.5 * band[i:j + 1].min():
                break
            t = np.sort(mjd[i:j + 1])
            # Exposures within half a day are one visit.
            visits = 1 + int(np.sum(np.diff(t) > 0.5)) if len(t) else 0
            if visits > best[0]:
                best = (visits, float(t[-1] - t[0]))
    return best


# Count visits and the longest same-wavelength series for every cached object and write the audit.
def main() -> None:
    per = {}
    for f in sorted(RESULTS.glob("*.json")):
        r = json.loads(f.read_text())
        eps = [e for e in r["epochs"] if e.get("usable")]
        if not eps:
            per[f.stem] = {"usable_exposures": 0}
            continue
        mjd = np.array([e["mjd"] for e in eps])
        lam = np.array([e["wavelength_um"] for e in eps])
        band = np.array([e["bandwidth_um"] for e in eps])
        t = np.sort(mjd)
        visits = 1 + int(np.sum(np.diff(t) > 0.5))
        n_vis, span = longest_same_wavelength_series(lam, band, mjd)
        per[f.stem] = {"usable_exposures": len(eps), "visits": visits, "time_span_days": float(t[-1] - t[0]),
                       "longest_same_wavelength_series_visits": n_vis, "its_span_days": span}
    vals = [v["longest_same_wavelength_series_visits"] for v in per.values() if v.get("usable_exposures")]
    out = {"schema_version": 1, "label": "REAL data, descriptive", "per_object": per,
           "longest_series_visits_median": float(np.median(vals)), "longest_series_visits_max": int(max(vals)),
           "note": "Visits = groups of exposures more than 0.5 d apart. One detector per object (as retained)."}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("longest_series_visits_median", "longest_series_visits_max")}),
          {k: (v.get("visits"), v.get("longest_same_wavelength_series_visits")) for k, v in per.items()})


if __name__ == "__main__":
    main()

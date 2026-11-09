"""Why do some fit stars have few compatible comparison pairs? Fit stars only; no holdout star is opened.

For every fit star it takes the suitable exposures recorded by measure_calibration_stars_full.py and asks, pair by pair,
which production rule (compare.compatibility) refuses the pair, and how the wavelengths, detectors and times of the
exposures are distributed. It measures nothing new and changes no rule.
Output: submission/benchmark/calibration_pair_scarcity.json
"""
from __future__ import annotations

import json
from collections import Counter

import numpy as np
from hipparchus import archive, compare, cutouts, quality
from hipparchus.compare import SAME_VISIT_DAYS
from scripts.analyze_calibration_fit import BENCH, ROWS, fit_stars
from scripts.probe_calibration_photometry import CACHE, DETECTOR

OUT = BENCH / "calibration_pair_scarcity.json"


# For each fit star, count which production rule refuses each pair of suitable exposures.
def main() -> None:
    survey = json.loads((BENCH / "calibration_coverage_v3.json").read_text())
    out = {"label": "MEASURED, fit stars only; reasons are the production compatibility codes", "stars": {}}
    for s in fit_stars():
        c = survey["candidates"][s]
        rows = {json.loads(l)["obs_id"]: json.loads(l) for l in (ROWS / f"{s}.jsonl").read_text().splitlines()}
        manifest = archive.query(c["ra"], c["dec"], timeout=60, retries=2, manifest_dir=CACHE)
        url = {o["obs_id"]: o["access_url"] for o in manifest["observations"] if o["detector"] == DETECTOR}
        suit = [i for i, r in rows.items() if r["suitable"]]
        # Load the cached cutout of every suitable exposure.
        eps = {i: quality.load(cutouts.fetch(url[i], c["ra"], c["dec"])["path"], i, c["ra"], c["dec"], None) for i in suit}
        order = sorted(suit, key=lambda i: eps[i].mjd)
        # Tally refusal reasons and pair kinds over all pairs of suitable exposures.
        reasons, kinds, dlam_ok_pairs = Counter(), Counter(), []
        for i, a in enumerate(order):
            for b in order[i + 1:]:
                v = compare.compatibility(eps[a], eps[b])
                kinds[v.kind] += 1
                for code in v.codes:
                    reasons[code] += 1
        lam = np.array([eps[i].wavelength_um for i in order])
        t = np.array([eps[i].mjd for i in order])
        width = np.array([eps[i].bandwidth_um for i in order])
        # We count how many suitable exposures have another suitable exposure within the allowed wavelength window at all.
        partners = []
        for i, a in enumerate(order):
            lim = compare.MAX_DLAMBDA_FRACTION * np.minimum(width[i], width)
            near = (np.abs(lam - lam[i]) <= lim) & (np.abs(t - t[i]) >= SAME_VISIT_DAYS)
            partners.append(int(near.sum()))
        # Per-star summary of pair kinds, refusal codes, wavelength spread and time span.
        out["stars"][s] = {
            "n_records": len(rows), "n_suitable": len(suit), "n_pairs_total": len(order) * (len(order) - 1) // 2,
            "pair_kinds": dict(kinds), "refusal_codes": dict(reasons),
            "suitable_exposures_with_no_partner": int(sum(p == 0 for p in partners)),
            "wavelength_um": {"min": float(lam.min()), "max": float(lam.max()), "n_distinct_at_0.01um": len(set(np.round(lam, 2)))},
            "mjd_span_days": float(t.max() - t.min()), "n_visits_gap_0.5d": int(1 + np.sum(np.diff(t) >= SAME_VISIT_DAYS)),
            "median_bandwidth_um": float(np.median(width)),
        }
        print(s, out["stars"][s]["n_suitable"], out["stars"][s]["pair_kinds"], out["stars"][s]["suitable_exposures_with_no_partner"], flush=True)
    OUT.write_text(json.dumps(out, indent=1, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()

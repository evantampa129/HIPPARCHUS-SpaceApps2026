"""Role-swap test of the stable-pair flux bias (offline, measured on real D1 cutouts).

The stable stars come out about 1% fainter in the later epoch. If that were real
it would flip sign when the two epochs swap roles. Here we measure every
retained stable-star pair three ways: the production compare() (later epoch
interpolated onto the earlier grid), the same comparison with the roles
swapped (epoch a interpolated), and native-grid photometry. Native forward and
swapped ratios are exact reciprocals by construction, so only one is reported. Output: per-star medians of
ratio - 1, the swap sum, flagged pairs at |z| >= 5 and the robust spread of z.
"""

from __future__ import annotations

import argparse
import json
import warnings
from pathlib import Path

import numpy as np
from diagnose_stable_false_alarms import CACHE, ROOT, load_epochs
from hipparchus.cache_io import atomic_write
from hipparchus.compare import DETECTION_SIGMA, compare, native_photometry

# Stable stars with enough retained pairs for the role-swap test.
OBJECTS = ("p330e", "p177d", "g191b2b", "gd71", "gd153")


# Robust spread of a sample: 1.4826 times the median absolute deviation.
def robust_sd(v):
    return float(1.4826 * np.median(np.abs(v - np.median(v))))


# Measure every retained pair three ways per star and write the per-star summary JSON.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=ROOT / "data" / "cache" / "benchmark" / "reprojection_bias.rerun.json")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    stars = {}
    for oid in OBJECTS:
        r = json.loads((CACHE / "results" / f"{oid}.json").read_text())
        eps = load_epochs(r)
        rows = []
        for c in r["comparisons"]:
            if c["a"] not in eps or c["b"] not in eps:
                continue
            a, b = eps[c["a"]], eps[c["b"]]
            # We run the production comparison both ways round. A real change of the star flips
            # sign under the swap; a deficit from resampling whichever epoch is "b" does not.
            f, fs, nf = compare(a, b), compare(b, a), native_photometry(a, b)
            if f.get("flux_ratio") and fs.get("flux_ratio") and nf.get("flux_ratio"):
                rows.append((f["flux_ratio"] - 1, fs["flux_ratio"] - 1, nf["flux_ratio"] - 1,
                             f["significance"], nf["significance"]))
        x = np.array(rows)
        stars[oid] = {
            "pairs": len(x),
            "reprojected_median_ratio_minus_1_pct": float(np.median(x[:, 0]) * 100),
            "reprojected_swapped_median_ratio_minus_1_pct": float(np.median(x[:, 1]) * 100),
            "native_median_ratio_minus_1_pct": float(np.median(x[:, 2]) * 100),
            "reprojected_flagged": int(np.sum(np.abs(x[:, 3]) >= DETECTION_SIGMA)),
            "native_flagged": int(np.sum(np.abs(x[:, 4]) >= DETECTION_SIGMA)),
            "reprojected_z_robust_sd": robust_sd(x[:, 3]),
            "native_z_robust_sd": robust_sd(x[:, 4]),
        }
        print(oid, stars[oid], flush=True)
    out = {"schema_version": 2, "label": "MEASURED on real SPHEREx D1 cutouts; native photometry is EXPERIMENTAL",
           "objects": list(OBJECTS), "per_star": stars,
           "native_status": ("EXPERIMENTAL: removes the resampling but has no centroiding and whole-pixel apertures; "
                             "per-star medians are not all below 0.3% and its robust z spread is not better than production."),
           "note": ("The published benchmark and detection rule use compare(). This comparison includes held-out "
                    "stable stars, so it is descriptive and does not select a method.")}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(args.output, (json.dumps(out, indent=1, allow_nan=False) + "\n").encode())


if __name__ == "__main__":
    main()

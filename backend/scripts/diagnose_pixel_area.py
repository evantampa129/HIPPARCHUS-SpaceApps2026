"""Does the pixel solid angle explain the residual bias of native-grid photometry?

SPHEREx images are surface brightness (MJy/sr). A flux density is the sum of
I_i * Omega_i over the aperture. compare() puts both epochs on epoch a's grid,
so both sums use a's pixel areas and the solid angle cancels in the ratio.
native_photometry() sums each epoch on its own pixels; if the star sits where
the pixels are larger in one epoch (optical distortion, OMEGA_STDDEV is about
0.5% of OMEGA_MEDIAN), the ratio of raw sums is biased by Omega_a / Omega_b.

Acceptance fixed before running (the same test native photometry already
failed): with the solid-angle correction, every stable star must have
|median ratio - 1| < 0.3% and the robust spread of z must be no larger than
production's for that star. Stable stars include held-out data, so a pass
would still be descriptive; production stays unchanged either way.
"""

from __future__ import annotations

import json
import warnings

import numpy as np
from diagnose_stable_false_alarms import CACHE, ROOT, load_epochs
from hipparchus.compare import DETECTION_SIGMA, compare, native_photometry
from hipparchus.quality import pixel_area_arcsec2

OBJECTS = ("p330e", "p177d", "g191b2b", "gd71", "gd153")
OUT = ROOT / "submission" / "benchmark" / "pixel_area_native.json"


# Robust standard deviation (1.4826 x MAD).
def robust_sd(v):
    v = np.asarray(v, float)
    return float(1.4826 * np.median(np.abs(v - np.median(v))))


# Compare native-grid photometry with and without the pixel solid-angle correction for each stable star.
def main() -> None:
    warnings.filterwarnings("ignore")
    per = {}
    for oid in OBJECTS:
        r = json.loads((CACHE / "results" / f"{oid}.json").read_text())
        eps = load_epochs(r)
        rows = []
        for c in r["comparisons"]:
            if c["a"] not in eps or c["b"] not in eps:
                continue
            a, b = eps[c["a"]], eps[c["b"]]
            n = native_photometry(a, b)
            if not n.get("flux_ratio"):
                continue
            p = compare(a, b)
            bx, by = n["b_position"]
            om_a, om_b = pixel_area_arcsec2(a.wcs, a.x, a.y), pixel_area_arcsec2(b.wcs, bx, by)
            # Ratio of the pixel areas of epoch b and epoch a at the target.
            k = om_b / om_a
            fa, fb = n["flux_a"], n["flux_b"]
            # We scale b's sum by its pixel area relative to a's, so both are fluxes in the same units.
            corr_ratio = fb["flux"] * k / fa["flux"]
            corr_z = (fb["flux"] * k - fa["flux"]) / np.hypot(fa["flux_err"], fb["flux_err"] * k)
            rows.append((n["flux_ratio"] - 1, corr_ratio - 1, n["significance"], corr_z, p["significance"], k - 1))
        x = np.array(rows)
        per[oid] = {"pairs": len(x),
                    "native_median_ratio_minus_1_pct": float(np.median(x[:, 0]) * 100),
                    "native_area_corrected_median_ratio_minus_1_pct": float(np.median(x[:, 1]) * 100),
                    "area_ratio_minus_1_pct_median": float(np.median(x[:, 5]) * 100),
                    "area_ratio_minus_1_pct_p16_p84": [float(np.percentile(x[:, 5], 16) * 100), float(np.percentile(x[:, 5], 84) * 100)],
                    "corr_between_area_ratio_and_native_ratio": float(np.corrcoef(x[:, 5], x[:, 0])[0, 1]),
                    "native_z_robust_sd": robust_sd(x[:, 2]), "corrected_z_robust_sd": robust_sd(x[:, 3]),
                    "production_z_robust_sd": robust_sd(x[:, 4]),
                    "native_flagged": int(np.sum(np.abs(x[:, 2]) >= DETECTION_SIGMA)),
                    "corrected_flagged": int(np.sum(np.abs(x[:, 3]) >= DETECTION_SIGMA)),
                    "production_flagged": int(np.sum(np.abs(x[:, 4]) >= DETECTION_SIGMA))}
        print(oid, per[oid], flush=True)
    # Acceptance rule: every star within 0.3% after the correction, with no larger z spread than production.
    passed = all(abs(v["native_area_corrected_median_ratio_minus_1_pct"]) < 0.3
                 and v["corrected_z_robust_sd"] <= v["production_z_robust_sd"] for v in per.values())
    out = {"schema_version": 1, "label": "MEASURED on real SPHEREx D1 cutouts; descriptive (stable stars include held-out data)",
           "acceptance": "all stars |median| < 0.3% and corrected robust z SD <= production", "passed": passed,
           "per_star": per}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print("passed:", passed)


if __name__ == "__main__":
    main()

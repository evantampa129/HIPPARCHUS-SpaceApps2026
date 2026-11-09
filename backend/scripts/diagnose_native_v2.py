"""EXPERIMENTAL native-grid photometry v2 against production and native v1, on identical pairs.

v2 (compare.native_photometry_v2): Gaussian centroid on each native grid with a
WCS fallback, exact sub-pixel aperture overlap (r = 2 px, as in production),
sigma-clipped sky with flagged pixels and detected neighbours excluded, and
err^2 = sum w^2 VAR + (sum w)^2 sigma_sky^2 / n_sky_eff.

Acceptance, written before the first run and unchanged from the existing
reprojection-bias test: for ALL five stable stars (p330e, p177d, g191b2b, gd71,
gd153) |median(ratio - 1)| < 0.3% AND the robust SD of z (1.4826 MAD) is no
larger than production's for that star. The criterion is unchanged; there is
one post hoc change (the centroid width, below), disclosed.
The stable stars include held-out data, so a pass or fail here is descriptive
and does not select the published method (production compare() is unchanged).

Run history. Run 1 fitted the Gaussian width (bounds 0.4 to 3 px): every fit
hit the lower bound, because the true core sigma is 0.35-0.39 px, and was
rejected, so all pairs fell back to the WCS position. Its numbers are kept in
"run1_sigma_free" in the output. Run 2 fixes the width at 0.5 px (compare.PSF_SIGMA_PX);
that is the only change, and run 2 is the one judged against the acceptance rule.
"""

from __future__ import annotations

import json
import warnings

import numpy as np
from diagnose_stable_false_alarms import CACHE, ROOT, load_epochs
from hipparchus.cache_io import atomic_write
from hipparchus.compare import (
    DETECTION_SIGMA,
    compare,
    native_photometry,
    native_photometry_v2,
)

OBJECTS = ("p330e", "p177d", "g191b2b", "gd71", "gd153")
OUT = ROOT / "submission" / "benchmark" / "native_photometry_v2.json"
# Acceptance tolerance, in percent, for the median flux-ratio bias.
TOL_PCT = 0.3
# Run 1 (width free, every centroid fit rejected so all pairs used the WCS position), kept for the record.
RUN1 = {"p330e": {"v2_median_ratio_minus_1_pct": -0.07, "v2_z_robust_sd": 1.747, "centroid_fallback_pairs": 126, "pairs": 126, "pass": False}, "p177d": {"v2_median_ratio_minus_1_pct": -0.291, "v2_z_robust_sd": 1.944, "centroid_fallback_pairs": 72, "pairs": 72, "pass": False}, "g191b2b": {"v2_median_ratio_minus_1_pct": -0.016, "v2_z_robust_sd": 3.004, "centroid_fallback_pairs": 53, "pairs": 53, "pass": False}, "gd71": {"v2_median_ratio_minus_1_pct": -0.586, "v2_z_robust_sd": 1.059, "centroid_fallback_pairs": 48, "pairs": 48, "pass": False}, "gd153": {"v2_median_ratio_minus_1_pct": 0.89, "v2_z_robust_sd": 1.547, "centroid_fallback_pairs": 60, "pairs": 60, "pass": False}}


# Robust standard deviation (1.4826 x MAD).
def robust_sd(v):
    v = np.asarray(v, float)
    return float(1.4826 * np.median(np.abs(v - np.median(v))))


# Summary statistics of flux ratios and z-scores for one method.
def summarise(ratio, z):
    ratio, z = np.asarray(ratio), np.asarray(z)
    # We report the flux-ratio scatter next to z, so that a z failure can be traced to the fluxes or to the errors.
    return {"median_ratio_minus_1_pct": float(np.median(ratio - 1) * 100), "z_robust_sd": robust_sd(z),
            "ratio_robust_sd_pct": robust_sd(ratio) * 100,
            "median_pair_error_pct": float(np.nanmedian(np.abs((ratio - 1) / np.where(z == 0, np.nan, z))) * 100),
            "flagged_abs_z_ge_5": int(np.sum(np.abs(z) >= DETECTION_SIGMA))}


# Run production, native v1 and native v2 on the same pairs of each stable star and judge v2 against the acceptance rule.
def main() -> None:
    warnings.filterwarnings("ignore")
    per, ok_all = {}, True
    for oid in OBJECTS:
        r = json.loads((CACHE / "results" / f"{oid}.json").read_text())
        eps = load_epochs(r)
        rows, n_candidates, fb, nbf, refused = [], 0, 0, 0, 0
        for c in r["comparisons"]:
            if c["a"] not in eps or c["b"] not in eps:
                continue
            a, b = eps[c["a"]], eps[c["b"]]
            n_candidates += 1
            p, n1, n2 = compare(a, b), native_photometry(a, b), native_photometry_v2(a, b)
            if not (p.get("flux_ratio") and n1.get("flux_ratio")):
                continue
            if not n2.get("flux_ratio"):
                refused += 1
                continue
            fb += int(n2["centroid_fallback"])
            nbf += int(n2["neighbour_flag"])
            rows.append((p["flux_ratio"], p["significance"], n1["flux_ratio"], n1["significance"],
                         n2["flux_ratio"], n2["significance"], n2["centroid_fallback"], n2["neighbour_flag"]))
        x = np.array(rows, float)
        prod, v1, v2 = (summarise(x[:, i], x[:, i + 1]) for i in (0, 2, 4))
        # Pairs where v2 neither fell back to the WCS position nor flagged a neighbour.
        keep = (x[:, 6] == 0) & (x[:, 7] == 0)
        clean = summarise(x[keep, 4], x[keep, 5]) if keep.sum() > 5 else None
        # Acceptance rule: small median bias and no larger z spread than production.
        passed = bool(abs(v2["median_ratio_minus_1_pct"]) < TOL_PCT and v2["z_robust_sd"] <= prod["z_robust_sd"])
        ok_all &= passed
        per[oid] = {"pairs": len(x), "candidate_pairs": n_candidates, "v2_refused_pairs": refused,
                    "production": prod, "native_v1": v1, "native_v2": v2,
                    "v2_centroid_fallback_pairs": fb, "v2_neighbour_flagged_pairs": nbf,
                    "v2_excluding_fallback_and_flagged": clean, "pass": passed}
        print(oid, json.dumps(per[oid]), flush=True)
    out = {"schema_version": 1, "run1_sigma_free": RUN1, "label": "EXPERIMENTAL; descriptive only",
           "acceptance": f"all five stable stars: |median(ratio-1)| < {TOL_PCT}% and robust z SD <= production's",
           "per_star": per, "all_pass": bool(ok_all),
           "caveat": ("The stable stars include held-out data, so this comparison is descriptive and does not select "
                      "a method. The published benchmark and detection rule keep using compare()."),
           "why_it_fails": ("The flux ratios of v2 scatter as little as v1's (and as production's on P330E); the z "
                            "spread is larger because v2's formal errors are 1.2 to 3.2 times smaller than the "
                            "observed pair scatter. The error is essentially the VARIANCE plane and misses a 1-2% "
                            "per-exposure term. Centroiding moves the target by 0.03-0.05 px, the size of the "
                            "Gaussian-versus-ePSF model bias, and gives no measurable benefit."),
           "criterion_note": ("Production's z SD of 0.31 on P330E comes from an over-estimated error (unclipped annulus "
                              "variance with field stars), so 'z SD <= production' favours inflated errors. Noted, "
                              "not changed."),
           "limitations": ["Formal errors are too small by 1.2-3.2x; v2 must not be used for detection without a calibrated error term.",
                           "Neighbours blended into the target cluster are not separated.",
                           "Sky pixels are assumed independent; annulus scatter includes real sky structure.",
                           "Aperture overlap is supersampled 20x20 per pixel (area within 0.2% of pi r^2)."]}
    atomic_write(OUT, (json.dumps(out, indent=1, allow_nan=False) + "\n").encode())
    print("ALL PASS" if ok_all else "NOT ALL PASS")


if __name__ == "__main__":
    main()

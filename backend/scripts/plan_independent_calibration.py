"""Metadata-only feasibility study for a FUTURE, separately versioned calibration experiment. No FITS is downloaded or opened.

Inputs (all already on disk): the survey's archive metadata for 38 stars (calibration_coverage_v3.json and the cached archive
answers), the fit-side pair statistics of calibration_fit_uncertainty.json (7 fit stars; no holdout measurement is read),
and file sizes/times of the cutout cache for the cost estimate. Nothing about the protected holdout MEASUREMENTS is used.
Holdout-split stars enter only through the number of archive exposures and the ecliptic latitude of their field, which are
catalogue facts used for the visits-versus-latitude relation, never to choose or tune anything.

Questions: (1) how does the number of D1 exposures per field depend on ecliptic latitude, (2) what share of exposure pairs
passes the production wavelength rule, and how stable is that share, (3) how many suitable exposures does a star need before the
expected number of compatible pairs reaches a stated target, (4) how many stars does a future experiment need for the floor f
to be identifiable (the star-cluster bootstrap interval excluding zero) given the between-star spread seen in the fit stars,
(5) what would the acquisition cost.
Output: submission/benchmark/calibration_experiment_feasibility.json
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import astropy.units as u
import numpy as np
from astropy.coordinates import SkyCoord
from scripts.analyze_calibration_fit import BENCH, robust_floor

ROOT = Path(__file__).resolve().parents[2]
OUT = BENCH / "calibration_experiment_feasibility.json"
TARGET_PAIRS_MIN = 10          # the S1 requirement that failed for lds_749b; kept as the requirement of the new experiment
N_PAIR_TARGET_FOR_SAFETY = 15  # expected pairs we plan for, so that the count rarely falls below TARGET_PAIRS_MIN


# Estimate how many independent stars are needed for the calibration floor to be above zero.
def main() -> None:
    rng = np.random.default_rng(20261124)
    survey = json.loads((BENCH / "calibration_coverage_v3.json").read_text())
    fit = json.loads((BENCH / "calibration_fit_uncertainty.json").read_text())
    scar = json.loads((BENCH / "calibration_pair_scarcity.json").read_text())
    out = {"label": "METADATA-ONLY feasibility; fit-side statistics; estimates, not results", "rules_declared_before_the_numbers": {
        "min_compatible_pairs_per_star": TARGET_PAIRS_MIN, "planned_expected_pairs_per_star": N_PAIR_TARGET_FOR_SAFETY}}
    # (1) D1 exposures per field versus ecliptic latitude (archive metadata of all 38 fields)
    rows = []
    for name, c in survey["candidates"].items():
        if c.get("status") != "ok" and "coverage" not in c:
            continue
        cov = c["coverage"]["per_detector"].get("SPHEREx-D1", {})
        beta = SkyCoord(c["ra"] * u.deg, c["dec"] * u.deg).barycentrictrueecliptic.lat.deg
        rows.append({"star": name, "ecliptic_lat_deg": float(beta), "d1_exposures": cov.get("exposures", 0), "d1_visits": cov.get("visits", 0)})
    out["d1_exposures_vs_ecliptic_latitude"] = sorted(rows, key=lambda r: r["ecliptic_lat_deg"])
    lat = np.array([abs(r["ecliptic_lat_deg"]) for r in rows]); ex = np.array([r["d1_exposures"] for r in rows], float)
    bins = [(0, 30), (30, 60), (60, 75), (75, 90)]
    out["d1_exposures_by_abs_ecliptic_latitude"] = {f"{a}-{b}": {"n_fields": int(((lat >= a) & (lat < b)).sum()), "median_d1_exposures": float(np.median(ex[(lat >= a) & (lat < b)])) if ((lat >= a) & (lat < b)).any() else None,
                                                          "max_d1_exposures": float(ex[(lat >= a) & (lat < b)].max()) if ((lat >= a) & (lat < b)).any() else None} for a, b in bins}
    # (2) the share of exposure pairs that passes the production wavelength rule, from the fit stars (non-protected)
    tot = {s: v["n_pairs_total"] for s, v in scar["stars"].items()}
    ok = {s: v["pair_kinds"].get("comparison", 0) + v["pair_kinds"].get("null_test", 0) for s, v in scar["stars"].items()}
    share = {s: ok[s] / tot[s] for s in tot}
    p_all = sum(ok.values()) / sum(tot.values())
    out["pair_pass_share"] = {"pooled": p_all, "per_star": share, "min": min(share.values()), "max": max(share.values())}
    # does n(n-1)/2 * p predict the observed pairs per star?
    out["prediction_check"] = {s: {"suitable": scar["stars"][s]["n_suitable"], "observed_pairs": ok[s], "predicted_pairs_pooled_share": round(tot[s] * p_all, 1)} for s in tot}
    # (3) suitable exposures needed. Pairs are dependent (they share exposures), so we use the spread of the per-star share, not a binomial.
    share_lo = float(np.percentile(list(share.values()), 20))     # a pessimistic but not extreme share (20th percentile of 7 stars: interpolated)
    need = lambda p: int(np.ceil(0.5 + np.sqrt(0.25 + 2 * N_PAIR_TARGET_FOR_SAFETY / p)))
    suitable_frac = float(sum(v["n_suitable"] for v in scar["stars"].values()) / sum(v["n_records"] for v in scar["stars"].values()))
    out["required_exposures"] = {"suitable_fraction_in_fit_stars": suitable_frac, "pessimistic_pair_share_20th_percentile": share_lo,
                                 "suitable_exposures_for_expected_pairs_pooled": need(p_all), "suitable_exposures_for_expected_pairs_pessimistic": need(share_lo),
                                 "d1_exposures_needed_pooled": int(np.ceil(need(p_all) / suitable_frac)), "d1_exposures_needed_pessimistic": int(np.ceil(need(share_lo) / suitable_frac))}
    # (4) power: how many stars are needed for the star-cluster bootstrap interval of f to exclude zero, resampling the fit stars' pairs
    pairs = fit["pairs"]
    by = {}
    for p in pairs:
        if p.get("dflux_native") is not None and p.get("err_pair"):
            by.setdefault(p["star"], []).append(p)
    arrays = {s: tuple(np.array([p[k] for p in v], float) for k in ("dflux_native", "err_pair", "flux_a", "flux_b")) for s, v in by.items()}
    per_star_f = {s: robust_floor(*a) for s, a in arrays.items()}
    out["per_star_floor_f"] = per_star_f
    # One random draw of k stars, tested for a floor that stays above zero.
    def trial(k, m_cap):
        names = rng.choice(list(arrays), k)
        parts = []
        for s in names:
            d, e, fa, fb = arrays[s]
            idx = rng.choice(len(d), min(len(d), m_cap), replace=False)       # at most m_cap pairs per star, as a design parameter
            parts.append((d[idx], e[idx], fa[idx], fb[idx]))
        cat = lambda sel: np.concatenate([parts[i][j] for i in sel for j in range(1)]) if False else None
        # Floor value for a chosen set of stars.
        def f_of(sel):
            return robust_floor(*[np.concatenate([parts[i][j] for i in sel]) for j in range(4)])
        boots = [f_of(rng.integers(0, k, k)) for _ in range(100)]
        return np.percentile(boots, 2.5) > 0
    power = {}
    for k in (7, 10, 15, 20, 30):
        res = [trial(k, 40) for _ in range(40)]
        power[str(k)] = {"stars": k, "pairs_per_star_cap": 40, "share_of_trials_with_bootstrap_interval_excluding_zero": float(np.mean(res)), "trials": 40}
    out["power_of_floor_identifiability"] = {"method": "resample the 7 fit stars with replacement to k stars (at most 40 pairs each), star-cluster bootstrap 100 draws, 40 trials; the true floor is whatever the 7 stars show, so this is optimistic about independence of the new stars",
                                           "results": power}
    # (5) acquisition cost from the cache: size and rate of cutouts written today
    files = [p for p in (ROOT / "data" / "cache").glob("*.fits")]
    today = [p for p in files if time.time() - p.stat().st_mtime < 6 * 3600]
    sizes = np.array([p.stat().st_size for p in files], float)
    mt = np.array([p.stat().st_mtime for p in today]) if today else np.array([0.0])
    span_min = (mt.max() - mt.min()) / 60 if len(today) > 1 else None
    rate = len(today) / span_min if span_min else None
    out["acquisition_cost_estimates"] = {"cutout_mean_mb": float(sizes.mean() / 1e6), "cutout_median_mb": float(np.median(sizes) / 1e6), "cutouts_written_last_6h": len(today),
                                         "observed_cutouts_per_minute_two_workers_mixed_with_other_jobs": rate,
                                         "reading": "download volume and time for a design of S stars with E D1 exposures each is about S*E*mean_mb MB and S*E/rate minutes; the rate is an average over a busy period and not a guarantee"}
    OUT.write_text(json.dumps(out, indent=1, allow_nan=False, default=float) + "\n")
    print(json.dumps({k: out[k] for k in ("d1_exposures_by_abs_ecliptic_latitude", "pair_pass_share", "required_exposures", "power_of_floor_identifiability", "acquisition_cost_estimates")}, indent=1, default=float)[:4500])


if __name__ == "__main__":
    main()

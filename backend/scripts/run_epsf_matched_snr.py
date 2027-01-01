"""EXPERIMENTAL, SIMULATED: ePSF versus Gaussian injections at an equal expected S/N (version 2 of the ePSF study).

injection_epsf.json (version 1, unchanged) found ePSF-with-shot-noise 3.8 points
below the Gaussian at "formal S/N 5". Independent review showed that the shot
variance added to the variance map raised the error after the flux had been fixed,
so the variants did not share an expected S/N. Here the aperture flux is set from
the error the comparison will actually use (validation.matched_snr_injection), so
the label is the expected S/N, aperture flux / updated error.

Questions fixed in this script before the first run (no commit predates the run):

  Q1 (profile effect, primary). Completeness of epsf_shot minus gaussian_shot at
     expected S/N 5 and at 6, on identical positions. The effect is called
     supported only if, at the same level and with the same sign, the cluster
     bootstrap over earlier exposures, the cluster bootstrap over stars and the
     t interval over the five per-star differences all exclude 0.
  Q2 (convention control). gaussian_shot minus gaussian_noshot at the same levels.
     This is 0 in expectation once the S/N is matched; if the three intervals
     exclude 0 the matching failed and the run is not interpreted.
  Q3 (curve shift). Expected S/N at 50% completeness for every variant, by linear
     interpolation between levels, and epsf_shot minus gaussian_noshot, with a
     bootstrap over earlier exposures.

Variants (all share positions, pairs and seed with injection_epsf.json):
  gaussian_noshot, gaussian_shot, epsf_noshot, epsf_shot. "shot" means Gaussian
  noise of variance k * signal in the image and the same variance in the variance
  map, k fitted from the VARIANCE plane (validation.estimate_shot_scale, median
  over the later-epoch files that pass its fit).

Flux conventions reported, not run: the profiles have different aperture
fractions, so equal aperture flux (used here) is not equal total flux. We give
the aperture fraction per profile and the S/N shift that equal total flux would
imply, as a derived number.

Output: submission/benchmark/injection_epsf_matched_snr.json. Offline, from
retained results and checksum-verified cutouts. The published results are not touched.
"""

from __future__ import annotations

import argparse
import json
import time
import warnings
from pathlib import Path

import numpy as np
from diagnose_stable_false_alarms import CACHE, ROOT
from hipparchus import validation
from hipparchus.cache_io import atomic_write
from run_epsf_injection import MAX_PER_PAIR, empty_positions, load_epochs_paths, thin  # noqa: F401
from run_injection_completeness import OBJECTS, SEED
from scipy import stats

OUT = ROOT / "submission" / "benchmark" / "injection_epsf_matched_snr.json"
LEVELS = (3, 4, 5, 6, 7, 8)
VARIANTS = {"gaussian_noshot": ("gaussian", False), "gaussian_shot": ("gaussian", True),
            "epsf_noshot": ("epsf", False), "epsf_shot": ("epsf", True)}


def completeness_by_level(rows):
    """{level: array of 0/1 over the common positions, in a fixed order}."""
    return {s: np.array([float(r["recovered"]) for r in rows if r["snr_expected_target"] == s]) for s in LEVELS}


def s50(comp: dict) -> float:
    """Expected S/N at which completeness crosses 50%, linear between the two bracketing levels."""
    xs = np.array(LEVELS, float)
    ys = np.array([comp[s] for s in LEVELS])
    for i in range(len(xs) - 1):
        if ys[i] < 0.5 <= ys[i + 1]:
            return float(xs[i] + (0.5 - ys[i]) * (xs[i + 1] - xs[i]) / (ys[i + 1] - ys[i]))
    return float("nan")


def three_intervals(d, star, expo, n_boot):
    """Paired difference with the bootstrap over exposures, over stars and a t interval over per-star differences."""
    out = {"n_positions": len(d), "difference": float(d.mean())}
    out["bootstrap95_over_earlier_exposures"] = validation.cluster_bootstrap(d, expo, n_boot, SEED)
    out["bootstrap95_over_stars"] = validation.cluster_bootstrap(d, star, n_boot, SEED)
    per = np.array([d[star == o].mean() for o in OBJECTS if (star == o).any()])
    se = per.std(ddof=1) / np.sqrt(len(per))
    h = stats.t.ppf(0.975, len(per) - 1) * se
    out["per_star_differences"] = {o: float(d[star == o].mean()) for o in OBJECTS if (star == o).any()}
    out["t95_over_per_star_differences"] = [float(per.mean() - h), float(per.mean() + h)]
    ex = [lo > 0 or hi < 0 for lo, hi in (out["bootstrap95_over_earlier_exposures"], out["bootstrap95_over_stars"],
                                           out["t95_over_per_star_differences"])]
    out["excludes_zero_all_three"] = bool(all(ex))
    out["sign"] = int(np.sign(out["difference"]))
    return out


# Independent review of 24 Nov 2026; the numbers in this file are unchanged, their interpretation is.
INTERPRETATION_AFTER_REVIEW = {
    "label_vs_measured": "The label is the expected S/N on b's native grid. The pipeline measures about 0.99 of it after reprojection and the whole-pixel aperture (reviewer: 0.9918 Gaussian, 0.9902 ePSF), so the effective S/N at label 5 is about 4.96. Reviewer measurement, not in this file.",
    "power": "At S/N 5 the t interval over five stars is +-7.3 points (about 10 points detectable at 80% power); the exposure bootstrap is +-3.5 points. Each profile draws its own noise (no common random numbers). No effect of that size is detected; this does not show that there is none.",
    "not_excluded": "-1.7 points at S/N 6, and a 0.17% lower recovered flux for the ePSF in the continuous statistic (reviewer measurement).",
    "agreement_with_earlier_reviewer_rerun": "Consistent in sign and size with -0.2 points (-3.1 to +2.7), not a numerical reproduction: the like-for-like contrast there (ePSF with shot noise minus Gaussian without) is +1.9 points here."
}


# Compare the PSF models at matched signal-to-noise and write the result.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pairs-per-object", type=int, default=20)
    ap.add_argument("--boot", type=int, default=4000)
    ap.add_argument("--output", type=Path, default=OUT)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()

    # Same generator calls as run_injection_completeness.py and run_epsf_injection.py, so the same pairs come out.
    sel_rng = np.random.default_rng(SEED)
    pairs, epochs = [], {}
    for oid in OBJECTS:
        r = json.loads((CACHE / "results" / f"{oid}.json").read_text())
        eps = load_epochs_paths(r)
        comps = [c for c in r["comparisons"] if c["a"] in eps and c["b"] in eps]
        pick = sorted(sel_rng.choice(len(comps), size=min(args.pairs_per_object, len(comps)), replace=False))
        for i in pick:
            c = comps[i]
            pairs.append((oid, c["a"], c["b"]))
            epochs[(oid, c["a"])], epochs[(oid, c["b"])] = eps[c["a"]], eps[c["b"]]
    keys = [f"{o}:{a}->{b}" for o, a, b in pairs]
    v1 = json.loads((ROOT / "submission" / "benchmark" / "injection_epsf.json").read_text())
    same_pairs = keys == v1["pairs"]

    fits_b = {b: validation.estimate_shot_scale(epochs[(o, b)][1]) for o, a, b in pairs}
    good = [f for f in fits_b.values() if np.isfinite(f["k"]) and f["k"] > 0 and f["corr"] >= 0.5]
    k_shot = float(np.median([f["k"] for f in good]))
    same_k = abs(k_shot - v1["shot_noise"]["k_MJy_per_sr_used"]) < 1e-9

    thin_rng = np.random.default_rng(SEED + 1)
    cands = {key: empty_positions(epochs[(o, a)][0], epochs[(o, b)][0]) for (o, a, b), key in zip(pairs, keys)}
    chosen = thin(cands, thin_rng)
    n_chosen = sum(len(v) for v in chosen.values())
    same_positions = (sum(len(v) for v in cands.values()) == v1["positions"]["empty_sky_candidates"]
                      and n_chosen == v1["positions"]["after_independent_thinning"])
    print(f"{len(pairs)} pairs (same as v1: {same_pairs}), k = {k_shot:.5f} (same: {same_k}), "
          f"{n_chosen} positions (same count as v1: {same_positions})", flush=True)

    rows = {v: [] for v in VARIANTS}
    names = list(VARIANTS)
    for n, ((o, a, b), key) in enumerate(zip(pairs, keys)):
        pos = chosen[key]
        if not pos:
            continue
        ea, (eb, bp) = epochs[(o, a)][0], epochs[(o, b)]
        # A fresh generator per (pair, variant): every row is reproducible on its own.
        rngs = {nm: np.random.default_rng([SEED + 2, n, names.index(nm)]) for nm in names}
        res = validation.matched_snr_injection(ea, eb, bp, LEVELS, pos, VARIANTS, k_shot, rngs)
        for nm, lst in res.items():
            for q in lst:
                rows[nm].append({**q, "pair": key, "star": o, "exposure_a": a, "exposure_b": b})
        if (n + 1) % 10 == 0:
            print(f"  {n + 1}/{len(pairs)} pairs, {time.perf_counter() - t0:.0f}s", flush=True)

    # Positions where every variant produced a row at every level, in one order.
    def key_of(q): return (q["pair"], q["x"], q["y"])
    common = set.intersection(*[{key_of(q) for q in rows[v]} for v in VARIANTS])
    order = sorted(common)
    by = {v: {(key_of(q), q["snr_expected_target"]): q for q in rows[v]} for v in VARIANTS}
    lab = {v: {s: [by[v][(k, s)] for k in order] for s in LEVELS} for v in VARIANTS}
    star = np.array([by["epsf_shot"][(k, LEVELS[0])]["star"] for k in order])
    expo = np.array([by["epsf_shot"][(k, LEVELS[0])]["exposure_a"] for k in order])
    rec = {v: {s: np.array([float(q["recovered"]) for q in lab[v][s]]) for s in LEVELS} for v in VARIANTS}

    completeness = {v: {str(s): float(rec[v][s].mean()) for s in LEVELS} for v in VARIANTS}
    achieved = {v: {str(s): {"median": float(np.median([q["snr_expected_achieved"] for q in lab[v][s]])),
                             "min": float(np.min([q["snr_expected_achieved"] for q in lab[v][s]])),
                             "max": float(np.max([q["snr_expected_achieved"] for q in lab[v][s]]))} for s in LEVELS}
                for v in VARIANTS}
    err_ratio = {v: {str(s): float(np.median([q["err_updated"] / q["err_baseline"] for q in lab[v][s]]))
                     for s in LEVELS} for v in VARIANTS}
    aperture_fraction = {p: float(np.median([q["aperture_fraction"] for q in lab[f"{p}_shot"][5]])) for p in ("gaussian", "epsf")}

    # Difference in recovery between two models at one signal-to-noise level, with intervals.
    def diff(va, vb, s):
        return three_intervals(rec[va][s] - rec[vb][s], star, expo, args.boot)

    q1 = {str(s): diff("epsf_shot", "gaussian_shot", s) for s in (5, 6)}
    q2 = {str(s): diff("gaussian_shot", "gaussian_noshot", s) for s in (5, 6)}
    matching_ok = not any(v["excludes_zero_all_three"] for v in q2.values())
    supported = bool(matching_ok and all(v["excludes_zero_all_three"] for v in q1.values())
                     and q1["5"]["sign"] == q1["6"]["sign"])

    # Q3: the 50% crossing, bootstrap over earlier exposures (whole exposures are resampled).
    uniq = np.unique(expo)
    idx_by = [np.where(expo == u)[0] for u in uniq]
    brng = np.random.default_rng(SEED)
    boots = {v: [] for v in VARIANTS}
    boots_d = []
    for _ in range(args.boot // 4):
        pick = brng.integers(0, len(uniq), len(uniq))
        ii = np.concatenate([idx_by[p] for p in pick])
        c = {v: {s: rec[v][s][ii].mean() for s in LEVELS} for v in VARIANTS}
        for v in VARIANTS:
            boots[v].append(s50(c[v]))
        boots_d.append(s50(c["epsf_shot"]) - s50(c["gaussian_noshot"]))
    ci = lambda x: [float(np.nanpercentile(x, 2.5)), float(np.nanpercentile(x, 97.5))]
    s50_all = {v: {"snr_at_50pct": s50({s: rec[v][s].mean() for s in LEVELS}), "bootstrap95_over_earlier_exposures": ci(boots[v])}
               for v in VARIANTS}
    s50_diff = s50_all["epsf_shot"]["snr_at_50pct"] - s50_all["gaussian_noshot"]["snr_at_50pct"]
    shift_total_flux = aperture_fraction["gaussian"] / aperture_fraction["epsf"]

    out = {
        "schema_version": 1, "version": "v2 of injection_epsf.json (matched expected S/N)",
        "label": "SIMULATED injections into real SPHEREx D1 cutouts (every row simulated=True); EXPERIMENTAL",
        "supersedes_interpretation_of": "submission/benchmark/injection_epsf.json (numbers there are unchanged)",
        "questions_fixed_before_run": {
            "Q1": "epsf_shot minus gaussian_shot completeness at expected S/N 5 and 6; supported only if the bootstrap over "
                  "earlier exposures, the bootstrap over stars and the t interval over per-star differences all exclude 0 at "
                  "both levels with the same sign.",
            "Q2": "gaussian_shot minus gaussian_noshot: control for the S/N convention; the run is not interpreted if it excludes 0.",
            "Q3": "expected S/N at 50% completeness per variant and epsf_shot minus gaussian_noshot."},
        "seed": SEED, "levels_expected_snr": list(LEVELS), "n_pairs": len(pairs),
        "same_pairs_as_v1": same_pairs, "same_shot_scale_as_v1": same_k, "same_position_counts_as_v1": same_positions,
        "n_positions_common_to_all_variants": len(order),
        "shot_noise": {"k_MJy_per_sr": k_shot, "model": "Gaussian, variance k * signal, in the image and the variance map; "
                       "k is the median over the later-epoch files that pass the fit"},
        "snr_definitions": {
            "injected_flux": "aperture flux (r = 2 px) of the injected source; total flux is that divided by the aperture fraction",
            "snr_expected_target": "label: aperture flux / (error of compare() with the updated variance)",
            "snr_expected_achieved": "the same ratio computed from the final comparison; its spread shows how well the matching converged",
            "significance": "measured detection statistic of compare() after injection, noise included; recovered = significance >= 5"},
        "completeness": completeness,
        "snr_expected_achieved": achieved,
        "median_error_ratio_updated_over_baseline": err_ratio,
        "aperture_fraction_median": aperture_fraction,
        "Q1_epsf_shot_minus_gaussian_shot": q1,
        "Q2_gaussian_shot_minus_gaussian_noshot": q2,
        "Q2_convention_matched": matching_ok,
        "Q1_effect_supported": supported,
        "Q3_snr_at_50pct_completeness": s50_all,
        "Q3_epsf_shot_minus_gaussian_noshot": {"difference": s50_diff, "bootstrap95_over_earlier_exposures": ci(boots_d)},
        "derived_not_run_equal_total_flux": {
            "note": "Equal total flux instead of equal aperture flux would give the ePSF source a lower aperture flux by the "
                    "ratio of aperture fractions; this multiplies the S/N at 50% by the factor below (derived, not simulated).",
            "factor_on_epsf_snr_at_50pct": shift_total_flux},
        "interpretation_after_review": INTERPRETATION_AFTER_REVIEW,
        "limitations": [
            "Five stable stars and D1 only; the bootstrap over five stars is coarse and the t interval has 4 degrees of freedom.",
            "Gaussian shot noise with an empirical k (one value for all files, k varies by about +-12% with wavelength); not Poisson.",
            "The ePSF table is only about 6.6 px wide, so wings in the 4-7 px sky annulus are not tested.",
            "Completeness at a level equal to the detection threshold is sensitive to 1% convention changes; the 50% crossing "
            "is the more stable quantity.",
            "Thinning removes repeats of one (exposure, 5 px cell) key; positions in one exposure closer than 4 px can overlap."],
        "runtime_s": time.perf_counter() - t0,
    }
    atomic_write(args.output, (json.dumps(out, indent=1, allow_nan=False) + "\n").encode())
    print(json.dumps({k: out[k] for k in ("completeness", "Q2_convention_matched", "Q1_effect_supported",
                                          "Q3_epsf_shot_minus_gaussian_noshot")}, indent=1))


if __name__ == "__main__":
    main()

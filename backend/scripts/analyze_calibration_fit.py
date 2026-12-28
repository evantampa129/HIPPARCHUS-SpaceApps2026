"""Empirical uncertainty behaviour of production photometry on the FIT stars only; decides whether model v3 is feasible.

Reads only the fit side. The 5 holdout stars are refused by name; this script never opens
calibration_full_photometry_holdout_PROTECTED.json or the holdout rows in data/cache/calibration_full/.

Question: when two compatible exposures of the same constant-ish star are compared, is z = (flux_b - flux_a) / sqrt(err_a^2 + err_b^2)
distributed with robust scale 1 and median 0, and how does that depend on S/N, wavelength, release, exposure, star and the
reprojection that production compare() applies? A star's flux can change with wavelength, so only pairs that pass the production
compatibility rule (same detector, |dlambda| <= 0.5 channel, at least 0.5 day apart) are used; real variability is not excluded
and is reported as the star-level term, not removed.

Candidate model v3 (experimental, fit data only): err_true^2 = err^2 + f^2 * flux^2 per exposure, one fractional floor f.

Feasibility criteria, declared before the run on the full fit data (none is loosened afterwards):
  S1  at least 7 fit stars each with at least 10 comparison pairs and at least 200 comparison pairs in total
  S2  the pair S/N spans at least one decade between its 5th and 95th percentile
  S3  the floor f is identifiable: the star-cluster bootstrap 95% interval of f excludes 0, and its upper bound is at most 3 times its lower bound
  S4  stability: leaving any one star out moves f by less than a factor 2
  S5  the same floor applies to the native and the reprojected comparison within a factor 2 (otherwise two floors would be needed)
All five are required. Otherwise v3 stays BLOCKED, and the failed criteria are listed.

Acceptance criteria against the production baseline (nominal errors, f = 0), also declared before the run on the full fit data.
They are evaluated leave-one-star-out (f fitted on the other fit stars, applied to the held-out fit star), never in-sample, and
the protected holdout stars play no part:
  M1  pooled robust scale of z_model is within [0.9, 1.1]
  M2  |robust scale - 1| is smaller for the model than for the nominal baseline
  M3  the share of |z_model| <= 2 is within [0.93, 0.975] (the Gaussian value is 0.954)
  M4  at least 5 of the 7 fit stars have a held-out robust scale within [0.75, 1.33]
The official catalogue-level term of the SPHEREx Explanatory Supplement (Eq. 19: sigma^2 = sigma_Tractor^2 + (0.03 F)^2, applied to
catalogue uncertainties only, not to the VARIANCE image) is reported as a COMPARATIVE BENCHMARK (f = 0.03) next to the fitted f.
It is never applied to the production photometry here. Decision: EXPERIMENTAL_CANDIDATE only if S1-S5 and M1-M4 all hold,
otherwise BLOCKED with the failed criteria listed. There is no PRODUCTION decision: that needs the frozen model and an
independent evaluation on the holdout, which is outside this script.
Nothing here changes production photometry.

Output: submission/benchmark/calibration_fit_uncertainty.json
"""
from __future__ import annotations

import json
import time
import warnings
from collections import defaultdict
from pathlib import Path

import numpy as np
from hipparchus import archive, cutouts, quality
from hipparchus.cache_io import atomic_write
from hipparchus.compare import compare, compatibility
from hipparchus.falsealarm import robust_scale
from scripts.probe_calibration_photometry import CACHE, DETECTOR

# Locations of the benchmark files and the per-star photometry rows, and the bins used for the scale tables.
ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "submission" / "benchmark"
ROWS = ROOT / "data" / "cache" / "calibration_full"
OUT = BENCH / "calibration_fit_uncertainty.json"
SNR_BINS = ((0, 20), (20, 50), (50, 100), (100, 200), (200, 1e9))
WAVE_BINS = ((0.7, 0.85), (0.85, 0.95), (0.95, 1.05), (1.05, 1.2))


# Names of the fit stars that have usable photometry, with a guard that none of them is a holdout star.
def fit_stars() -> list[str]:
    probe = json.loads((BENCH / "calibration_photometric_feasibility.json").read_text())
    split = json.loads((BENCH / "calibration_coverage_v3.json").read_text())["proposed_split"]
    stars = list(probe["fit"]["feasible_names"])
    holdout = set(split["holdout"])
    if set(stars) & holdout or not set(stars) <= set(split["fit"]):
        raise ValueError("calibration sample violates the registered fit split")
    return stars


def robust_floor(dflux, err, fa, fb) -> float:
    """The f for which z_adj = dflux / sqrt(err^2 + f^2 (fa^2 + fb^2)) has robust scale 1 (0 if the nominal scale is already <= 1)."""
    def scale(f):
        return robust_scale(dflux / np.sqrt(err ** 2 + f ** 2 * (fa ** 2 + fb ** 2)))
    if scale(0.0) <= 1.0:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(60):                                   # the scale falls monotonically with f; bisection is enough
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if scale(mid) > 1.0 else (lo, mid)
    return 0.5 * (lo + hi)


def reprojected_fields(full: dict) -> dict:
    """The reprojected comparison from a compare() result, or {} when compare() refused the pair.

    compare() names these delta_flux, delta_flux_err and flux_b["flux"]. The first run of this analysis looked for other
    names and so never saw a reprojected comparison; tests/test_calibration_fit_analysis.py now runs the real compare()
    on a fixture pair and checks this function against it.
    """
    if "delta_flux" not in full:
        return {}
    return {"dflux_reproj": float(full["delta_flux"]), "err_reproj": float(full["delta_flux_err"]), "flux_b_reproj": float(full["flux_b"]["flux"])}


# Build every compatible exposure pair of one star, with native-grid and reprojected differences side by side.
def load_pairs(star: str, c: dict, rows: dict) -> list[dict]:
    manifest = archive.query(c["ra"], c["dec"], timeout=60, retries=2, manifest_dir=CACHE)
    url = {o["obs_id"]: o["access_url"] for o in manifest["observations"] if o["detector"] == DETECTOR}
    ids = [i for i, r in rows.items() if r["suitable"]]
    eps = {i: quality.load(cutouts.fetch(url[i], c["ra"], c["dec"])["path"], i, c["ra"], c["dec"], None) for i in ids}
    ordered = sorted(ids, key=lambda i: eps[i].mjd)
    out = []
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            v = compatibility(eps[a], eps[b])
            if not (v.comparable and v.kind == "comparison"):
                continue
            ra, rb = rows[a], rows[b]
            full = compare(eps[a], eps[b])
            fl = full.get("flux_a"), full.get("flux_b")
            # We keep the native-grid difference (each epoch on its own pixels) next to the one production compare() makes
            # after reprojecting b onto a's grid, so that the effect of the reprojection is a measured difference.
            err = float(np.hypot(ra["flux_err"], rb["flux_err"]))
            row = {"star": star, "obs_a": a, "obs_b": b, "visit_a": ra["visit_id"], "visit_b": rb["visit_id"], "release_a": ra["release"], "release_b": rb["release"],
                   "wavelength_um": 0.5 * (ra["wavelength_um"] + rb["wavelength_um"]), "dlambda_um": rb["wavelength_um"] - ra["wavelength_um"],
                   "dt_days": float(eps[b].mjd - eps[a].mjd), "flux_a": ra["flux"], "flux_b": rb["flux"], "err_a": ra["flux_err"], "err_b": rb["flux_err"],
                   "snr_pair": float(1 / np.hypot(1 / ra["snr"], 1 / rb["snr"])), "dflux_native": rb["flux"] - ra["flux"], "err_pair": err}
            row.update(reprojected_fields(full))
            out.append(row)
    return out


# Robust scale and median of one z column, split into bins of the value fn(pair).
def scale_table(pairs: list[dict], key: str, bins, fn) -> dict:
    out = {}
    for lo, hi in bins:
        z = [p[key] for p in pairs if lo <= fn(p) < hi and np.isfinite(p[key])]
        out[f"{lo:g}-{hi:g}"] = {"n": len(z), "robust_scale": robust_scale(np.array(z)) if len(z) >= 5 else None, "median": float(np.median(z)) if z else None}
    return out


# Run the whole fit-star analysis: pairs, floor estimate, bootstrap, leave-one-star-out checks, criteria and the output file.
def main() -> None:
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    survey = json.loads((BENCH / "calibration_coverage_v3.json").read_text())
    stars = fit_stars()
    pairs = []
    for s in stars:
        rows = {}
        for line in (ROWS / f"{s}.jsonl").read_text().splitlines():
            r = json.loads(line)
            rows[r["obs_id"]] = r
        # visit ids as in the measurement script: a gap of 0.5 day or more starts a new visit
        order = sorted(rows.values(), key=lambda r: r.get("mjd_avg") or 0.0)
        v, last = -1, None
        for r in order:
            t = r.get("mjd_avg") or 0.0
            v += int(last is None or t - last >= 0.5)
            r["visit_id"], last = v, t
        pairs += load_pairs(s, survey["candidates"][s], rows)
        print(s, len([p for p in pairs if p["star"] == s]), "pairs", flush=True)
    ok = [p for p in pairs if np.isfinite(p["dflux_native"]) and p["err_pair"] > 0]
    for p in ok:
        p["z_native"] = p["dflux_native"] / p["err_pair"]
        p["z_reproj"] = p["dflux_reproj"] / p["err_reproj"] if "dflux_reproj" in p else float("nan")
        p["frac_native"] = p["dflux_native"] / (0.5 * (p["flux_a"] + p["flux_b"]))
        p["frac_reproj"] = p["dflux_reproj"] / (0.5 * (p["flux_a"] + p["flux_b"])) if "dflux_reproj" in p else float("nan")
    snr = np.array([p["snr_pair"] for p in ok])
    d = np.array([p["dflux_native"] for p in ok]); e = np.array([p["err_pair"] for p in ok])
    fa = np.array([p["flux_a"] for p in ok]); fb = np.array([p["flux_b"] for p in ok])
    r_ok = [p for p in ok if np.isfinite(p["z_reproj"])]
    dr = np.array([p["dflux_reproj"] for p in r_ok]); er = np.array([p["err_reproj"] for p in r_ok])
    fa_r = np.array([p["flux_a"] for p in r_ok]); fb_r = np.array([p["flux_b_reproj"] for p in r_ok])
    by_star = defaultdict(list)
    for i, p in enumerate(ok):
        by_star[p["star"]].append(i)
    star_names = sorted(by_star)
    rng = np.random.default_rng(0)

    # Fractional floor fitted on the pairs whose indices are given.
    def floor_of(idx):
        idx = np.array(idx)
        return robust_floor(d[idx], e[idx], fa[idx], fb[idx])

    f_all = floor_of(range(len(ok))) if ok else None
    boots = []
    for _ in range(500):                                  # the bootstrap resamples whole stars: the star is the unit of dependence here
        pick = rng.integers(0, len(star_names), len(star_names))
        idx = [i for k in pick for i in by_star[star_names[k]]]
        boots.append(floor_of(idx))
    loso = {s: floor_of([i for t in star_names if t != s for i in by_star[t]]) for s in star_names} if len(star_names) > 1 else {}
    f_reproj = robust_floor(dr, er, fa_r, fb_r) if len(r_ok) else None

    # Normalised differences for the chosen pairs when floor f is added to the errors.
    def z_with(idx, f):
        idx = np.array(idx)
        return d[idx] / np.sqrt(e[idx] ** 2 + f ** 2 * (fa[idx] ** 2 + fb[idx] ** 2))

    # Leave-one-star-out evaluation: f from the other stars, applied to the held-out fit star.
    held = {}
    for st in star_names:
        rest = [i for t in star_names if t != st for i in by_star[t]]
        f_st = floor_of(rest)
        held[st] = {"f": f_st, "z_model": z_with(by_star[st], f_st), "z_nominal": z_with(by_star[st], 0.0), "z_benchmark": z_with(by_star[st], 0.03)}
    # Concatenate one held-out z column over all stars.
    def pooled(key):
        return np.concatenate([held[s][key] for s in star_names]) if held else np.array([])
    zm, zn, zb = pooled("z_model"), pooled("z_nominal"), pooled("z_benchmark")
    # Robust scale, median and the shares within 1 and 2 sigma of a z array.
    def summary(z):
        return {"robust_scale": robust_scale(z) if len(z) else None, "median": float(np.median(z)) if len(z) else None,
                "share_abs_le_1": float(np.mean(np.abs(z) <= 1)) if len(z) else None, "share_abs_le_2": float(np.mean(np.abs(z) <= 2)) if len(z) else None}
    ev = {"leave_one_star_out": {"model": summary(zm), "nominal_baseline": summary(zn), "official_catalogue_term_f_0.03_benchmark_only": summary(zb)},
          "per_star_model_scale": {s: robust_scale(held[s]["z_model"]) for s in star_names}}
    # Acceptance criteria M1 to M4, then feasibility criteria S1 to S5, as declared in the module docstring.
    m1 = bool(len(zm) and 0.9 <= robust_scale(zm) <= 1.1)
    m2 = bool(len(zm) and abs(robust_scale(zm) - 1) < abs(robust_scale(zn) - 1))
    m3 = bool(len(zm) and 0.93 <= float(np.mean(np.abs(zm) <= 2)) <= 0.975)
    m4 = bool(held and sum(0.75 <= robust_scale(held[s]["z_model"]) <= 1.33 for s in star_names) >= 5)
    lo_b, hi_b = (float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))) if boots else (None, None)
    s1 = len(star_names) >= 7 and all(len(by_star[s]) >= 10 for s in star_names) and len(ok) >= 200
    s2 = bool(len(snr) and np.percentile(snr, 95) / max(np.percentile(snr, 5), 1e-9) >= 10)
    s3 = bool(lo_b and lo_b > 0 and hi_b <= 3 * lo_b)
    s4 = bool(loso and f_all and all(f_all / 2 < v < f_all * 2 for v in loso.values()))
    s5 = bool(f_all and f_reproj and f_all / 2 < f_reproj < f_all * 2)
    # Exposure-level systematics: each exposure's median fractional difference over the pairs it belongs to (sign: + when it is b, - when a).
    per_exp = defaultdict(list)
    for p in ok:
        per_exp[p["obs_b"]].append(p["frac_native"]); per_exp[p["obs_a"]].append(-p["frac_native"])
    exp_med = {k: float(np.median(v)) for k, v in per_exp.items() if len(v) >= 3}
    # Assemble the result file; every number here was measured on fit stars only.
    out = {
        "label": "MEASURED on fit stars only; experimental; production photometry unchanged",
        "stars": star_names, "n_pairs": len(ok), "n_pairs_with_reprojected_comparison": len(r_ok), "holdout_opened": False,
        "nominal": {"native": {"median": float(np.median([p["z_native"] for p in ok])) if ok else None, "robust_scale": robust_scale(np.array([p["z_native"] for p in ok])) if ok else None},
                    "reprojected": {"median": float(np.nanmedian([p["z_reproj"] for p in ok])) if ok else None, "robust_scale": robust_scale(np.array([p["z_reproj"] for p in r_ok])) if r_ok else None}},
        "scale_by_pair_snr": {"native": scale_table(ok, "z_native", SNR_BINS, lambda p: p["snr_pair"]), "reprojected": scale_table(r_ok, "z_reproj", SNR_BINS, lambda p: p["snr_pair"])},
        "scale_by_wavelength_um": scale_table(ok, "z_native", WAVE_BINS, lambda p: p["wavelength_um"]),
        "scale_by_release_pair": {k: scale_table([p for p in ok if f"{p['release_a']}>{p['release_b']}" == k], "z_native", ((0, 1e9),), lambda p: p["snr_pair"])["0-1e+09"] for k in sorted({f"{p['release_a']}>{p['release_b']}" for p in ok})},
        "scale_by_star": {s: {"n": len(by_star[s]), "robust_scale": robust_scale(np.array([ok[i]["z_native"] for i in by_star[s]])), "median_fractional_difference": float(np.median([ok[i]["frac_native"] for i in by_star[s]]))} for s in star_names},
        "reprojection_effect": {"median_of_frac_reproj_minus_frac_native": float(np.nanmedian([p["frac_reproj"] - p["frac_native"] for p in r_ok])) if r_ok else None,
                                "median_frac_native": float(np.median([p["frac_native"] for p in ok])) if ok else None, "median_frac_reproj": float(np.nanmedian([p["frac_reproj"] for p in r_ok])) if r_ok else None},
        "exposure_level": {"n_exposures_with_3_or_more_pairs": len(exp_med), "robust_scale_of_exposure_median_fractional_offsets": robust_scale(np.array(list(exp_med.values()))) if exp_med else None,
                           "reading": "A scale well above the noise of a median of that many pairs means exposure-level offsets exist; pairs sharing an exposure are then dependent."},
        "model_v3": {"form": "err_true^2 = err^2 + f^2 flux^2", "f_native": f_all, "f_native_bootstrap_by_star_95": [lo_b, hi_b], "f_leave_one_star_out": loso, "f_reprojected": f_reproj,
                     "criteria": {"S1_enough_stars_and_pairs": s1, "S2_snr_spans_a_decade": s2, "S3_floor_identifiable": s3, "S4_stable_without_any_one_star": s4, "S5_native_and_reprojected_agree": s5},
                     "feasible": bool(s1 and s2 and s3 and s4 and s5),
                     "evaluation_against_baseline": {**ev, "criteria": {"M1_scale_within_0.9_1.1": m1, "M2_closer_to_1_than_baseline": m2, "M3_share_within_2_in_0.93_0.975": m3, "M4_five_of_seven_stars_scale_ok": m4}},
                     "decision": "EXPERIMENTAL_CANDIDATE_NOT_PROMOTED" if (s1 and s2 and s3 and s4 and s5 and m1 and m2 and m3 and m4) else "BLOCKED",
                     "failed_criteria": [n for n, ok_ in (("S1", s1), ("S2", s2), ("S3", s3), ("S4", s4), ("S5", s5), ("M1", m1), ("M2", m2), ("M3", m3), ("M4", m4)) if not ok_]},
        "pairs": ok, "runtime_s": time.perf_counter() - t0}
    # Make the result JSON-safe: numpy types become plain ones and non-finite floats become null.
    def clean(o):
        # We write NaN and infinity as null (JSON has neither), recursively, so a pair without a reprojected comparison stays visible as null.
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (float, np.floating)):
            return float(o) if np.isfinite(o) else None
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.bool_):
            return bool(o)
        return o

    atomic_write(OUT, (json.dumps(clean(out), indent=1, allow_nan=False, default=lambda o: None) + "\n").encode())
    print(json.dumps({k: out[k] for k in ("n_pairs", "nominal", "model_v3")}, indent=1, default=str))


if __name__ == "__main__":
    main()

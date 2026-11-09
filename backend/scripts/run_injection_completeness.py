"""SIMULATED completeness of the production comparison, over many real pairs.

The one-pair pilot (reproduce_native_injections.py) cannot give a
completeness: every S/N level sits on the same ten noise patches. Here the same
injection (validation.native_injection_recovery: a Gaussian at the later
epoch's FWHM, added to the native later image before compare() reprojects it)
runs on a deterministic sample of real benchmark pairs. Each grid position in
each pair is a separate patch of real sky noise.

Two results:

* completeness vs injected S/N (recovered = significance >= 5, the frozen
  rule), with Wilson 95% intervals and a cluster bootstrap over pairs;
* null: the baseline significance at the same positions before any
  injection, split into empty sky and positions on field sources. On empty sky
  its spread tests whether the formal errors are right where the background
  dominates; |z| >= 5 there counts false alarms per position.

Limitations, also written to the output: source shot noise is not added, the
injected profile is Gaussian rather than the SPHEREx ePSF, and grid positions
can land on faint field sources (that is real sky, but it widens the null).

Offline, from retained benchmark results and checksum-verified cutouts.
"""

from __future__ import annotations

import argparse
import json
import math
import time
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
from diagnose_stable_false_alarms import CACHE, ROOT, load_epochs
from hipparchus import validation
from hipparchus.cache_io import atomic_write
from hipparchus.compare import DETECTION_SIGMA, compare

OBJECTS = ("p330e", "p177d", "g191b2b", "gd71", "gd153")
LEVELS = (3, 4, 5, 6, 7, 8, 10, 12)
SEED = 20261123


# Wilson confidence interval for a fraction k out of n.
def wilson(k: int, n: int, z: float = 1.959964) -> list[float]:
    if n == 0:
        return [float("nan"), float("nan")]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


# Bootstrap interval that resamples whole pairs, not single positions.
def boot_by_pair(groups: list[np.ndarray], n: int = 2000, seed: int = SEED) -> list[float]:
    rng = np.random.default_rng(seed)
    m = len(groups)
    vals = []
    for _ in range(n):
        pick = rng.integers(0, m, m)
        x = np.concatenate([groups[i] for i in pick])
        vals.append(x.mean())
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


# Inject sources at each signal-to-noise level and write the completeness curve.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pairs-per-object", type=int, default=20)
    ap.add_argument("--output", type=Path, default=ROOT / "data" / "cache" / "benchmark" / "injection_completeness.rerun.json")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    rng = np.random.default_rng(SEED)
    man = {o["id"]: o for o in json.loads((ROOT / "submission" / "benchmark" / "manifest.json").read_text())["objects"]}

    rows, nulls, used, cat = [], [], [], {}
    t0 = time.perf_counter()
    for oid in OBJECTS:
        r = json.loads((CACHE / "results" / f"{oid}.json").read_text())
        eps = load_epochs(r)
        comps = [c for c in r["comparisons"] if c["a"] in eps and c["b"] in eps]
        pick = sorted(rng.choice(len(comps), size=min(args.pairs_per_object, len(comps)), replace=False))
        for i in pick:
            c = comps[i]
            key = f"{oid}:{c['a']}->{c['b']}"
            a, b = eps[c["a"]], eps[c["b"]]
            res = validation.native_injection_recovery(a, b, snr_levels=(0,) + LEVELS)
            base = {(q["x"], q["y"]): q["significance"] for q in res if q["snr_injected"] == 0}
            for x, y in base:
                # We record whether the grid position already holds a source in the earlier
                # epoch, so real field stars are kept apart from empty sky in the null.
                bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(x, y)))
                m = compare(replace(a, x=x, y=y), replace(b, x=bx, y=by))
                fa, fb = m["flux_a"], m["flux_b"]
                snr = [f["flux"] / f["flux_err"] if f["flux_err"] > 0 and np.isfinite(f["flux"]) else None for f in (fa, fb)]
                # We call a position empty sky only if neither epoch shows anything above |S/N| 3
                # and the uninjected comparison is itself below the detection rule.
                empty = all(v is not None and abs(v) < 3 for v in snr) and abs(base[(x, y)]) < DETECTION_SIGMA
                cat[(key, x, y)] = "empty" if empty else ("field" if snr[0] is not None and snr[0] >= 5 else "other")
                nulls.append({"pair": key, "star": oid, "significance": base[(x, y)], "earlier_snr": snr[0],
                              "later_snr": snr[1], "category": cat[(key, x, y)]})
            for q in res:
                if q["snr_injected"] != 0:
                    rows.append({"pair": key, "star": oid, "category": cat[(key, q["x"], q["y"])], "snr": q["snr_injected"],
                                 "significance": q["significance"], "recovered": q["recovered"],
                                 "excess_over_snr": (q["significance"] - base[(q["x"], q["y"])]) / q["snr_injected"]})
            used.append(key)
        print(oid, len(used), f"{time.perf_counter() - t0:.0f}s", flush=True)

    # Completeness at each level for one set of rows.
    def curve_for(rows_c):
      out_c = []
      for s in LEVELS:
        sel = [q for q in rows_c if q["snr"] == s]
        k = sum(q["recovered"] for q in sel)
        groups = [np.array([q["recovered"] for q in sel if q["pair"] == p], float) for p in used]
        groups = [g for g in groups if len(g)]
        ex = np.array([q["excess_over_snr"] for q in sel])
        per_star = {o: [sum(q["recovered"] for q in sel if q["star"] == o), sum(q["star"] == o for q in sel)] for o in OBJECTS}
        out_c.append({"formal_snr_injected": s, "n_positions": len(sel), "n_pairs": len(groups), "recovered": k,
                      "completeness": k / len(sel), "wilson95_positions_independent": wilson(k, len(sel)),
                      "pair_bootstrap95_ignores_shared_exposures": boot_by_pair(groups),
                      "per_star_recovered_of_n": per_star,
                      "flux_recovery_median": float(np.median(ex)),
                      "flux_recovery_p16_p84_pixel_phase_only": [float(np.percentile(ex, 16)), float(np.percentile(ex, 84))]})
      return out_c

    curve = curve_for([q for q in rows if q["category"] == "empty"])
    curve_all = curve_for(rows)
    # Summarise the blank-sky significances: count above threshold and robust scatter.
    def null_stats(sel):
        z = np.array([q["significance"] for q in sel], float)
        n5 = int(np.sum(np.abs(z) >= DETECTION_SIGMA))
        return {"n_positions": len(z), "robust_sd": float(1.4826 * np.median(np.abs(z - np.median(z)))),
                "sd": float(np.std(z)), "median": float(np.median(z)), "abs_ge_5": n5,
                "abs_ge_5_rate": n5 / len(z), "abs_ge_5_wilson95": wilson(n5, len(z)),
                "abs_ge_3_rate": float(np.mean(np.abs(z) >= 3))}

    blank = [q for q in nulls if q["category"] == "empty"]
    field = [q for q in nulls if q["category"] == "field"]
    # The null on empty sky is defined without the |z| < 5 cut, so false alarms there are counted.
    blank_null = [q for q in nulls if q["earlier_snr"] is not None and q["later_snr"] is not None
                  and abs(q["earlier_snr"]) < 3 and abs(q["later_snr"]) < 3]
    out = {
        "schema_version": 2,
        "label": "SIMULATED injections into real SPHEREx D1 cutouts; the null is REAL data",
        "rule": f"recovered = significance >= {DETECTION_SIGMA} (frozen benchmark rule)",
        "seed": SEED, "objects": list(OBJECTS), "pairs": used,
        "splits": sorted({man[o]["split"] for o in OBJECTS}),
        "snr_units": "Injected S/N is in units of the formal comparison error at that position, not a calibrated depth.",
        "completeness_vs_snr": curve,
        "completeness_definition": "empty-sky positions only: |S/N| < 3 in both epochs and uninjected |z| < 5",
        "completeness_all_positions": curve_all,
        "null_all_positions": null_stats(nulls),
        "null_empty_sky": {**null_stats(blank_null), "definition": "|S/N| < 3 in both epochs (no cut on z)",
                           "note": "The core is narrow (robust SD) but the tails are heavier than Gaussian; compare abs_ge_3_rate with 0.0027."},
        "null_field_sources": {**null_stats(field), "definition": "earlier-epoch S/N >= 5 at the position",
                               "independence": "Grid offsets are fixed relative to the target, so these positions are a few field stars measured in many pairs.",
                               "note": ("Pair compatibility is checked at the target only; SPHEREx wavelength varies "
                                        "across the detector, so field sources away from the target may be compared at "
                                        "different wavelengths. Hypothesis, not tested here.")},
        "gaussian_expectation_abs_ge_3": 0.0027,
        "limitations": [
            "Gaussian profile at the later epoch's FWHM, not the SPHEREx ePSF.",
            "No Poisson noise from the injected source; at high S/N the real scatter would be larger.",
            "Grid positions may contain faint real sources; they stay in the null as real sky.",
            "Positions within a pair share exposures, and pairs of one star share exposures too; the Wilson and pair-bootstrap intervals therefore understate the uncertainty. Per-star counts are given.",
            "D1 only, five stable-star fields.",
        ],
        "runtime_s": round(time.perf_counter() - t0, 1),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(args.output, (json.dumps(out, indent=1, allow_nan=False) + "\n").encode())
    print(json.dumps({"curve": [(c["formal_snr_injected"], c["n_positions"], round(c["completeness"], 3), [round(v, 3) for v in c["wilson95_positions_independent"]],
                                 round(c["flux_recovery_median"], 3)) for c in curve],
                      "null_empty_sky": out["null_empty_sky"], "null_field_sources": out["null_field_sources"]}, indent=1))


if __name__ == "__main__":
    main()

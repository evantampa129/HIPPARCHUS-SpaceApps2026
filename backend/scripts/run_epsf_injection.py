"""EXPERIMENTAL, SIMULATED: does an ePSF injection with source shot noise change completeness?

Comparison question (written in this script before the first run; no commit predates the run):

    "The ePSF/shot-noise model changes completeness at S/N 5 by more than the
    cluster-bootstrap interval."

We answer it for the Gaussian-vs-ePSF difference at formal S/N 5 on the same
positions of the same pairs, and report the answer whichever way it goes. The
interval is the cluster bootstrap over stars (the conservative one) and over
the earlier-epoch exposure; "more than the interval" means the paired
difference (ePSF minus Gaussian) has a bootstrap interval that excludes 0.

What is different from run_injection_completeness.py (published, unchanged):

* same pair selection and seed (SEED, 20 pairs for each of five stable stars,
  drawn with the same generator calls, checked against the stored pair list);
* positions are thinned so that no (exposure, grid cell) is used twice: the
  grid is fixed relative to the target, so in the published run the same
  patch of one exposure appears in many pairs. Only empty-sky positions are
  used (|S/N| < 3 in both epochs and uninjected |z| < 5, as there);
* the Gaussian run is repeated here on exactly those positions (the stored
  rows cannot be reused: they were taken at other positions and the file keeps
  only aggregates);
* ePSF runs: the SPHEREx ePSF of the later epoch at the injection position,
  unit flux, scaled to the formal S/N, with Poisson-like shot noise of variance
  k * signal (k = MJy/sr, fitted from the VARIANCE plane, see
  validation.estimate_shot_scale). Three variants: no shot noise (k = 0), shot
  noise added to the image only (pipeline blind to it), and shot noise added to
  the image and to the variance map (what the real VARIANCE plane would hold).

Intervals: Wilson by position (assumes independent positions; labelled so) and
a cluster bootstrap over stars, over earlier-epoch exposures and over
(star, grid cell). Per-star curves, distance from the cutout centre and local
sky brightness are reported at every S/N level.

Offline, from retained benchmark results and checksum-verified cutouts.
"""

from __future__ import annotations

import argparse
import json
import time
import warnings
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
from diagnose_stable_false_alarms import CACHE, ROOT
from hipparchus import cutouts, quality, validation
from hipparchus.cache_io import atomic_write
from hipparchus.compare import DETECTION_SIGMA, compare
from run_injection_completeness import LEVELS, OBJECTS, SEED, wilson

OUT = ROOT / "submission" / "benchmark" / "injection_epsf.json"
GRID = validation.GRID_STEP_PX
MAX_PER_PAIR = 8
VARIANTS = ("gaussian", "epsf_noshot", "epsf_shot_image_only", "epsf_shot_image_and_variance")


def load_epochs_paths(r: dict) -> dict:
    """Like diagnose_stable_false_alarms.load_epochs, but keeps the file path (the ePSF is in the file)."""
    out = {}
    for e in r["epochs"]:
        p = e["provenance"]
        if "cutout" not in p:
            continue
        q = parse_qs(urlparse(p["cutout"]["url"]).query)
        ra, dec = map(float, q["center"][0].split(","))
        try:
            f = cutouts.fetch(p["obs"]["access_url"], ra, dec, size=float(q["size"][0]), offline=True,
                              cache_dir=CACHE / "cutouts")
        except FileNotFoundError:
            continue
        out[e["obs_id"]] = (quality.load(f["path"], e["obs_id"], r["ra"], r["dec"],
                                         wavelength_source=r["wavelength_source"]), f["path"])
    return out


def empty_positions(a, b) -> list[tuple[float, float, float, float]]:
    """Grid positions on empty sky for this pair: (x, y, bx, by); the published definition."""
    out = []
    for x, y in validation.test_positions(a.image.shape, a.x, a.y):
        bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(x, y)))
        if not (validation.APERTURE_PX <= bx <= b.image.shape[1] - 1 - validation.APERTURE_PX
                and validation.APERTURE_PX <= by <= b.image.shape[0] - 1 - validation.APERTURE_PX):
            continue
        m = compare(replace(a, x=x, y=y), replace(b, x=bx, y=by))
        if not m["verdict"]["comparable"] or not np.isfinite(m["significance"]):
            continue
        snr = [f["flux"] / f["flux_err"] if f["flux_err"] > 0 and np.isfinite(f["flux"]) else None
               for f in (m["flux_a"], m["flux_b"])]
        if all(v is not None and abs(v) < 3 for v in snr) and abs(m["significance"]) < DETECTION_SIGMA:
            out.append((x, y, bx, by))
    return out


# Grid cell number of a coordinate value.
def cell(v: float) -> int:
    return int(round(v / GRID))


def thin(cands: dict, rng) -> dict:
    """At most one use of any (exposure, grid cell), at most MAX_PER_PAIR positions per pair.

    A patch of one exposure is identified by the exposure and the grid cell in
    that exposure's own pixels. We visit pairs and their positions in random
    order and keep a position only if neither of its two patches was used.
    """
    used, chosen = set(), {}
    keys = list(cands)
    for i in rng.permutation(len(keys)):
        key = keys[i]
        ea, eb = key.split(":")[1].split("->")
        taken = []
        for j in rng.permutation(len(cands[key])):
            x, y, bx, by = cands[key][j]
            pa, pb = (ea, cell(x), cell(y)), (eb, cell(bx), cell(by))
            if pa in used or pb in used:
                continue
            used.update((pa, pb))
            taken.append((x, y))
            if len(taken) == MAX_PER_PAIR:
                break
        chosen[key] = taken
    return chosen


def curve(rows: list[dict], star_of_pair: dict, n_boot: int) -> list[dict]:
    """Completeness per S/N with Wilson and cluster-bootstrap intervals, per star, distance, sky."""
    out = []
    for s in LEVELS:
        sel = [q for q in rows if q["snr_injected"] == s]
        if not sel:
            continue
        rec = np.array([q["recovered"] for q in sel], float)
        star = np.array([q["star"] for q in sel])
        expo = np.array([q["exposure_a"] for q in sel])
        cl = np.array([f"{q['star']}|{q['cell']}" for q in sel])
        k = int(rec.sum())
        d = np.array([q["dist_from_centre_px"] for q in sel])
        sky = np.array([q["local_sky"] for q in sel])
        edges = np.nanpercentile(sky, [33.3, 66.7])
        dedge = np.percentile(d, [33.3, 66.7])
        # Completeness of one subset of positions, with its Wilson interval.
        def part(mask):
            n = int(mask.sum())
            return {"n": n, "completeness": float(rec[mask].mean()) if n else None,
                    "wilson95_positions_independent": wilson(int(rec[mask].sum()), n) if n else None}
        out.append({
            "formal_snr_injected": s, "n_positions": len(sel), "recovered": k, "completeness": k / len(sel),
            "wilson95_positions_independent": wilson(k, len(sel)),
            "bootstrap95_over_stars": validation.cluster_bootstrap(rec, star, n_boot, SEED),
            "bootstrap95_over_earlier_exposures": validation.cluster_bootstrap(rec, expo, n_boot, SEED),
            "bootstrap95_over_star_and_cell": validation.cluster_bootstrap(rec, cl, n_boot, SEED),
            "per_star": {o: part(star == o) for o in OBJECTS},
            # Grid positions start 9 px from the target (aperture + sky outer radius), so we split the
            # distance into terciles of what is available instead of fixed bins.
            "by_distance_from_centre_tercile": {"near": part(d <= dedge[0]),
                                                "mid": part((d > dedge[0]) & (d <= dedge[1])),
                                                "far": part(d > dedge[1]),
                                                "tercile_edges_px": [float(v) for v in dedge]},
            "by_local_sky_tercile": {"low": part(sky <= edges[0]),
                                     "mid": part((sky > edges[0]) & (sky <= edges[1])),
                                     "high": part(sky > edges[1]),
                                     "tercile_edges_MJy_per_sr": [float(v) for v in edges]},
        })
    return out


def paired_difference(rows_a, rows_b, s: int, n_boot: int) -> dict:
    """ePSF minus Gaussian completeness at one S/N on identical positions; cluster bootstrap of the difference."""
    def key(q): return (q["pair"], q["x"], q["y"])
    ga = {key(q): q for q in rows_a if q["snr_injected"] == s}
    gb = {key(q): q for q in rows_b if q["snr_injected"] == s}
    common = sorted(set(ga) & set(gb))
    d = np.array([float(gb[k]["recovered"]) - float(ga[k]["recovered"]) for k in common])
    out = {"n_positions": len(common), "difference": float(d.mean())}
    for name, field in (("stars", "star"), ("earlier_exposures", "exposure_a")):
        lab = np.array([ga[k][field] for k in common])
        lo, hi = validation.cluster_bootstrap(d, lab, n_boot, SEED)
        out[f"bootstrap95_over_{name}"] = [lo, hi]
        out[f"excludes_zero_over_{name}"] = bool(lo > 0 or hi < 0)
    return out


# Independent review of 24 Nov 2026; the numbers in this file are unchanged, their interpretation is.
INTERPRETATION_AFTER_REVIEW = {
    "snr_convention": "The -3.8 point difference at S/N 5 follows from the S/N convention, not from the ePSF. The injected amplitude is set from the pre-injection formal error; adding shot variance to the variance map raises the error that the detection statistic divides by (median +1.1% at S/N 5, 0.04 to 3.6% by position), so the expected S/N is about 4.95 and the 15-17 lost positions are the same positions with and without image noise. An independent reviewer rescaled the amplitude to an expected S/N of 5.00 under the updated variance and found -0.2 points (star bootstrap -3.1 to +2.7): no effect. That rescaled run is the reviewer's, in scratch, and is not in this file.",
    "equal_flux_definition": "All variants are compared at equal flux inside the r = 2 px aperture. The ePSF puts 0.974 of its flux in that aperture (0.965-0.980) and the Gaussian 0.999, so at equal formal S/N the ePSF source carries about 2.5% more total flux. 'ePSF = Gaussian' holds by this construction.",
    "knife_edge": "Completeness at S/N 5 equals the threshold, so it counts how many empty-sky positions have a positive baseline noise term (96.7% agreement). Scaling the Gaussian amplitude by 0.98 / 1.00 / 1.02 gives 31.1 / 39.4 / 65.1%. Differences of a few points at S/N 5 are inside the effect of a 1% convention choice; a curve shift or the S/N at 50% completeness is the defined quantity.",
    "intervals": "The star bootstrap has five clusters and under-covers. Per-star differences are -5.3, -5.4, +2.0, -8.1, -4.2 points; a t interval on them is -8.9 to +0.5 (4 df). 'excludes zero' in this file is not a robust statement. Several variants and S/N levels were tested without correction.",
    "wording_corrections": "'Pre-registered' means the question was written in the script before the run; no commit predates the run, so this is not externally verifiable. Thinning leaves 19 same-exposure position pairs closer than 4 px (38 of 424 positions), so 'no patch used twice' holds for the (exposure, 5 px cell) key only. The shot-noise fit rejected 40 of 84 files, 33 because fewer than 200 pixels were unflagged and 7 on correlation; k is the same without the cut. The ePSF table is 6.6 px wide, so real wings in the 4-7 px annulus are not tested. Completeness is lower near the target and on bright sky for the Gaussian as well, because the baseline z of the positions varies the same way."
}


# Inject sources at each signal-to-noise level, compare the two PSF models, and write the result.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pairs-per-object", type=int, default=20)
    ap.add_argument("--boot", type=int, default=4000)
    ap.add_argument("--output", type=Path, default=OUT)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()

    # Same generator calls as run_injection_completeness.py, so the same pairs come out.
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
    stored = json.loads((ROOT / "submission" / "benchmark" / "injection_completeness.json").read_text())["pairs"]
    same_pairs = keys == stored  # recorded, not asserted: a reduced --pairs-per-object cannot match
    print(f"{len(pairs)} pairs, identical to published selection: {same_pairs}", flush=True)

    # Shot-noise scale k: the median over the distinct later-epoch files, using only fits where
    # VARIANCE and IMAGE correlate (corr >= 0.5) and the slope is positive.
    fits_b = {}
    for o, a, b in pairs:
        fits_b[b] = validation.estimate_shot_scale(epochs[(o, b)][1])
    good = [f for f in fits_b.values() if np.isfinite(f["k"]) and f["k"] > 0 and f["corr"] >= 0.5]
    ks = np.array([f["k"] for f in good])
    k_shot = float(np.median(ks))
    print(f"shot scale k = {k_shot:.5f} MJy/sr from {len(good)}/{len(fits_b)} files", flush=True)

    # Candidate empty-sky positions per pair, then independent thinning.
    thin_rng = np.random.default_rng(SEED + 1)
    cands = {}
    for (o, a, b), key in zip(pairs, keys):
        cands[key] = empty_positions(epochs[(o, a)][0], epochs[(o, b)][0])
    n_cand = sum(len(v) for v in cands.values())
    chosen = thin(cands, thin_rng)
    n_chosen = sum(len(v) for v in chosen.values())
    print(f"candidates {n_cand}, independent {n_chosen}, {time.perf_counter() - t0:.0f}s", flush=True)

    rows = {v: [] for v in VARIANTS}
    for n, ((o, a, b), key) in enumerate(zip(pairs, keys)):
        ea, (eb, bp) = epochs[(o, a)][0], epochs[(o, b)]
        pos = chosen[key]
        if not pos:
            continue
        cx, cy = (ea.image.shape[1] - 1) / 2, (ea.image.shape[0] - 1) / 2
        res = {"gaussian": validation.gaussian_injection_at(ea, eb, LEVELS, pos)}
        for name, scale, upd in (("epsf_noshot", 0.0, True), ("epsf_shot_image_only", k_shot, False),
                                 ("epsf_shot_image_and_variance", k_shot, True)):
            # A fresh generator per (pair, variant) keeps every row reproducible on its own.
            g = np.random.default_rng([SEED, n, VARIANTS.index(name)])
            res[name] = validation.epsf_injection_recovery(ea, eb, LEVELS, g, b_path=bp, shot_scale=scale,
                                                            update_variance=upd, positions=pos)
        for v, lst in res.items():
            for q in lst:
                dist = float(np.hypot(q["x"] - cx, q["y"] - cy))
                rows[v].append({**q, "pair": key, "star": o, "exposure_a": a, "exposure_b": b,
                                "cell": f"{cell(q['x'])},{cell(q['y'])}", "dist_from_centre_px": dist,
                                "local_sky": q.get("local_sky", float("nan"))})
        if n % 10 == 9:
            print(n + 1, f"{time.perf_counter() - t0:.0f}s", flush=True)

    # The Gaussian rows carry no sky; take it from the matching ePSF row (same position).
    sky = {(q["pair"], q["x"], q["y"]): q["local_sky"] for q in rows["epsf_noshot"]}
    for q in rows["gaussian"]:
        q["local_sky"] = sky.get((q["pair"], q["x"], q["y"]), float("nan"))
    # Keep only positions that all four variants produced, so every comparison is on identical positions.
    common = set.intersection(*({(q["pair"], q["x"], q["y"]) for q in rows[v]} for v in VARIANTS))
    for v in VARIANTS:
        rows[v] = [q for q in rows[v] if (q["pair"], q["x"], q["y"]) in common and np.isfinite(q["local_sky"])]

    curves = {v: curve(rows[v], None, args.boot) for v in VARIANTS}
    comparison = {v: {str(s): paired_difference(rows["gaussian"], rows[v], s, args.boot) for s in LEVELS}
                  for v in VARIANTS if v != "gaussian"}
    q5 = {v: next(c for c in curves[v] if c["formal_snr_injected"] == 5) for v in VARIANTS}
    answer = {}
    for v in VARIANTS[1:]:
        d = comparison[v]["5"]
        answer[v] = {"difference_at_snr5": d["difference"],
                     "bootstrap95_over_stars": d["bootstrap95_over_stars"],
                     "bootstrap95_over_earlier_exposures": d["bootstrap95_over_earlier_exposures"],
                     "changes_completeness_beyond_star_bootstrap": d["excludes_zero_over_stars"],
                     "changes_completeness_beyond_exposure_bootstrap": d["excludes_zero_over_earlier_exposures"]}
    out = {
        "schema_version": 1,
        "label": "SIMULATED injections into real SPHEREx D1 cutouts (every row simulated=True); EXPERIMENTAL",
        "rule": f"recovered = significance >= {DETECTION_SIGMA} (frozen benchmark rule)",
        "preregistered_question": "The ePSF/shot-noise model changes completeness at S/N 5 by more than the cluster-bootstrap interval.",
        "answer_at_snr5": answer,
        "seed": SEED, "objects": list(OBJECTS), "n_pairs": len(pairs),
        "pair_selection_identical_to_published": same_pairs, "pairs": keys,
        "positions": {"empty_sky_candidates": n_cand, "after_independent_thinning": n_chosen,
                      "max_per_pair": MAX_PER_PAIR, "grid_step_px": GRID,
                      "rule": "no (exposure, grid cell) used twice; empty sky = |S/N|<3 in both epochs and uninjected |z|<5",
                      "positions_with_all_variants": len(common)},
        "shot_noise": {"model": "per-pixel Gaussian, variance = k * signal (signal in MJy/sr); k from VARIANCE vs IMAGE slope",
                       "k_MJy_per_sr_used": k_shot, "n_files_fitted": len(fits_b), "n_files_trusted": len(good),
                       "k_p16_p50_p84": [float(v) for v in np.percentile(ks, [16, 50, 84])],
                       "k_min_max": [float(ks.min()), float(ks.max())],
                       "no_gain_keyword_in_file": True,
                       "caveat": "k is an empirical slope of the pipeline's VARIANCE plane; it is not a calibrated detector gain. The IMAGE plane is used with the zodiacal light still in."},
        "snr_units": "Injected S/N is in units of the formal comparison error at that position, not a calibrated depth.",
        "completeness": curves,
        "paired_difference_vs_gaussian": comparison,
        "interpretation_after_review": INTERPRETATION_AFTER_REVIEW,
        "limitations": [
            "Shot noise is Gaussian with variance k*signal, k empirical (see shot_noise); real Poisson statistics at these counts would be close but not identical.",
            "Thinning removes reuse of one (exposure, cell) patch, but neighbouring cells overlap in their sky annuli (step 5 px, annulus out to 7 px) and the same star field and detector systematics are shared; intervals over stars/exposures/(star, cell) are therefore the honest ones and the Wilson interval is shown only as the independence-assuming reference.",
            "Five stable stars, D1 only; the star bootstrap has five clusters, so its interval is coarse and itself uncertain.",
            "The injected profile is the ePSF of the later epoch only; the earlier epoch's real star is not touched.",
            "Empty-sky selection uses the same |S/N| < 3 rule as the published run; faint field sources below that remain.",
        ],
        "runtime_s": round(time.perf_counter() - t0, 1),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(args.output, (json.dumps(out, indent=1, allow_nan=False, default=float) + "\n").encode())
    for v in VARIANTS:
        print(v, [(c["formal_snr_injected"], c["n_positions"], round(c["completeness"], 3)) for c in curves[v]])
    print(json.dumps(answer, indent=1))


if __name__ == "__main__":
    main()

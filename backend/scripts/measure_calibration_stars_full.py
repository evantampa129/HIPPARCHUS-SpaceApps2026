"""Production photometry of EVERY D1 exposure of the 12 feasible calibration stars; measurement only.

The probe (probe_calibration_photometry.py) found 12 feasible stars (fit 7, holdout 5) from a spread of at most 8
exposures per star. This script measures all the D1 exposures the coverage survey lists for those 12 stars, with the
production code unchanged (cutouts.fetch, quality.load, compare.photometry), and records what an uncertainty model
will later be judged on. It computes NO statistic across exposures (no ratio, scatter or z-score): those belong to
the analysis step, which runs on the fit stars only.

Holdout protection. The 5 holdout stars are measured, because a model cannot be tested on data that does not exist,
but their rows go to a separate file marked PROTECTED, whose SHA-256 is written at the end of the run. Nothing in
this script or in the fit analysis reads that file. Pair counts are recorded for both sides (they depend only on
time, detector and wavelength, not on flux).

Rules fixed before the run (unchanged from the probe, none loosened to enlarge the sample):
  stars        the 12 names with feasible == True in calibration_photometric_feasibility.json, side from the survey's split
  exposures    every D1 exposure id in the star's coverage list; each fetched once through cutouts.fetch (the cache key is the
               same as the probe's, so those 8 per star are cache hits, and nothing is downloaded twice)
  suitable     production quality.load finds no reject issue, the aperture sum is finite and positive, S/N >= 10
  visit        exposures sorted by MJD; a gap of 0.5 day or more starts a new visit (the chaining caveat of the pair rule is kept)
  pairs        compare.compatibility on the loaded epochs (flux is not looked at); kind comparison / null_test as in production
Concurrency: 2 workers (the probe used 4 without a refusal; this run is longer, so it is more conservative).
Resumable: every row is appended to data/cache/calibration_full/<star>.jsonl as it is measured.

Output: submission/benchmark/calibration_full_photometry_fit.json and ..._holdout_PROTECTED.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from hipparchus import archive, cutouts, quality
from hipparchus.cache_io import atomic_write
from hipparchus.compare import SAME_VISIT_DAYS, compatibility, photometry
from scripts.probe_calibration_photometry import (  # the probe's own rules, imported, not copied
    CACHE,
    DETECTOR,
    classify,
    saturated,
)

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "submission" / "benchmark"
PROBE = BENCH / "calibration_photometric_feasibility.json"
SURVEY = BENCH / "calibration_coverage_v3.json"
ROWS = ROOT / "data" / "cache" / "calibration_full"


def measure(star: str, ra: float, dec: float, o: dict) -> tuple[dict, object]:
    """One exposure through the production code; also says whether the cutout came from the cache."""
    base = {"star": star, "obs_id": o["obs_id"], "release": o["release"], "detector": o["detector"], "mjd": o.get("mjd_mid")}
    try:
        c = cutouts.fetch(o["access_url"], ra, dec)
        ep = quality.load(c["path"], o["obs_id"], ra, dec, None)
    except Exception as e:  # a broken file is a recorded result, not a stop
        return {**base, "cache_hit": None, "wavelength_um": None, "issues": [], "flag_counts": {}, "saturation_flagged": False, "flux": None,
                "flux_err": None, "snr": None, "suitable": False, "reasons": ["load_failed:" + type(e).__name__]}, None
    ph = photometry(ep.image, ep.variance, ep.bad, ep.x, ep.y)
    issues = [(i.code, i.severity) for i in ep.issues]
    reasons = classify(issues, ph["flux"], ph["flux_err"])
    ok = np.isfinite(ph["flux"]) and np.isfinite(ph["flux_err"]) and ph["flux_err"] > 0
    return {**base, "cache_hit": bool(c.get("cached")), "cutout_sha256": c.get("sha256"), "mjd_avg": float(ep.mjd), "wavelength_um": float(ep.wavelength_um),
            "bandwidth_um": float(ep.bandwidth_um), "issues": issues, "flag_counts": dict(ep.flag_counts), "saturation_flagged": saturated(ep.flag_counts),
            "flux": float(ph["flux"]) if ok else None, "flux_err": float(ph["flux_err"]) if ok else None,
            "sky_mjy_sr": None if not np.isfinite(ph["sky"]) else float(ph["sky"]), "n_sky": ph["n_sky"], "n_bad_in_aperture": ph["n_bad"],
            "snr": float(ph["flux"] / ph["flux_err"]) if ok else None, "suitable": not reasons, "reasons": reasons}, ep


# Number the visits: a new visit starts when the gap to the previous exposure is long enough.
def visit_ids(mjds: dict[str, float]) -> dict[str, int]:
    # We start a new visit whenever the gap to the previous exposure is at least SAME_VISIT_DAYS.
    out, v, last = {}, -1, None
    for k, t in sorted(mjds.items(), key=lambda kv: kv[1]):
        if last is None or t - last >= SAME_VISIT_DAYS:
            v += 1
        out[k], last = v, t
    return out


# Measure every calibration star with the full pipeline, in parallel, and write the results.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    probe, survey = json.loads(PROBE.read_text()), json.loads(SURVEY.read_text())
    split = survey["proposed_split"]
    stars = [k for k, v in probe["stars"].items() if v["feasible"]]
    side = {k: ("fit" if k in split["fit"] else "holdout") for k in stars}
    assert len(stars) == 12 and sum(s == "fit" for s in side.values()) == 7, "the eligible set must be the probe's 12 (7 fit, 5 holdout)"
    ROWS.mkdir(parents=True, exist_ok=True)
    out_rows, out_pairs = {"fit": [], "holdout": []}, {"fit": [], "holdout": []}
    for key in stars:
        c = survey["candidates"][key]
        manifest = archive.query(c["ra"], c["dec"], timeout=60, retries=2, manifest_dir=CACHE)
        wanted = set(c["coverage"]["d1_exposure_ids"])
        obs = sorted((o for o in manifest["observations"] if o["detector"] == DETECTOR and o["obs_id"] in wanted), key=lambda o: (o.get("mjd_mid") or 0, o["obs_id"]))
        path = ROWS / f"{key}.jsonl"
        done = {}
        if path.exists():
            for line in path.read_text().splitlines():
                r = json.loads(line)
                done[r["obs_id"]] = r
        todo = [o for o in obs if o["obs_id"] not in done]
        epochs = {}
        with ThreadPoolExecutor(args.workers) as pool, path.open("a") as fh:
            for row, ep in pool.map(lambda o: measure(key, c["ra"], c["dec"], o), todo):
                fh.write(json.dumps(row, allow_nan=False) + "\n")
                fh.flush()
                done[row["obs_id"]] = row
        # Pairs need the epochs again; loading from the cache is local and fast.
        for o in obs:
            r = done[o["obs_id"]]
            if r["suitable"]:
                epochs[o["obs_id"]] = quality.load(cutouts.fetch(o["access_url"], c["ra"], c["dec"])["path"], o["obs_id"], c["ra"], c["dec"], None)
        ids = sorted(epochs, key=lambda i: epochs[i].mjd)
        pairs = []
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                v = compatibility(epochs[a], epochs[b])
                if v.comparable:
                    pairs.append({"star": key, "obs_a": a, "obs_b": b, "kind": v.kind, "dt_days": float(epochs[b].mjd - epochs[a].mjd),
                                  "dlambda_um": float(epochs[b].wavelength_um - epochs[a].wavelength_um)})
        vis = visit_ids({o["obs_id"]: (done[o["obs_id"]].get("mjd_avg") or o.get("mjd_mid") or 0.0) for o in obs})
        rows = [{**done[o["obs_id"]], "visit_id": vis[o["obs_id"]], "side": side[key]} for o in obs]
        out_rows[side[key]] += rows
        out_pairs[side[key]] += pairs
        n_suit = sum(r["suitable"] for r in rows)
        print(f"{key:12s} {side[key]:7s} exposures {len(rows):3d} suitable {n_suit:3d} comparison pairs {sum(p['kind'] == 'comparison' for p in pairs):4d} "
              f"cache hits {sum(bool(r.get('cache_hit')) for r in rows):3d} {time.perf_counter() - t0:.0f}s", flush=True)
    for s, name in (("fit", "calibration_full_photometry_fit.json"), ("holdout", "calibration_full_photometry_holdout_PROTECTED.json")):
        doc = {"schema_version": 1, "side": s, "label": "MEASURED; production photometry on native cutouts; no cross-exposure statistic",
               "protected_holdout_do_not_analyse_before_the_model_is_frozen": s == "holdout", "rules": __doc__.split("Rules fixed before the run")[1].split("Output:")[0].strip(),
               "stars": [k for k in stars if side[k] == s], "n_exposures": len(out_rows[s]), "rows": out_rows[s], "pairs": out_pairs[s]}
        atomic_write(BENCH / name, (json.dumps(doc, indent=1, allow_nan=False) + "\n").encode())
        print(name, hashlib.sha256((BENCH / name).read_bytes()).hexdigest())
    print("runtime_s", round(time.perf_counter() - t0))


if __name__ == "__main__":
    main()

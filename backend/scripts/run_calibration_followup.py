"""Measure a D1 calibration floor on new standards and evaluate a fixed holdout."""

import argparse
import hashlib
import json
import math
from functools import partial
from pathlib import Path
from statistics import median

from hipparchus import api, archive, cutouts, pipeline
from hipparchus.cache_io import atomic_write
from hipparchus.compare import DETECTION_SIGMA

BENCH = Path(__file__).resolve().parents[2] / "submission/benchmark"
CACHE = archive.DATA_DIR / "cache/calibration_followup"
NORMAL_MEDIAN_ABS = 0.67448975
MIN_STARS = 5
MIN_PAIRS = 3
# Coverage gate fixed in submission/benchmark/README.md before the follow-up data were read.
GATE_MEDIAN_ABS = (0.55, 0.80)
GATE_MAX_TAIL = 0.01


# Reduce each pair to the numbers needed to test a floor value.
def usable_pairs(result):
    rows = []
    for pair in result["comparisons"]:
        fa, fb = pair["flux_a"], pair["flux_b"]
        if not all(p["flux_err"] is not None and p["flux"] is not None
                   and p["flux_err"] > 0 and p["flux"] >= 10 * p["flux_err"] for p in (fa, fb)):
            continue
        rows.append((pair["a"], pair["b"], pair["delta_flux"], pair["delta_flux_err"],
                     (fa["flux"] + fb["flux"]) / 2))
    return rows


# Pair significance with the floor added to the formal error.
def significance(row, floor):
    # We add the floor as a fraction of the mean pair flux, in quadrature with the formal error.
    # benchmark_stats.floor_sig_mean applies the same definition to the frozen held-out pairs.
    _, _, delta, error, scale = row
    return delta / math.hypot(error, floor * scale)


def coverage_gate(fields, floor):
    """Pre-registered holdout check of a fitted floor.

    We give each holdout star one vote, as in fit_floor: the gate statistic is the
    median over stars of each star's median |z|. A calibrated floor gives about
    0.6745. We also require that at most 1% of all holdout pairs reach |z| >= 5.
    Per-star values are reported so a single star cannot hide behind the pool.
    """
    per_star = {}
    tail = total = 0
    for name, rows in fields.items():
        z = [abs(significance(row, floor)) for row in rows]
        n5 = sum(v >= DETECTION_SIGMA for v in z)
        per_star[name] = {"pairs": len(z), "median_abs_z": median(z), "abs_z_ge_5": n5}
        tail += n5
        total += len(z)
    stat = median(v["median_abs_z"] for v in per_star.values())
    rate = tail / total if total else float("nan")
    lo, hi = GATE_MEDIAN_ABS
    return {"median_abs_z": stat, "tail_rate": rate, "tail_pairs": tail, "pairs": total,
            "limits": {"median_abs_z": [lo, hi], "max_tail_rate": GATE_MAX_TAIL},
            "per_star": per_star,
            "passed": bool(total) and lo <= stat <= hi and rate <= GATE_MAX_TAIL}


def fit_floor(fields):
    """Give each star one vote by taking the median of its median |z|."""
    # Median over the fields of the median absolute significance at a given floor.
    def objective(floor):
        return median(median(abs(significance(row, floor)) for row in rows) for rows in fields.values())

    if objective(0) <= NORMAL_MEDIAN_ABS:
        return 0.0
    lo, hi = 0.0, 1.0
    while objective(hi) > NORMAL_MEDIAN_ABS:
        hi *= 2
    for _ in range(48):
        mid = (lo + hi) / 2
        if objective(mid) > NORMAL_MEDIAN_ABS:
            lo = mid
        else:
            hi = mid
    return hi


# Fit the floor on the development objects and test it on the held-out ones.
def report(manifest, measurements):
    fit, held, objects, saturation = {}, {}, {}, {}
    for target in manifest["objects"]:
        name, split = target["id"], target["split"]
        result = measurements.get(name)
        if result is None:
            objects[name] = {"status": "missing", "split": split}
            continue
        if result["archive_status"] != "live" or result["failed_downloads"]:
            failed = result["failed_downloads"]
            objects[name] = {"status": "incomplete", "split": split, "epochs_loaded": result["n_epochs"],
                             "archive_status": result["archive_status"], "archive_errors": result.get("archive_errors", []),
                             "failed_cutouts": len(failed), "example_failed_cutouts": [
                                 {"obs_id": f["obs"]["obs_id"], "url": f["obs"]["access_url"], "error": f["error"].splitlines()[0]}
                                 for f in failed[:3]
                             ]}
            continue
        if split == "saturation":
            flagged = [e for e in result["epochs"] if any(
                i["severity"] == "reject" and i["code"] == "flagged_pixels"
                and any(word in i["message"] for word in ("NONLINEAR", "OVERFLOW"))
                for i in e["issues"]
            )]
            saturation[name] = {"epochs": result["n_epochs"], "valid_pairs": len(result["comparisons"]),
                                "explicitly_flagged_epochs": len(flagged),
                                "passed": bool(flagged) and not result["comparisons"] and not result["null_tests"]}
            continue
        pairs = usable_pairs(result)
        objects[name] = {"status": "measured" if len(pairs) >= MIN_PAIRS else "too_few_pairs",
                         "split": split, "eligible_pairs": len(pairs)}
        if len(pairs) >= MIN_PAIRS:
            (fit if split == "fit" else held)[name] = pairs

    fit_epochs = {epoch for rows in fit.values() for row in rows for epoch in row[:2]}
    held_epochs = {epoch for rows in held.values() for row in rows for epoch in row[:2]}
    result = {"scope": manifest["scope"], "objects": objects, "saturation_challenge": saturation,
              "fit_stars": len(fit), "held_out_stars": len(held),
              "shared_fit_holdout_exposures": sorted(fit_epochs & held_epochs)}
    if len(fit) < MIN_STARS or len(held) < MIN_STARS or fit_epochs & held_epochs:
        return result | {"status": "insufficient_independent_data", "floor": None}
    floor = fit_floor(fit)
    return result | {
        "status": "measured",
        "floor": floor,
        "coverage_gate": coverage_gate(held, floor),
        "held_out": {
            name: {"pairs": len(rows),
                   "formal_5sigma": sum(abs(significance(row, 0)) >= DETECTION_SIGMA for row in rows),
                   "with_floor_5sigma": sum(abs(significance(row, floor)) >= DETECTION_SIGMA for row in rows)}
            for name, rows in held.items()
        },
    }


# Command-line entry: measure the calibration objects and write the report.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--probe-epochs", type=int, help="probe up to this many epochs per selected target without fitting")
    parser.add_argument("--refresh", action="store_true", help="redo cached selected measurements")
    parser.add_argument("--only", help="comma-separated target IDs to acquire")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.probe_epochs is not None and (args.probe_epochs < 1 or not args.online):
        parser.error("--probe-epochs needs --online and a positive epoch limit")
    contents = (BENCH / "calibration_followup_manifest.json").read_bytes()
    manifest = json.loads(contents)
    old = json.loads((BENCH / "manifest.json").read_bytes())
    if {o["id"] for o in old["objects"]} & {o["id"] for o in manifest["objects"]}:
        raise ValueError("Follow-up stars overlap the original benchmark")
    target_ids = {o["id"] for o in manifest["objects"]}
    selected = set(args.only.split(",")) if args.only else target_ids
    if selected - target_ids:
        parser.error("--only contains unknown target IDs")
    CACHE.mkdir(parents=True, exist_ok=True)
    measurements = {}
    probe = {}
    for obj in manifest["objects"]:
        path = CACHE / f"{obj['id']}.json"
        if args.online and obj["id"] in selected and (args.probe_epochs or args.refresh or not path.exists()):
            result = pipeline.analyze(
                obj["ra"], obj["dec"], obj["detector"], limit=args.probe_epochs, wavelength_source="wcs",
                query_archive=partial(archive.query, timeout=15, retries=0, manifest_dir=CACHE / "manifests"),
                fetch_cutout=partial(cutouts.fetch, timeout=20, retries=0),
            )
            public = api._public(result)
            # Save complete results for offline scoring. A transient failure stays retryable.
            if args.probe_epochs:
                failed = public["failed_downloads"]
                probe[obj["id"]] = {
                    "archive_status": public["archive_status"], "archive_errors": public["archive_errors"],
                    "epochs_loaded": public["n_epochs"], "failed_cutouts": len(failed),
                    "example_error": failed[0]["error"].splitlines()[0] if failed else None,
                }
            else:
                if public["archive_status"] == "live" and not public["failed_downloads"]:
                    atomic_write(path, json.dumps(public, allow_nan=False).encode())
                measurements[obj["id"]] = public
            print(obj["id"], public["archive_status"], flush=True)
        elif path.exists():
            measurements[obj["id"]] = json.loads(path.read_bytes())
    if args.probe_epochs:
        output = {"status": "archive_connectivity_probe", "epoch_limit_per_target": args.probe_epochs, "objects": probe}
    else:
        output = report(manifest, measurements)
    output["manifest_sha256"] = hashlib.sha256(contents).hexdigest()
    path = args.output or CACHE / ("probe.json" if args.probe_epochs else "report.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, (json.dumps(output, indent=1, allow_nan=False) + "\n").encode())
    print(json.dumps(output, indent=1))


if __name__ == "__main__":
    main()

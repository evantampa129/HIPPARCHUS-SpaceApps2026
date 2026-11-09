"""Pixel-level naive differencing against the full pipeline, on the same cached exposures.

Unlike reproduce_pair_check.py (which works from the stored per-epoch flux numbers), this script reads the cutout
pixels themselves: it reprojects, sums an aperture and subtracts, with every flag ignored.

Stage: Verify (a baseline that shows what the quality checks change).
Inputs : the cached cutouts of the three published targets (offline, no network).
Outputs: submission/evidence/naive_baseline_pixels.json (never naive_baseline.json) and a short table on stdout.

For every pair of exposures of one target we compute two answers:

* naive: reproject b onto a, ignore every flag, ignore the wavelength, ignore
  the detector, subtract the aperture sums and divide by the propagated error.
  This is what a quick differencing script would do.
* pipeline: the rules of compare.py (usable epochs, wavelength within half a
  channel, clean aperture and sky, same-visit pairs kept as null tests).

A naive "detection" is |significance| >= 5, the same threshold the pipeline
uses. We count the naive detections the pipeline refused. We call them
"unreliable", not "false": for a real variable like RW Aur we cannot say the
star did not change, only that the pair cannot show it.

Run:  python scripts/naive_baseline_pixels.py --cache DIR [--cache DIR2 ...]      (or set HIPPARCHUS_CACHE_DIR; offline, nothing is downloaded)

The caches together must hold the SPHEREx cutouts of the three targets. The repository's own data/cache has only RW Aur and
part of Barnard's Star, so pass it together with a cache that has the rest; the pair counts would not match otherwise. The script stops with an error when they do not.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from collections import Counter
from itertools import combinations
from pathlib import Path

os.environ["HIPPARCHUS_OFFLINE"] = "1"   # never open a connection
os.environ["HIPPARCHUS_PUBLIC"] = "1"    # archive listings come from the stored data/manifests, not from IRSA


def _merged_cache():
    """Cache directories given with --cache (repeatable) or HIPPARCHUS_CACHE_DIR, merged by symlink into a temporary folder.

    Cutout file names are hashes of the request, so two caches never disagree about a name. cutouts.CACHE_DIR is read when
    hipparchus is imported, so this runs first."""
    dirs = [Path(a).expanduser() for flag, a in zip(sys.argv, sys.argv[1:]) if flag == "--cache"]
    if os.environ.get("HIPPARCHUS_CACHE_DIR"):
        dirs.append(Path(os.environ["HIPPARCHUS_CACHE_DIR"]).expanduser())
    if not dirs:
        return
    merged = Path(tempfile.mkdtemp(prefix="hipparchus_cache_"))
    for d in dirs:
        for f in d.iterdir():
            if f.suffix in {".fits", ".json"} and not (merged / f.name).exists():
                (merged / f.name).symlink_to(f.resolve())
    os.environ["HIPPARCHUS_CACHE_DIR"] = str(merged)


_merged_cache()

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from hipparchus import pipeline
from hipparchus.compare import (
    DETECTION_SIGMA,
    MIN_SKY_PIX,
    _rings,
    compare,
    compatibility,
    reproject_epoch,
)

# We only use the three published dev targets; no benchmark holdout is touched.
TARGETS = [
    ("rw_aur", "RW Aurigae", 76.956, 30.401, "SPHEREx-D1"),
    ("barnard", "Barnard's Star", 269.4463, 4.7667, "SPHEREx-D6"),
    ("wise0855", "WISE 0855-0714", 133.76, -7.2424, "SPHEREx-D6"),
]
OUT = ROOT / "submission" / "evidence" / "naive_baseline_pixels.json"
PUBLISHED = {  # evidence file of each target: its pair counts are the ones this run must reproduce
    "rw_aur": "rw_aur_spherex-d1.json", "barnard": "barnard_spherex-d6.json", "wise0855": "wise0855_spherex-d6.json"}


def naive_flux(img, var, x, y, r_ap, r_in, r_out):
    """Aperture sum minus median sky; flags are ignored and NaN pixels are skipped, as a quick script would."""
    ap, sky = _rings(img.shape, x, y, r_ap, r_in, r_out)
    ok_ap = ap & np.isfinite(img) & np.isfinite(var)
    ok_sky = sky & np.isfinite(img)
    if ok_ap.sum() == 0 or ok_sky.sum() < MIN_SKY_PIX:
        return None
    bkg = float(np.median(img[ok_sky]))
    flux = float(np.sum(img[ok_ap] - bkg))
    err = float(np.sqrt(np.sum(var[ok_ap]) + ok_ap.sum() ** 2 * np.var(img[ok_sky]) / ok_sky.sum()))
    return flux, err


def naive_pair(a, b):
    """Naive significance of b - a on a's grid, or None when even a naive sum is impossible."""
    from hipparchus.compare import APERTURE_PX, SKY_INNER, SKY_OUTER
    b_img, _fp, b_var, _bb = reproject_epoch(b, a)
    fa = naive_flux(a.image, a.variance, a.x, a.y, APERTURE_PX, SKY_INNER, SKY_OUTER)
    fb = naive_flux(b_img, b_var, a.x, a.y, APERTURE_PX, SKY_INNER, SKY_OUTER)
    if fa is None or fb is None:
        return None
    err = float(np.hypot(fa[1], fb[1]))
    if not err > 0:
        return None
    return (fb[0] - fa[0]) / err


# Run the naive pixel-difference baseline on one target and count what it flags.
def run_target(tid, name, ra, dec, det):
    loaded = pipeline.load_epochs(ra, dec, det)
    epochs = sorted(loaded["epochs"], key=lambda e: e.mjd)
    row = Counter()
    refused_detect = Counter()   # naive detections on refused pairs, by reason group
    for a, b in combinations(epochs, 2):
        row["pairs"] += 1
        v = compatibility(a, b)
        sig_naive = naive_pair(a, b)
        if sig_naive is None:
            row["naive_no_number"] += 1
        else:
            row["naive_measured"] += 1
            if abs(sig_naive) >= DETECTION_SIGMA:
                row["naive_detections"] += 1
        if v.comparable:
            c = compare(a, b)
            if not c["verdict"]["comparable"]:
                # Refused only after alignment (flagged or missing aperture pixels).
                v_codes = tuple(sorted(set(c["verdict"]["codes"])))
                row["pipeline_refused"] += 1
                if sig_naive is not None and abs(sig_naive) >= DETECTION_SIGMA:
                    refused_detect[v_codes] += 1
            elif v.kind == "null_test":
                row["pipeline_null_tests"] += 1
                row["pipeline_null_detections"] += int(c["changed"])
            else:
                row["pipeline_comparisons"] += 1
                row["pipeline_detections"] += int(c["changed"])
        else:
            row["pipeline_refused"] += 1
            if sig_naive is not None and abs(sig_naive) >= DETECTION_SIGMA:
                refused_detect[tuple(sorted(set(v.codes)))] += 1
    avoided = sum(refused_detect.values())
    return {
        "id": tid, "name": name, "detector": det, "n_epochs": len(epochs),
        "n_usable_epochs": sum(e.usable for e in epochs),
        "pairs": row["pairs"],
        "naive": {"pairs_with_a_number": row["naive_measured"], "pairs_without_a_number": row["naive_no_number"],
                  "detections": row["naive_detections"]},
        "pipeline": {"refused": row["pipeline_refused"], "comparisons": row["pipeline_comparisons"],
                     "detections": row["pipeline_detections"], "null_tests": row["pipeline_null_tests"],
                     "null_test_detections": row["pipeline_null_detections"]},
        "naive_detections_on_refused_pairs": avoided,
        "naive_detections_on_refused_pairs_by_reason": {"+".join(k): n for k, n in sorted(refused_detect.items())},
    }


def check_against_published(rows):
    """The pair rule must give the published counts; if it does not, the cache is incomplete and the numbers are not comparable."""
    for r in rows:
        ev = json.loads((ROOT / "submission" / "evidence" / PUBLISHED[r["id"]]).read_text())
        n = ev["n_epochs"]
        published_pairs = n * (n - 1) // 2
        if r["pairs"] != published_pairs:
            sys.exit(f"{r['id']}: {r['pairs']} pairs from this cache, {published_pairs} published. The cache is incomplete; use --cache.")
        if r["pipeline"]["comparisons"] != len(ev["comparisons"]):
            sys.exit(f"{r['id']}: {r['pipeline']['comparisons']} valid comparisons here, {len(ev['comparisons'])} published")
        if r["pipeline"]["null_tests"] != len(ev["null_tests"]):
            sys.exit(f"{r['id']}: {r['pipeline']['null_tests']} null tests here, {len(ev['null_tests'])} published")


# Run the baseline on every target, check against the published counts, and print the totals.
def main():
    rows = [run_target(*t) for t in TARGETS]
    check_against_published(rows)
    tot = lambda f: sum(f(r) for r in rows)
    out = {
        "label": "MEASURED on stored SPHEREx cutouts (offline); an engineering comparison, not a scientific acceptance",
        "rule": f"detection = |difference / propagated error| >= {DETECTION_SIGMA:g}; naive = no flags, no wavelength rule, no usable-epoch filter",
        "targets": rows,
        "totals": {
            "pairs": tot(lambda r: r["pairs"]),
            "naive_detections": tot(lambda r: r["naive"]["detections"]),
            "pipeline_detections": tot(lambda r: r["pipeline"]["detections"]),
            "pipeline_refused": tot(lambda r: r["pipeline"]["refused"]),
            "naive_detections_on_refused_pairs": tot(lambda r: r["naive_detections_on_refused_pairs"]),
        },
        "caveat": ("'Unreliable' means the pair cannot separate variability from the spectrum, flagged pixels or missing data. "
                   "It does not mean the star did not change. Pairs of one target share exposures and are not independent."),
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    for r in rows:
        print(r["id"], r["pairs"], "naive det", r["naive"]["detections"], "pipeline det", r["pipeline"]["detections"],
              "refused", r["pipeline"]["refused"], "naive det on refused", r["naive_detections_on_refused_pairs"],
              r["naive_detections_on_refused_pairs_by_reason"])
    print(out["totals"])


if __name__ == "__main__":
    main()

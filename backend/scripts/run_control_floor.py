"""Control-star floor: the measurement of docs/PREREGISTRATION_CONTROL_FLOOR.md, exactly as written there. EXPERIMENTAL.

    python backend/scripts/run_control_floor.py

Reads only the 24 stars of submission/control_stars/targets.json and their cutouts already in data/cache/control_floor (offline: nothing is downloaded).
Before the first measurement the run log records the SHA-256 of this script, the pre-registration, calibration_floor.py, pipeline.py and the cutout list, and every
cutout file is checked against the hashes written at download time. Nothing is printed about any star before all 24 are processed.
Output: submission/evidence/control_floor.json (also holds the run log). It replaces no published number.
"""
import hashlib
import json
import math
import subprocess
import sys
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import run_benchmark as rb  # noqa: E402
from hipparchus import calibration_floor as cf, cutouts, pipeline  # noqa: E402

CACHE = ROOT / "data" / "cache" / "control_floor"
TARGETS = ROOT / "submission" / "control_stars" / "targets.json"
DOWNLOAD_LOG = ROOT / "local" / "control_download_log.json"
HASH_LIST = ROOT / "local" / "control_cutouts_sha256.txt"
HASH_LIST_SHA = "e4d51700a3d87faf3293b6ce547e57776f65a875c8b1bc9119e075f70b03d8d7"
TARGETS_SHA = "ea1de8656de1920258bfd0ea8aeae5be3d7f89c50f9022aa7640995d91cc9f01"
OUT = ROOT / "submission" / "evidence" / "control_floor.json"
PUBLISHED_FLOOR = 0.0234
SIZE_DEG, EPOCH_CAP = 0.10, 30
MIN_STARS, MIN_PAIRS_PER_STAR, MIN_POOLED, SPREAD_FACTOR, MIN_STARS_SPREAD, F_MIN_FOR_SPREAD = 15, 10, 150, 3.0, 5, 0.001


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        sys.exit("the tree is not clean: refusing to run")
    assert sha(HASH_LIST) == HASH_LIST_SHA and sha(TARGETS) == TARGETS_SHA, "target list or cutout hash list differs from the pre-registration"
    stars = json.loads(TARGETS.read_text())["stars"]
    dl = json.loads(DOWNLOAD_LOG.read_text())["stars"]
    expected = dict(line.split("  ", 1)[::-1] for line in HASH_LIST.read_text().splitlines())   # file -> sha
    bad_files = {f for f, h in expected.items() if not (CACHE / "cutouts" / f).is_file() or sha(CACHE / "cutouts" / f) != h}
    log = {"started": subprocess.run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True).stdout.strip(),
           "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
           "sha256": {"run_control_floor.py": sha(Path(__file__)), "PREREGISTRATION_CONTROL_FLOOR.md": sha(ROOT / "submission" / "preregistrations" / "PREREGISTRATION_CONTROL_FLOOR.txt"),
                      "calibration_floor.py": sha(ROOT / "backend" / "hipparchus" / "calibration_floor.py"), "pipeline.py": sha(ROOT / "backend" / "hipparchus" / "pipeline.py"),
                      "cutout_hash_list": HASH_LIST_SHA, "targets.json": TARGETS_SHA},
           "cutout_files_checked": len(expected), "cutout_files_mismatching": sorted(bad_files)}
    OUT.write_text(json.dumps({"run_log": log}, indent=1))   # the run log is on disk before the first measurement
    budget = rb.Budget(3600)
    per_star, pooled = [], []
    for st in stars:
        sid = str(st["gaia_source_id"])
        d = dl[sid]
        rec = {"gaia_source_id": st["gaia_source_id"], "detector": d.get("detector"), "n_files": len(d.get("files", []))}
        if any(f.get("file") in bad_files for f in d.get("files", [])) or any("error" in f for f in d.get("files", [])):
            per_star.append({**rec, "status": "unusable", "reason": "a cutout file is missing, has the wrong hash or failed to download"})
            continue
        r = pipeline.analyze(st["ra"], st["dec"], d["detector"], limit=EPOCH_CAP, size=SIZE_DEG,
                             query_archive=lambda ra, dec: rb.sia_query(ra, dec, budget, False, cache=CACHE),
                             fetch_cutout=partial(cutouts.fetch, cache_dir=CACHE / "cutouts", offline=True))
        rows, n_unusable, n_sigma0 = [], 0, 0
        for c in r["comparisons"]:
            fa = (c.get("flux_a") or {}).get("flux")
            R, e = c.get("flux_ratio"), c.get("delta_flux_err")
            if not (R is not None and math.isfinite(R) and e is not None and math.isfinite(e) and e >= 0 and fa and fa > 0):
                n_unusable += 1
                continue
            sig = e / fa
            if sig == 0:
                n_sigma0 += 1
                continue
            rows.append({"deviation": R - 1.0, "sigma_stat": sig})
        est = cf.estimate(rows) if len(rows) >= 10 else {"floor": None, "n_ratios": len(rows), "reason": "fewer than 10 usable pairs"}
        per_star.append({**rec, "status": "measured", "n_epochs": r["n_epochs"], "n_pairs_used": len(rows), "n_comparisons_unusable": n_unusable,
                         "n_sigma_zero": n_sigma0, "refused_pairs": r["refused_pairs"], "estimate": est})
        pooled += rows
    est = cf.estimate(pooled)
    good = [s for s in per_star if s["status"] == "measured" and s["n_pairs_used"] >= MIN_PAIRS_PER_STAR]
    measurable = len(good) >= MIN_STARS and len(pooled) >= MIN_POOLED
    verdict, lo, hi = None, None, None
    if not measurable:
        verdict = "NOT MEASURABLE"
    else:
        lo, hi = est["interval_68"]
        verdict = "THE PUBLISHED FLOOR STANDS" if lo <= PUBLISHED_FLOOR <= hi else ("THE PUBLISHED FLOOR IS TOO LOW" if lo > PUBLISHED_FLOOR else "THE PUBLISHED FLOOR IS TOO HIGH")
    fs = [s["estimate"]["floor"] for s in good if s["estimate"].get("floor") is not None and s["estimate"]["floor"] > F_MIN_FOR_SPREAD]
    spread = (max(fs) / min(fs)) if len(fs) >= MIN_STARS_SPREAD else None
    out = {"label": "EXPERIMENTAL: calibration floor measured on 24 control stars by docs/PREREGISTRATION_CONTROL_FLOOR.md. It replaces no published number.",
           "run_log": log, "published_floor": PUBLISHED_FLOOR, "n_stars": len(stars), "n_stars_with_10_pairs": len(good), "n_pooled_pairs": len(pooled), "pooled_estimate": est,
           "measurable": measurable, "verdict_against_published": verdict, "per_star_floor_spread_largest_over_smallest": spread, "stars_differ": bool(spread and spread > SPREAD_FACTOR),
           "median_per_star_floor": (sorted(s["estimate"]["floor"] for s in good if s["estimate"].get("floor") is not None)[len([1 for s in good if s["estimate"].get("floor") is not None]) // 2] if good else None),
           "caveats": ["The pairs share epochs, so they are not independent and the interval is optimistic.", "Sigma is the pipeline's own error of the ratio, not the value recovered from stored significances."],
           "stars": per_star}
    OUT.write_text(json.dumps(out, indent=1, allow_nan=False))
    print(verdict, len(good), len(pooled), est)


if __name__ == "__main__":
    main()

"""Fetch the SPHEREx D1 exposures of one bounded field for the blind-discovery prototype, with provenance.

The field is the 0.1 degree square around a calibration FIT star (WD 0947+857 by default), chosen so that
no holdout star of the calibration split is measured here. The exposure list is the survey's list for that
star, after the exclusion of exposures already used in the project's development (see
survey_calibration_coverage.py), so every exposure fetched is one the project has not measured before.

This is not an all-sky scan: one position, the exposures the archive lists for it, at most MAX_EXPOSURES.
Downloads go through cutouts.fetch (cached, retried, checksummed) with a small thread pool, and the run
can be repeated: files already on disk are reused.

Output: submission/benchmark/discovery_field_manifest.json (exposure ids, release, detector, MJD, URL, sha256).
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hipparchus import archive, cutouts
from hipparchus.cache_io import atomic_write

# Repository root and the survey, output and cache locations this script reads and writes.
ROOT = Path(__file__).resolve().parents[2]
SURVEY = ROOT / "submission" / "benchmark" / "calibration_coverage_v3.json"
OUT = ROOT / "submission" / "benchmark" / "discovery_field_manifest.json"
CACHE = ROOT / "data" / "cache" / "calibration_coverage"
# Cutout width in degrees, and the most exposures one run will fetch.
SIZE_DEG = 0.1
MAX_EXPOSURES = 90


# Fetch the listed D1 cutouts of the chosen fit star and write the manifest of what was fetched.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--star", default="wd_0947p857")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--output", type=Path, default=OUT)
    args = ap.parse_args()
    survey = json.loads(SURVEY.read_text())
    star = survey["candidates"][args.star]
    if args.star not in survey["proposed_split"]["fit"]:
        raise SystemExit(f"{args.star} is not a fit star of the current split; the discovery field must not touch the holdout")
    ra, dec = star["ra"], star["dec"]
    manifest = archive.query(ra, dec, timeout=60, retries=2, manifest_dir=CACHE)
    wanted = set(star["coverage"]["d1_exposure_ids"])
    obs = sorted((o for o in manifest["observations"] if o["detector"] == "SPHEREx-D1" and o["obs_id"] in wanted),
                 key=lambda o: o["mjd_mid"])[:MAX_EXPOSURES]
    t0 = time.perf_counter()

    # Download one exposure's cutout; a failure becomes a row with an error so no exposure goes missing silently.
    def one(o):
        try:
            c = cutouts.fetch(o["access_url"], ra, dec, SIZE_DEG)
            return {"obs_id": o["obs_id"], "release": o["release"], "detector": o["detector"], "mjd_mid": o["mjd_mid"],
                    "url": c["url"], "sha256": c["sha256"], "cached_before": c["cached"], "path": str(Path(c["path"]).relative_to(ROOT))}
        except Exception as e:  # a failed download is a recorded result, never a silent gap
            return {"obs_id": o["obs_id"], "release": o["release"], "error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(one, obs))
    out = {"schema_version": 1, "label": "real SPHEREx D1 cutouts; one bounded field; no all-sky scan",
           "star": args.star, "ra": ra, "dec": dec, "size_deg": SIZE_DEG, "n_listed": len(obs),
           "n_fetched": sum("error" not in r for r in rows), "n_failed": sum("error" in r for r in rows),
           "archive_status": manifest.get("archive_status"), "survey_file": "submission/benchmark/calibration_coverage_v3.json",
           "development_exposures_excluded": survey["development_exposures_removed_from_candidates"],
           "exposures": rows, "runtime_s": time.perf_counter() - t0}
    atomic_write(args.output, (json.dumps(out, indent=1) + "\n").encode())
    print(json.dumps({k: out[k] for k in ("n_listed", "n_fetched", "n_failed", "archive_status", "runtime_s")}, indent=1))


if __name__ == "__main__":
    main()

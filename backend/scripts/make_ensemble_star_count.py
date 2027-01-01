"""Step 1 of docs/ENSEMBLE_PHOTOMETRY_PLAN.md: how many reference stars does each valid RW Aur pair have? (OFFLINE, stored cutouts only; EXPERIMENTAL)

    python scripts/make_ensemble_star_count.py [--write]

A reference star is a local maximum that passes the criteria the single control star already uses (clean pixels, away from the target and from the edge,
detected above 10 flux errors in epoch a, finite in both epochs). Nothing is downloaded: the cutouts are read from the verified local cache.
The plan stops here if fewer than half of the valid pairs have 10 or more stars."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter

ROOT = Path(__file__).resolve().parents[2]
# Make the backend package importable when this file is run as a script.
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import compare, cutouts, quality  # noqa: E402

EVID = ROOT / "submission" / "evidence"
MIN_STARS = 10
SNR_MIN = 10.0


# Candidate reference stars in epoch a: clean local maxima away from the target and the edge, detected above SNR_MIN.
def _stars(a, b_img, bad):
    ny, nx = a.image.shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    edge = compare.APERTURE_PX + 1
    ok = (~bad & np.isfinite(a.image) & ((xx - a.x) ** 2 + (yy - a.y) ** 2 >= (compare.APERTURE_PX + compare.SKY_OUTER) ** 2)
          & (xx >= edge) & (xx <= nx - 1 - edge) & (yy >= edge) & (yy <= ny - 1 - edge))
    filled = np.where(np.isfinite(a.image), a.image, -np.inf)
    ok &= filled == maximum_filter(filled, size=3, mode="constant", cval=-np.inf)
    out = []
    for y, x in zip(*np.nonzero(ok)):
        pa = compare.photometry(a.image, a.variance, a.bad, float(x), float(y))
        if not (np.isfinite(pa["flux"]) and pa["flux"] > SNR_MIN * pa["flux_err"]):
            continue
        out.append((float(x), float(y)))
    return out


# Count, for each valid pair, the reference stars that are also finite in epoch b, and decide whether the plan continues.
def build() -> dict:
    run = json.loads((EVID / "rw_aur_spherex-d1.json").read_text())
    ra, dec = run["ra"], run["dec"]
    urls = {e["obs_id"]: e["provenance"]["obs"]["access_url"] for e in run["epochs"]}
    cache = {}

    # Load each epoch once and reuse it for every pair.
    def epoch(obs_id):
        if obs_id not in cache:
            c = cutouts.fetch(urls[obs_id], ra, dec, offline=True)
            cache[obs_id] = quality.load(c["path"], obs_id, ra, dec, None)
        return cache[obs_id]

    pairs = []
    for c in run["comparisons"]:
        a, b = epoch(c["a"]), epoch(c["b"])
        b_img, footprint, b_var, b_bad = compare.reproject_epoch(b, a)
        bad = a.bad | (b_bad > 0) | (footprint == 0) | ~np.isfinite(b_img)
        cand = _stars(a, b_img, bad)
        n = 0
        for x, y in cand:
            pb = compare.photometry(b_img, b_var, bad, x, y)
            if np.isfinite(pb["flux"]):
                n += 1
        pairs.append({"a": c["a"], "b": c["b"], "n_stars": n})
    n_ok = sum(p["n_stars"] >= MIN_STARS for p in pairs)
    return {"label": "EXPERIMENTAL", "plan": "docs/ENSEMBLE_PHOTOMETRY_PLAN.md", "step": "1: count the stars per valid pair",
            "criteria": {"min_stars": MIN_STARS, "snr_min": SNR_MIN, "rule": "local maximum, clean pixels, outside the target aperture plus sky ring, away from the edge, detected in epoch a, finite in epoch b"},
            "pairs": pairs, "n_pairs": len(pairs), "n_pairs_with_enough": n_ok,
            "continue": bool(n_ok * 2 >= len(pairs)),
            "verdict": "enough stars: the plan may continue" if n_ok * 2 >= len(pairs) else "not useful: fewer than half of the valid pairs have 10 or more reference stars, so the plan stops here",
            "no_download": True}


# Print the summary, and write the full JSON to the evidence folder with --write.
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    out = build()
    text = json.dumps(out, indent=1) + "\n"
    if a.write:
        (EVID / "ensemble_star_count.json").write_text(text)
    print(json.dumps({k: out[k] for k in ("pairs", "n_pairs", "n_pairs_with_enough", "verdict")}, indent=1))

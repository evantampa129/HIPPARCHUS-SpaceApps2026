"""How well the single-epoch aperture error describes real blank sky (descriptive).

photometry() quotes err^2 = sum(VARIANCE in aperture) + n^2 * var(annulus)/n_sky.
We place apertures on sky away from the target and compare the real scatter of
the sky-subtracted sums with three error models: the production formula, the
VARIANCE term alone, and VARIANCE plus a MAD-based sky term.

Most cached cutouts are 29x29 px around the target, so every aperture there has
the target inside its 4-7 px annulus. An earlier version of this script used
those cutouts and measured the target instead of the sky. We now use only the
larger cutouts and keep apertures at least MIN_DIST px from the target.

Output: submission/benchmark/aperture_error_blank_sky.json. No production code
changes; the published rule is unchanged.
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
from astropy.io import fits
from hipparchus.compare import SKY_INNER, SKY_OUTER, _rings
from hipparchus.quality import APERTURE_PX, BAD_PLANES, _plane_masks

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "benchmark" / "aperture_error_blank_sky.json"
SEED, PER_FILE = 20261123, 40
MIN_SIZE = 60   # px; smaller cutouts cannot hold an annulus that misses the target
MIN_DIST = 15   # px from the target: 7 px annulus + 2 px aperture + about 2 PSF FWHM


# Robust standard deviation (1.4826 x MAD).
def rsd(z):
    z = np.asarray(z, float)
    return float(1.4826 * np.median(np.abs(z - np.median(z))))


# Place apertures on blank sky in the large cutouts and compare their real scatter with the error models.
def main() -> None:
    rng = np.random.default_rng(SEED)
    rows, n_files = [], 0
    for f in sorted(glob.glob(str(ROOT / "data" / "cache" / "*.fits"))):
        with fits.open(f) as h:
            if min(h["IMAGE"].data.shape) < MIN_SIZE:
                continue
            img = h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float)
            var = h["VARIANCE"].data.astype(float)
            flags = h["FLAGS"].data.astype(np.int64)
            planes = _plane_masks(h["FLAGS"].header)
        n_files += 1
        # We use the same rejecting planes as production, read from this file's own header.
        bad_bits = sum(b for name, b in planes.items() if name in BAD_PLANES)
        bad = ~np.isfinite(img) | ~np.isfinite(var) | ((flags & bad_bits) != 0)
        src = (flags & planes.get("SOURCE", 0)) != 0
        ny, nx = img.shape
        cx, cy = (nx - 1) / 2, (ny - 1) / 2
        # Try random positions away from the target and keep those with enough clean sky.
        for _ in range(PER_FILE):
            x, y = rng.uniform(SKY_OUTER + 1, nx - SKY_OUTER - 2), rng.uniform(SKY_OUTER + 1, ny - SKY_OUTER - 2)
            if np.hypot(x - cx, y - cy) < MIN_DIST:
                continue
            ap, sky = _rings(img.shape, x, y, APERTURE_PX, SKY_INNER, SKY_OUTER)
            ok = sky & ~bad
            if (ap & bad).any() or ok.sum() < 8:
                continue
            b = np.median(img[ok])
            n = int(ap.sum())
            mad = 1.4826 * np.median(np.abs(img[ok] - b))
            rows.append((float(np.sum(img[ap] - b)), float(np.sqrt(var[ap].sum())),
                         float(np.sqrt(n ** 2 * np.var(img[ok]) / ok.sum())), float(np.sqrt(n ** 2 * mad ** 2 / ok.sum())),
                         bool(src[ap].any() or src[sky].any())))
    # Split the rows into the measured numbers (sum and three error terms) and a source-in-aperture flag.
    r = np.array([x[:4] for x in rows])
    has_src = np.array([x[4] for x in rows])

    # Scatter of flux over error for each error model, over the apertures selected by mask m.
    def summary(m):
        models = {"production": np.hypot(r[m, 1], r[m, 2]), "variance_only": r[m, 1],
                  "variance_plus_mad_sky": np.hypot(r[m, 1], r[m, 3])}
        return {"n_apertures": int(m.sum()),
                "median_sky_over_variance_term": float(np.median(r[m, 2] / r[m, 1])),
                "flux_over_error_robust_sd": {k: rsd(r[m, 0] / e) for k, e in models.items()}}

    # Build the result record and write it as JSON.
    out = {
        "schema_version": 1,
        "label": "MEASURED on real SPHEREx cutouts (DR1 and QR3) of at least 60 px, at least 15 px from the target",
        "seed": SEED, "n_files": n_files,
        "all_positions": summary(np.ones(len(r), bool)),
        "no_catalogued_source_in_aperture_or_annulus": summary(~has_src),
        "caveat": "Only the larger cutouts qualify, so this covers few fields; the SOURCE plane marks catalogued sources only.",
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

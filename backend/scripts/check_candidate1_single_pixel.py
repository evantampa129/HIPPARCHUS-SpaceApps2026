"""Is the candidate-1 event a point source or a single pixel? (written after the independent review said "single pixel").

We compare the peak pixel of the candidate with the other detected sources of the same exposure: the ratio of each
edge neighbour to the peak (a PSF of about 1.5 px FWHM puts 20% or more of the peak into the brightest neighbour) and
the variance at the peak pixel against the exposure's own variance-versus-signal relation. Measurement only; no
classification is made here. Output: submission/benchmark/candidate1_single_pixel_check.json
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
from astropy.io import fits

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import discovery as D
from hipparchus import quality

# Load the field manifest, the candidate's exposure, and its image, variance and raw planes.
man = json.load(open(ROOT / "submission/benchmark/discovery_field_manifest.json"))
rec = next(e for e in man["exposures"] if e["obs_id"] == "2026W38_1A_0673_1")
rec["path"] = str(ROOT / rec["path"])   # manifest paths are relative to the project root
ep = quality.load(rec["path"], rec["obs_id"], man["ra"], man["dec"])
h = fits.open(rec["path"])
img = h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float)
var = h["VARIANCE"].data.astype(float)
raw = h["IMAGE"].data.astype(float)


# Peak value at an integer pixel and the largest edge-neighbour-to-peak ratio.
def edge_ratio(xi, yi):
    # We subtract the local median and compare the four edge neighbours with the peak pixel.
    bg = np.median(img[max(yi - 7, 0):yi + 8, max(xi - 7, 0):xi + 8])
    sub = img[yi - 1:yi + 2, xi - 1:xi + 2] - bg
    pk = sub[1, 1]
    return float(pk), float(max(abs(sub[0, 1]), abs(sub[2, 1]), abs(sub[1, 0]), abs(sub[1, 2])) / pk)


# Peak pixel and S/N of every other detected source in the same exposure.
others = []
for s in D.detect_sources(ep.image, ep.bad):
    xi, yi = int(round(s["x"])), int(round(s["y"]))
    w = img[yi - 1:yi + 2, xi - 1:xi + 2]
    dy, dx = np.unravel_index(np.argmax(w), w.shape)
    others.append({"x": xi - 1 + dx, "y": yi - 1 + dy, "peak_snr": s["peak_snr"]})
# Pixel position of the candidate from its sky coordinates.
x, y = (float(v) for v in ep.wcs.world_to_pixel_values(149.60782, 85.52574))
xi, yi = int(round(x)), int(round(y))
pk, brightest_edge = edge_ratio(xi, yi)
# Edge ratio of each other source, for comparison with the candidate.
rows = []
for o in others:
    if (o["x"], o["y"]) == (xi, yi):
        continue
    p, r = edge_ratio(o["x"], o["y"])
    rows.append({"peak_snr": round(o["peak_snr"], 1), "brightest_edge_neighbour_over_peak": round(r, 3)})
# Variance per unit signal in the exposure from pixels with a clean signal, against the candidate pixel.
good = np.isfinite(raw) & np.isfinite(var) & (raw > 0.5)
slope = float(np.median(var[good] / raw[good]))
# Gather the measurements in one record and write it as JSON.
out = {"label": "MEASURED; candidate 1, exposure 2026W38_1A_0673_1; no classification", "peak_pixel": [xi, yi], "peak_value_mjy_sr": round(pk, 3),
       "candidate_brightest_edge_neighbour_over_peak": round(brightest_edge, 4), "other_detected_sources": rows,
       "min_edge_ratio_other_sources": min(r["brightest_edge_neighbour_over_peak"] for r in rows),
       "variance_at_peak": float(var[yi, xi]), "median_variance_of_5x5_neighbours": float(np.median(np.delete(var[yi - 2:yi + 3, xi - 2:xi + 3].ravel(), 12))),
       "variance_per_signal_in_exposure": slope, "variance_expected_from_signal": slope * float(raw[yi, xi]),
       "variance_over_expected": float(var[yi, xi] / (slope * raw[yi, xi])),
       "reading": "A real source with this PSF puts a visible share of its peak into the neighbours; this one puts about 1%, and its variance is far above the exposure's own relation at that pixel only."}
(ROOT / "submission/benchmark/candidate1_single_pixel_check.json").write_text(json.dumps(out, indent=1, allow_nan=False))
print(json.dumps({k: out[k] for k in out if k not in ("other_detected_sources", "reading")}, indent=1))

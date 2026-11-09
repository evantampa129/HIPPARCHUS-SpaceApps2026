"""False-colour image of RW Aur from three stated wavelength ranges of the stored SPHEREx epochs (display only; no new measurement).

Each usable epoch is placed in one range by the wavelength at the star. The epochs of a range are re-projected onto the sky grid of the first epoch and averaged
with inverse-variance weights (flagged pixels left out). The three averages become the blue, green and red channels (shortest range blue, longest red) and share
one asinh stretch, so the colours compare like with like. This is NOT a calibrated colour: RW Aur is a variable star, so each channel mixes wavelength and time.

    python scripts/make_false_colour.py --cache ~/projects/HIPPARCHUS/data/cache      # offline; writes the figure, the Judge Mode copy and the evidence JSON
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

# Work only from stored listings and the local cache, with no network.
os.environ.setdefault("HIPPARCHUS_PUBLIC", "1")   # stored listings only
os.environ.setdefault("HIPPARCHUS_OFFLINE", "1")

import numpy as np
from reproject import reproject_interp

ROOT = Path(__file__).resolve().parents[2]
# Make the backend package importable when this file is run as a script.
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import cutouts, pipeline  # noqa: E402

TARGET = {"id": "rw_aur", "name": "RW Aurigae", "ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}
# Three stated ranges in micrometres (blue = shortest). They split the 0.74-1.12 um of detector D1 into three bands of about 0.13 um each.
RANGES = [("blue", 0.74, 0.87), ("green", 0.87, 1.00), ("red", 1.00, 1.13)]
STRETCH_Q = 2.0          # asinh softening, in units of the largest channel noise
THRESHOLD_SIGMA = 2.0    # pixels below this many channel-noise units above the sky are shown black
OUT_FIG = ROOT / "report" / "figures" / "false_colour_rw_aur.png"
OUT_DOCS = ROOT / "docs" / "img" / "false_colour_rw_aur.png"
OUT_JSON = ROOT / "submission" / "evidence" / "false_colour.json"


def assign(epochs, ranges=RANGES):
    """{channel: [epoch]} for the usable epochs; a wavelength belongs to the range with lo <= w < hi, so no epoch is in two ranges."""
    out = {name: [] for name, _, _ in ranges}
    for ep in epochs:
        if not ep.usable:
            continue
        for name, lo, hi in ranges:
            if lo <= ep.wavelength_um < hi:
                out[name].append(ep)
                break
    return out


def stack(epochs, ref):
    """Inverse-variance weighted mean of the epochs on the pixel grid of `ref`, with the number of epochs that contributed to each pixel."""
    num = np.zeros(ref.image.shape)
    den = np.zeros(ref.image.shape)
    for ep in epochs:
        img, _ = reproject_interp((np.where(ep.bad, np.nan, ep.image), ep.wcs), ref.wcs, shape_out=ref.image.shape, order="bilinear")
        var, _ = reproject_interp((np.where(ep.bad, np.nan, ep.variance), ep.wcs), ref.wcs, shape_out=ref.image.shape, order="bilinear")
        ok = np.isfinite(img) & np.isfinite(var) & (var > 0)
        w = np.where(ok, 1.0 / np.where(ok, var, 1.0), 0.0)
        num += np.where(ok, img, 0.0) * w
        den += w
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(den > 0, num / den, np.nan)
    return mean


def to_rgb(channels, q=STRETCH_Q, threshold=THRESHOLD_SIGMA):
    """Shared asinh stretch of three float images (R, G, B order of the argument) to an 8-bit RGB array; NaN becomes black.

    Each channel's sky is its median and its noise is 1.4826 times the median absolute deviation of its own pixels; pixels below `threshold` times that noise are shown
    as black, so a channel built from few epochs does not paint speckle. The common scale is the largest 99.5th percentile above the sky, shared by the three channels."""
    arr = np.stack(channels, axis=-1).astype(float)
    sky = np.nanmedian(arr.reshape(-1, 3), axis=0)
    arr = arr - sky
    noise = 1.4826 * np.nanmedian(np.abs(arr.reshape(-1, 3) - np.nanmedian(arr.reshape(-1, 3), axis=0)), axis=0)
    noise = np.maximum(noise, 1e-12)
    arr = np.where(arr >= threshold * noise, arr, 0.0)
    top = max(float(np.nanpercentile(arr, 99.5)), 1e-12)
    soft = q * float(np.max(noise))
    y = np.arcsinh(np.clip(arr, 0, None) / soft) / np.arcsinh(top / soft)
    y = np.clip(np.nan_to_num(y, nan=0.0), 0.0, 1.0)
    return (y * 255.0 + 0.5).astype(np.uint8)


# Load the stored epochs, average each wavelength range on the grid of the first green epoch and stretch to RGB.
def build(cache_dir):
    f = lambda url, ra, dec, size: cutouts.fetch(url, ra, dec, size, cache_dir=Path(cache_dir), offline=True)  # noqa: E731
    loaded = pipeline.load_epochs(TARGET["ra"], TARGET["dec"], TARGET["detector"], fetch_cutout=f)
    epochs = sorted(loaded["epochs"], key=lambda e: e.mjd)
    groups = assign(epochs)
    if any(len(g) == 0 for g in groups.values()):
        raise SystemExit(f"a range has no usable epoch: {({k: len(v) for k, v in groups.items()})}")
    ref = groups["green"][0]
    mean = {k: stack(v, ref) for k, v in groups.items()}
    rgb = to_rgb([mean["red"], mean["green"], mean["blue"]])
    return epochs, groups, rgb


# Draw the false-colour image with its range labels and caveat, and save it as a PNG.
def figure(rgb, groups, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.2, 5.9))
    ax.imshow(rgb, origin="lower", interpolation="nearest")
    ax.set_xticks([]); ax.set_yticks([])
    lab = ", ".join(f"{n} {lo:.2f}–{hi:.2f} µm ({len(groups[n])} epochs)" for n, lo, hi in RANGES)
    ax.set_title("RW Aurigae, false colour from three wavelength ranges", fontsize=10)
    fig.text(0.5, 0.045, lab, ha="center", fontsize=7)
    fig.text(0.5, 0.015, "Stored usable epochs, 6.15″ pixels, shared asinh stretch, below 2σ shown black. Not a calibrated colour: the star varies, so each channel mixes wavelength and time.",
             ha="center", fontsize=5.6, wrap=True)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140)
    plt.close(fig)


# The evidence record: ranges, stretch settings, epochs per channel and a hash of the image.
def evidence(epochs, groups, rgb):
    return {
        "label": "display only; not a measurement",
        "target": TARGET,
        "ranges_um": [{"channel": n, "lo": lo, "hi": hi} for n, lo, hi in RANGES],
        "channel_assignment": "shortest range blue, middle green, longest red; an epoch is in the range with lo <= wavelength < hi",
        "stretch": {"kind": "asinh", "softening_in_noise_units": STRETCH_Q, "sky": "per-channel median", "noise": "1.4826 x median absolute deviation of each channel",
                    "black_below_sigma": THRESHOLD_SIGMA, "scale": "99.5th percentile above the sky, shared by the three channels"},
        "n_epochs_loaded": len(epochs), "n_usable": sum(e.usable for e in epochs),
        "channels": {n: {"n_epochs": len(g), "obs_ids": [e.obs_id for e in g], "wavelength_um": [round(float(e.wavelength_um), 4) for e in g]} for n, g in groups.items()},
        "image_shape": list(rgb.shape), "rgb_sha256": hashlib.sha256(rgb.tobytes()).hexdigest(),
        "caveat": "RW Aur is a variable star: each channel averages epochs from different dates, so colour differences mix wavelength and brightness change.",
    }


# Command line entry: build the image, save the figure and its Judge Mode copy, write the evidence.
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.environ.get("HIPPARCHUS_CACHE_DIR"), help="directory of stored cutouts (default: $HIPPARCHUS_CACHE_DIR)")
    a = ap.parse_args()
    if not a.cache:
        ap.error("give --cache or set HIPPARCHUS_CACHE_DIR")
    eps, grp, img = build(a.cache)
    figure(img, grp, OUT_FIG)
    OUT_DOCS.write_bytes(OUT_FIG.read_bytes())
    OUT_JSON.write_text(json.dumps(evidence(eps, grp, img), indent=1, sort_keys=True) + "\n")
    print({k: len(v) for k, v in grp.items()}, OUT_FIG)

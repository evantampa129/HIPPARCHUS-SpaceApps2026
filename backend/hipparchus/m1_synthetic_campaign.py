"""EXPERIMENTAL, SYNTHETIC: generator of detection-validation campaigns for M1, detector adapters and the campaign runner.

Pipeline stage: CHALLENGE (synthetic detection-validation campaigns).
Inputs : campaign settings (blocks, noise, PSF, epochs) and a seed.
Outputs: detection and truth rows per block, ready for m1_validation.

The detector under test (hipparchus.discovery.detect_sources) and a second, independently written reference detector are
called HERE; they hand m1_validation nothing but (det_id, image_id, x, y) rows, and the truth never reaches a detector.

A BLOCK is a field: one sky (a fixed catalogue of sources with S/N drawn log-uniformly) observed in several epochs with
independent noise. Blocks differ in noise level, PSF width, background level, gradient and large-scale structure, correlated
noise, hot pixels (half of them flagged) and missing epochs. Sources of one block repeat in its epochs, so their detection
outcomes are correlated: the block is the independent unit.

S/N label: matched-filter S/N of the injected source for WHITE noise of the block, F / (sigma * 2 sigma_p sqrt(pi)). With
correlated noise the effective S/N is lower than the label, and that is part of what the stress campaigns measure.

Everything is synthetic. A rate measured here is a property of this generator, not of SPHEREx data.
"""

from __future__ import annotations

import hashlib
import math

import numpy as np
from scipy import ndimage

from hipparchus import m1_validation as V

SIZE = 128
NSIGMA_GRID = (3.5, 4.5, 5.0, 6.0, 7.0, 8.0)
SNR_EDGES = (2.0, 3.0, 4.0, 5.0, 7.0, 10.0, 15.0, 30.0)
MATCH_RADIUS_PX = 2.5
EDGE_PX = 10.0

STANDARD = {"structure": 1.0, "p_miss": 0.15, "corr_max_px": 0.6, "hot_mean": 3.0, "n_src": 14, "n_epochs": 5, "p_blend": 0.12, "p_edge": 0.08}
STRESS = {"structure": 3.0, "p_miss": 0.45, "corr_max_px": 1.2, "hot_mean": 9.0, "n_src": 14, "n_epochs": 5, "p_blend": 0.25, "p_edge": 0.15}
NULL_STANDARD = {**STANDARD, "n_src": 0}
NULL_STRESS = {**STRESS, "n_src": 0}


# Draw a round Gaussian source of the given total flux on an image grid.
def _gauss_img(shape, x, y, sig, flux):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    return flux / (2 * math.pi * sig ** 2) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2))


def make_block(block_id: str, seed_seq: np.random.SeedSequence, cfg: dict) -> dict:
    """Images, truth and covariates of one block. Deterministic for (seed_seq, cfg)."""
    rng = np.random.default_rng(seed_seq)
    n = SIZE
    sigma = float(np.exp(rng.normal(0.0, 0.3)))
    fwhm = rng.uniform(2.0, 3.2)
    sig_p = fwhm / 2.3548
    bkg0 = rng.uniform(20.0, 100.0) * sigma
    grad = rng.uniform(0.0, 6.0) * sigma * cfg["structure"]
    corr = rng.uniform(0.0, cfg["corr_max_px"])
    gy = rng.uniform(-1, 1, 2)
    yy, xx = np.mgrid[0:n, 0:n]
    smooth_bkg = bkg0 + grad * (gy[0] * (xx / n - 0.5) + gy[1] * (yy / n - 0.5))
    for _ in range(int(rng.integers(0, 7))):
        s = rng.uniform(8, 25)
        smooth_bkg = smooth_bkg + rng.uniform(0.5, 4.0) * sigma * cfg["structure"] * np.exp(
            -((xx - rng.uniform(0, n)) ** 2 + (yy - rng.uniform(0, n)) ** 2) / (2 * s ** 2))
    # We draw the source catalogue of the block once: positions, S/N and blend companions.
    cat = []
    for _ in range(cfg["n_src"]):
        for _try in range(200):
            if rng.random() < cfg["p_edge"]:
                side = int(rng.integers(0, 4))
                e = rng.uniform(3, 9)
                x = e if side == 0 else n - 1 - e if side == 1 else rng.uniform(12, n - 12)
                y = e if side == 2 else n - 1 - e if side == 3 else rng.uniform(12, n - 12)
            else:
                x, y = rng.uniform(14, n - 14, 2)
            if all(math.hypot(x - c[0], y - c[1]) > 10 for c in cat):
                break
        else:
            continue
        cat.append((float(x), float(y), float(np.exp(rng.uniform(math.log(SNR_EDGES[0]), math.log(SNR_EDGES[-1]))))))
        if rng.random() < cfg["p_blend"]:
            ang, d = rng.uniform(0, 2 * math.pi), rng.uniform(2.5, 4.5)
            bx, by = x + d * math.cos(ang), y + d * math.sin(ang)
            if 14 < bx < n - 14 and 14 < by < n - 14:
                cat.append((float(bx), float(by), float(np.exp(rng.uniform(math.log(SNR_EDGES[0]), math.log(SNR_EDGES[-1]))))))
    images, truth, arrays = [], [], {}
    n_present = 0
    for ep in range(cfg["n_epochs"]):
        if rng.random() < cfg["p_miss"]:
            continue
        n_present += 1
        iid = f"{block_id}_e{ep}"
        noise = rng.normal(0.0, 1.0, (n, n))
        if corr > 0.05:
            noise = ndimage.gaussian_filter(noise, corr)
            noise /= noise.std()
        img = smooth_bkg + sigma * noise
        bad = np.zeros((n, n), bool)
        if rng.random() < 0.3:
            c0 = int(rng.integers(0, n - 20))
            bad[:, c0:c0 + int(rng.integers(5, int(0.25 * n)))] = True
        for _ in range(int(rng.poisson(cfg["hot_mean"]))):
            hx, hy = rng.integers(2, n - 2, 2)
            img[hy, hx] += sigma * rng.uniform(8, 40)
            if rng.random() < 0.5:
                bad[hy, hx] = True
        for k, (x, y, snr) in enumerate(cat):
            flux = snr * sigma * 2 * sig_p * math.sqrt(math.pi) * np.exp(rng.normal(0, 0.1))
            img += _gauss_img((n, n), x, y, sig_p, flux)
            flags = ["masked"] if bad[int(round(y)), int(round(x))] else []
            truth.append({"truth_id": f"{iid}_s{k}", "image_id": iid, "x": x, "y": y, "snr": snr, "flags": flags})
        img = np.where(bad, np.nan, img)
        arrays[iid] = (img, bad)
        images.append({"image_id": iid, "block": block_id, "area": float(n * n), "width": n, "height": n, "bkg_level": float(bkg0 / sigma),
                       "noise_sigma": sigma, "psf_fwhm_px": float(fwhm), "corr_noise_px": float(corr), "structure": float(grad / sigma),
                       "epochs_present": n_present})
    for r in images:
        r["epochs_missing_fraction"] = 1.0 - n_present / cfg["n_epochs"]
    h = hashlib.sha256()
    for iid in sorted(arrays):
        h.update(np.nan_to_num(arrays[iid][0], nan=-1.0).astype(np.float32).tobytes())
    return {"block": block_id, "images": images, "truth": truth, "arrays": arrays, "sha256": h.hexdigest()}


# Build a campaign of independent blocks, each seeded from its own child seed.
def make_campaign(name: str, seed: int, n_blocks: int, cfg: dict) -> dict:
    ss = np.random.SeedSequence([seed, 0])
    kids = ss.spawn(n_blocks)
    blocks = [make_block(f"{name}_b{i:03d}", kids[i], cfg) for i in range(n_blocks)]
    blocks = [b for b in blocks if b["images"]]
    return {"name": name, "seed": seed, "cfg": cfg, "blocks": blocks,
            "images": [r for b in blocks for r in b["images"]], "truth": [t for b in blocks for t in b["truth"]],
            "image_hashes": [b["sha256"] for b in blocks]}


# ---------------------------------------------------------------------------------------------- detectors

def detector_production(nsigma: float):
    """hipparchus.discovery.detect_sources at the given threshold (the detector under test; the production default is 5)."""
    from hipparchus import discovery as D

    # Detector callable that runs the production detection on one image.
    def run(image, bad):
        return [(d["x"], d["y"]) for d in D.detect_sources(np.nan_to_num(image, nan=0.0), bad, nsigma=nsigma)]
    return run


def detector_reference(nsigma: float, fwhm: float = 2.6):
    """Independent reference: median-filter background, Gaussian matched filter of the nominal FWHM, noise from the robust scatter
    of the filtered image, peaks above nsigma that are local maxima within 5 px and at least 5 px from the border."""
    sp = fwhm / 2.3548
    r = int(math.ceil(3 * sp))
    k1 = np.exp(-0.5 * (np.arange(-r, r + 1) / sp) ** 2)
    ker = np.outer(k1, k1)
    ker /= ker.sum()

    # Detector callable: filter, noise from robust scatter, then local maxima above the threshold.
    def run(image, bad):
        good = np.isfinite(image) & ~bad
        im = np.where(good, image, np.nanmedian(np.where(good, image, np.nan)))
        resid = im - ndimage.median_filter(im, size=21, mode="reflect")
        filt = ndimage.correlate(resid, ker, mode="reflect")
        s = 1.4826 * np.median(np.abs(filt[good] - np.median(filt[good])))
        if not s > 0:
            return []
        peak = (filt == ndimage.maximum_filter(filt, size=5)) & (filt > nsigma * s) & good
        peak[:5, :], peak[-5:, :], peak[:, :5], peak[:, -5:] = False, False, False, False
        ys, xs = np.nonzero(peak)
        return [(float(x), float(y)) for x, y in zip(xs, ys)]
    return run


DETECTORS = {"production_discovery": detector_production, "reference_matched_filter": detector_reference}


def run_detector(campaign: dict, make_detector, nsigma: float) -> list[dict]:
    """Detection table of one detector at one threshold over every image of the campaign. The detector sees the pixels and the bad
    mask only."""
    det = make_detector(nsigma)
    rows = []
    for b in campaign["blocks"]:
        for iid, (img, bad) in b["arrays"].items():
            for j, (x, y) in enumerate(det(img, bad)):
                rows.append({"det_id": f"{iid}_d{j}", "image_id": iid, "x": float(x), "y": float(y)})
    return rows


# Score a campaign's detections against its truth with the shared validation scorer.
def score(campaign: dict, detections: list[dict], *, seed: int = 0, n_boot: int = 500) -> dict:
    return V.score_campaign(campaign["images"], campaign["truth"], detections, unit_key="block", radius=MATCH_RADIUS_PX,
                            snr_edges=SNR_EDGES, covariates=("bkg_level", "epochs_missing_fraction", "corr_noise_px", "structure"),
                            n_boot=n_boot, seed=seed)


def threshold_sweep(campaign: dict, detector_name: str, grid=NSIGMA_GRID) -> list[dict]:
    """(nsigma, recall, false positives per image) for every threshold: the data the operating-point rule works from."""
    out = []
    mk = DETECTORS[detector_name]
    for ns in grid:
        det = run_detector(campaign, mk, ns)
        s = V.score_campaign(campaign["images"], campaign["truth"], det, unit_key="block", radius=MATCH_RADIUS_PX, snr_edges=SNR_EDGES,
                             n_boot=50, seed=0)
        out.append({"nsigma": ns, "recall": s["recall"]["fraction"], "precision": s["precision"].get("fraction"),
                    "fp_per_image": s["false_positives"]["per_image_mean"], "n_detections": len(det)})
    return out


def select_operating_point(sweep: list[dict], max_fp_per_image: float = 0.25) -> float | None:
    """Declared rule, applied to the DEVELOPMENT campaign only: the lowest threshold whose false positives per image do not exceed the
    limit. None if no threshold in the grid meets it (we then say so instead of choosing one)."""
    ok = [s["nsigma"] for s in sweep if s["fp_per_image"] <= max_fp_per_image]
    return min(ok) if ok else None

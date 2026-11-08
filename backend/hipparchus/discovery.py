"""EXPERIMENTAL blind discovery: find sources without a target, measure them in pairs, keep every number.

What this module does, in order:

1. detect_sources(): background, smoothing, threshold, connected components. No target is assumed.
2. measure_pair(): for a compatible pair (a, b) epoch b is put on a's grid ONCE (compare.reproject_epoch) and
   every detected source is measured with the production photometry (compare.photometry, unchanged). The
   quantities are the ones compare() computes, so a source measured here and the same source passed to
   compare() give the same significance (tests/test_discovery.py checks this).
3. source_wavelength_ok(): the pair rule of compare.compatibility() is applied at the target pixel only. A blind
   source can be anywhere in the cutout, and SPHEREx's wavelength changes across the detector, so we check the
   rule again at the source position in BOTH epochs. A source that fails is not measured.
4. cluster_sky(): detections of one place measured in many pairs are merged by spherical distance (a KD-tree on
   unit vectors, so RA wrap-around and the poles are handled), never by raw RA/Dec differences.
5. candidate_record(): one evidence record per merged place, with explicit review states.

Known limits, found by independent review and kept visible:
  * Selection bias. Sources are detected in one or both epochs of a pair and then measured in the pair. A source detected
    because noise raised it in epoch a will look dimmer in b: a faint constant source shows a negative significance (in simulation
    a source of peak 1.5 sigma per pixel has median z = -2.0 and 93% of its z below zero), and detecting in either epoch makes
    the bias symmetric only on average. The null must be pushed through the SAME detect-then-measure path and stratified by detection S/N.
  * The detector assumes stationary, roughly white noise. Without the variance map a region with 2x the noise gives false
    detections in 131 of 400 simulated images, heavy-tailed noise in most of them, and an isolated single-pixel hit of 12 sigma or more
    can survive smoothing. detect_sources(variance=...) normalises by the variance map and every detection records its
    sharpness and the number of other detections within 6 px; a human decides what to do with a sharp or crowded one.
  * There is no deblending: one detection per connected component. A faint star next to a bright one is not recovered, and a
    neighbour inside the aperture or annulus is only counted, not removed.
  * "Independent" pairs share no exposure; they still share the position, the detector region and the neighbours.

What it does not do: it does not calibrate the significance. The "significance" is the production nominal
statistic (flux difference over its formal error). Whether that statistic behaves as a unit Gaussian on real
data is what hipparchus.falsealarm measures from negative controls. Nothing here is a detection probability
and no state means a confirmed discovery (there is no such state on purpose).

Stage: Observe, Verify.
Inputs: compatible epoch pairs of one field.
Outputs: detected sources, pair measurements, clustered sky detections.
"""

from __future__ import annotations

import hashlib
import math

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from hipparchus.compare import (
    APERTURE_PX,
    DETECTION_SIGMA,
    MAX_DLAMBDA_FRACTION,
    SKY_OUTER,
    compatibility,
    photometry,
    reproject_epoch,
)

PROCESSING_VERSION = "discovery-0.1-experimental"
EDGE_PX = APERTURE_PX + SKY_OUTER          # the sky annulus must fit inside the cutout, as for production photometry
STATES = ("NEW", "QUALITY_CHECKED", "NEEDS_REVIEW", "REJECTED", "FOLLOW_UP_REQUIRED")  # no confirmed-discovery state


# ----------------------------------------------------------------------------------------- detection

def _robust_sigma(values: np.ndarray) -> float:
    v = values[np.isfinite(values)]
    # We scale the MAD by 1.4826 so it equals the standard deviation for Gaussian noise, yet ignores bright sources.
    return float(1.4826 * np.median(np.abs(v - np.median(v)))) if v.size else float("nan")


def background_residual(image: np.ndarray, bad: np.ndarray, size: int = 21) -> np.ndarray:
    """image minus a running median (flagged pixels are filled with the global median first)."""
    good = np.isfinite(image) & ~bad
    # We fill flagged pixels with the global median first so they do not bias the running median around them.
    fill = np.where(good, image, np.median(image[good]) if good.any() else 0.0)
    return fill - ndimage.median_filter(fill, size=size, mode="reflect")


def detect_sources(image, bad, *, nsigma: float = 5.0, smooth_sigma: float = 1.0, min_pixels: int = 3,
                   edge: int = EDGE_PX, bkg_size: int = 21, variance=None) -> list[dict]:
    """Sources above nsigma in the smoothed, background-subtracted image, as connected components (8-connected).

    The noise of the smoothed image is its robust scatter (1.4826 MAD), so real sources do not inflate it. If a
    variance map is given the residual is divided by its square root first, so a region that is noisier than the rest
    does not produce detections (the default, without it, assumes the noise is the same everywhere).
    The position is the intensity-weighted centroid of the 3 x 3 pixels around the smoothed peak. A source whose
    centroid is closer than `edge` pixels to the border is dropped (production photometry could not measure it).
    Each detection records "sharpness" (the brightest pixel over the sum of its 3 x 3 neighbourhood: a point source
    with this PSF is well below 1, a single-pixel hit is near 1) and "n_neighbours_6px" (other detections within 6 px).
    Nothing is rejected on those two numbers here; a threshold would be a new, uncalibrated choice.
    """
    resid = background_residual(image, bad, bkg_size)
    good = np.isfinite(image) & ~bad
    if variance is not None:
        var = np.asarray(variance, float)
        good = good & np.isfinite(var) & (var > 0)
        resid = np.where(good, resid / np.sqrt(np.where(good, var, 1.0)), 0.0)
    # We measure the noise on the smoothed image itself, because smoothing correlates and lowers the pixel scatter.
    smooth = ndimage.gaussian_filter(np.where(good, resid, 0.0), smooth_sigma)
    sigma = _robust_sigma(smooth[good])
    if not np.isfinite(sigma) or sigma <= 0:
        return []
    # We use 8-connectivity so a diagonal chain of pixels counts as one source, not several.
    labels, n = ndimage.label((smooth > nsigma * sigma) & good, structure=np.ones((3, 3)))
    out, ny, nx = [], *image.shape
    for lab, sl in enumerate(ndimage.find_objects(labels), start=1):
        mask = labels[sl] == lab
        if mask.sum() < min_pixels:
            continue
        sub = np.where(mask, smooth[sl], -np.inf)
        py, px = np.unravel_index(np.argmax(sub), sub.shape)
        py, px = py + sl[0].start, px + sl[1].start
        y0, y1, x0, x1 = max(py - 1, 0), min(py + 2, ny), max(px - 1, 0), min(px + 2, nx)
        w = np.clip(resid[y0:y1, x0:x1], 0, None) * good[y0:y1, x0:x1]
        if w.sum() <= 0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        cx, cy = float((w * xx).sum() / w.sum()), float((w * yy).sum() / w.sum())
        if not (edge <= cx <= nx - 1 - edge and edge <= cy <= ny - 1 - edge):
            continue
        out.append({"x": cx, "y": cy, "peak_snr": float(smooth[py, px] / sigma), "n_pix": int(mask.sum()), "sharpness": float(w.max() / w.sum())})
    for s_ in out:
        s_["n_neighbours_6px"] = sum(1 for o in out if o is not s_ and np.hypot(o["x"] - s_["x"], o["y"] - s_["y"]) <= 6.0)
    return sorted(out, key=lambda t: -t["peak_snr"])


def detect_peaks_reference(image, bad, *, nsigma: float = 5.0, smooth_sigma: float = 1.0, edge: int = EDGE_PX,
                           bkg_size: int = 21) -> list[dict]:
    """A deliberately simple second method (local maxima of the same smoothed image) to compare detect_sources with."""
    resid = background_residual(image, bad, bkg_size)
    good = np.isfinite(image) & ~bad
    smooth = ndimage.gaussian_filter(np.where(good, resid, 0.0), smooth_sigma)
    sigma = _robust_sigma(smooth[good])
    peaks = (smooth == ndimage.maximum_filter(smooth, size=3)) & (smooth > nsigma * sigma) & good
    ny, nx = image.shape
    return [{"x": float(x), "y": float(y), "peak_snr": float(smooth[y, x] / sigma)}
            for y, x in zip(*np.nonzero(peaks)) if edge <= x <= nx - 1 - edge and edge <= y <= ny - 1 - edge]


def match_detections(a: list[dict], b: list[dict], radius_px: float = 1.5) -> tuple[int, int, int]:
    """(matched, only in a, only in b) by nearest neighbour inside radius_px, each detection used once."""
    if not a or not b:
        return 0, len(a), len(b)
    tree = cKDTree([[s["x"], s["y"]] for s in b])
    used, matched = set(), 0
    for s in a:
        d, j = tree.query([s["x"], s["y"]])
        if d <= radius_px and j not in used:
            used.add(j)
            matched += 1
    return matched, len(a) - matched, len(b) - matched


# ----------------------------------------------------------------------------------------- measurement

class WavelengthMap:
    """The wavelength at any pixel of one cutout. Opens the file once and keeps it until close()."""

    # Opens a FITS file and remembers which wavelength source to use.
    def __init__(self, path: str, source: str | None = None):
        from astropy.io import fits

        from hipparchus import quality
        self._h, self._quality, self._source = fits.open(path, memmap=True), quality, source or quality.DEFAULT_WAVELENGTH_SOURCE

    # Wavelength and its width at a pixel.
    def at(self, x: float, y: float) -> tuple[float, float]:
        lam, dlam, _, _ = self._quality.wavelength_at(self._h, x, y, self._source)
        return float(lam), float(dlam)

    # Closes the FITS file.
    def close(self) -> None:
        self._h.close()


def source_wavelength_ok(lam_a: float, dlam_a: float, lam_b: float, dlam_b: float) -> bool:
    """compare.compatibility()'s wavelength rule, evaluated at a source position in both epochs."""
    return bool(np.isfinite([lam_a, lam_b, dlam_a, dlam_b]).all()
                and abs(lam_a - lam_b) <= MAX_DLAMBDA_FRACTION * min(dlam_a, dlam_b))


def measure_pair(a, b, sources: list[dict], wl_a: WavelengthMap | None = None, wl_b: WavelengthMap | None = None) -> list[dict]:
    """Measure every source (pixel positions on a's grid) in the pair (a, b) with the production photometry.

    One reprojection per pair serves all sources. For each source the result is the row compare() would give
    (flux in a and in b with their formal errors, difference, significance) plus the wavelength check at the
    source, and the reason when no measurement could be made.
    """
    verdict = compatibility(a, b)
    if not verdict.comparable:
        return []
    b_img, footprint, b_var, b_bad = reproject_epoch(b, a)
    bad = a.bad | (b_bad > 0) | (footprint == 0) | ~np.isfinite(b_img)
    rows = []
    for s in sources:
        row = {"x": s["x"], "y": s["y"], "pair_kind": verdict.kind, "obs_a": a.obs_id, "obs_b": b.obs_id,
               "mjd_a": a.mjd, "mjd_b": b.mjd, "reason": None}
        sky = a.wcs.pixel_to_world_values(s["x"], s["y"])
        row["ra"], row["dec"] = float(sky[0]), float(sky[1])
        bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*sky))
        nyb, nxb = b.image.shape
        if not (0.0 <= bx <= nxb - 1 and 0.0 <= by <= nyb - 1):
            row["reason"] = "outside_b_footprint"      # checked before the wavelength, which is undefined off the cutout
            rows.append(row)
            continue
        if wl_a is not None and wl_b is not None:
            la, da = wl_a.at(s["x"], s["y"])
            lb, db = wl_b.at(bx, by)
            row.update(lambda_a_um=la, lambda_b_um=lb, dlambda_a_um=da, dlambda_b_um=db)
            if not source_wavelength_ok(la, da, lb, db):
                row["reason"] = "wavelength_mismatch_at_source"
                rows.append(row)
                continue
        pa = photometry(a.image, a.variance, a.bad, s["x"], s["y"])
        pb = photometry(b_img, b_var, bad, s["x"], s["y"])
        if not (np.isfinite(pa["flux"]) and np.isfinite(pb["flux"])):
            row["reason"] = "aperture_invalid"
            rows.append(row)
            continue
        d, err = pb["flux"] - pa["flux"], float(np.hypot(pa["flux_err"], pb["flux_err"]))
        row.update(flux_a=pa["flux"], flux_b=pb["flux"], err_a=pa["flux_err"], err_b=pb["flux_err"], delta_flux=d,
                   delta_flux_err=err, significance=d / err if err > 0 else float("nan"))
        rows.append(row)
    return rows


# ----------------------------------------------------------------------------------------- clustering

# Unit vector on the sky for a position in degrees.
def _unit(ra_deg, dec_deg) -> np.ndarray:
    ra, dec = np.radians(ra_deg), np.radians(dec_deg)
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], axis=-1)


def cluster_sky(ra, dec, tol_arcsec: float) -> np.ndarray:
    """Cluster label per position: positions closer than tol_arcsec (great-circle) are linked, transitively.

    Chord length on the unit sphere is monotonic in angle, so a KD-tree on unit vectors is exact. Linking is by
    union-find over the pairs the tree returns, so no all-pairs loop is needed.
    """
    ra, dec = np.atleast_1d(ra), np.atleast_1d(dec)
    n = len(ra)
    parent = list(range(n))

    # Union-find lookup with path compression.
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    if n > 1:
        chord = 2.0 * math.sin(math.radians(tol_arcsec / 3600.0) / 2.0)
        for i, j in cKDTree(_unit(ra, dec)).query_pairs(chord):
            parent[find(i)] = find(j)
    roots = {r: k for k, r in enumerate(sorted({find(i) for i in range(n)}))}
    return np.array([roots[find(i)] for i in range(n)], dtype=int)


def cluster_sky_bruteforce(ra, dec, tol_arcsec: float) -> np.ndarray:
    """The same linking by checking every pair (reference for the tests)."""
    u = _unit(np.atleast_1d(ra), np.atleast_1d(dec))
    n = len(u)
    parent = list(range(n))

    # Union-find lookup with path compression.
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            ang = math.degrees(math.acos(max(-1.0, min(1.0, float(u[i] @ u[j]))))) * 3600.0
            if ang <= tol_arcsec:
                parent[find(i)] = find(j)
    roots = {r: k for k, r in enumerate(sorted({find(i) for i in range(n)}))}
    return np.array([roots[find(i)] for i in range(n)], dtype=int)


# ----------------------------------------------------------------------------------------- records

def independent_pairs(rows: list[dict]) -> int:
    """A greedy count of measurements that share no exposure, strongest first: a LOWER BOUND on the largest such set.

    "Independent" here means noise-independent only: the measurements still share the sky position, the detection, the
    neighbours and the detector region.
    """
    used, n = set(), 0
    for r in sorted(rows, key=lambda r: -abs(r["significance"])):
        if r["obs_a"] not in used and r["obs_b"] not in used:
            used |= {r["obs_a"], r["obs_b"]}
            n += 1
    return n


# Stable candidate id from the processing version, the field and the rounded position.
def candidate_id(ra: float, dec: float, field_id: str) -> str:
    key = f"{PROCESSING_VERSION}|{field_id}|{ra:.4f}|{dec:+.4f}"
    return "hc-" + hashlib.sha1(key.encode()).hexdigest()[:12]


def _mean_position(ra_deg, dec_deg) -> tuple[float, float]:
    """The mean direction on the sphere (a plain mean of RA is wrong across RA = 0)."""
    u = _unit(np.asarray(ra_deg, float), np.asarray(dec_deg, float)).mean(axis=0)
    return float(math.degrees(math.atan2(u[1], u[0])) % 360.0), float(math.degrees(math.asin(np.clip(u[2] / np.linalg.norm(u), -1, 1))))


def candidate_record(rows: list[dict], field_id: str, *, threshold: float = DETECTION_SIGMA, n_tests: int,
                     checks: dict | None = None) -> dict:
    """The evidence record of one merged place. State is NEW; promotion is a separate, human step.

    rows: the measurements of this place that produced a significance (reason is None).
    threshold may not be below DETECTION_SIGMA: a lower one would count weak rows as flagged (and as the second
    "independent" measurement). The position is the mean direction on the sphere; the identifier comes from the position of
    the strongest measurement, so it does not move when a weaker row is added.
    """
    if threshold < DETECTION_SIGMA:
        raise ValueError(f"threshold {threshold} is below the detection threshold {DETECTION_SIGMA}")
    sig = np.array([r["significance"] for r in rows], float)
    if not rows or not np.isfinite(sig).any():
        raise ValueError("a record needs at least one measurement with a finite significance")
    flagged = [r for r in rows if np.isfinite(r["significance"]) and abs(r["significance"]) >= threshold]
    ra, dec = _mean_position([r["ra"] for r in rows], [r["dec"] for r in rows])
    best = max((r for r in rows if np.isfinite(r["significance"])), key=lambda r: abs(r["significance"]))
    return {
        "candidate_id": candidate_id(best["ra"], best["dec"], field_id), "state": "NEW", "field": field_id,
        "ra": ra, "dec": dec, "processing_version": PROCESSING_VERSION,
        "statistic": {"name": "nominal significance (flux difference over its formal error), uncalibrated",
                      "max_abs": float(np.nanmax(np.abs(sig))), "n_measurements": len(rows), "n_flagged": len(flagged),
                      "n_independent_flagged": independent_pairs(flagged) if flagged else 0, "threshold": threshold,
                      "sign_consistent": bool(flagged) and (all(r["significance"] > 0 for r in flagged) or all(r["significance"] < 0 for r in flagged))},
        "n_tests_in_run": n_tests,
        "measurements": rows, "negative_controls": checks or {},
        "limitations": ["The significance is the production nominal statistic; its null distribution has not been calibrated here.",
                        "Detection and measurement share the data: selection biases a faint source's significance (see the module text).",
                        "Measurements that share an exposure are not independent.",
                        "This record is a candidate for human review, not a detection or a discovery."]}


# ----------------------------------------------------------------------------------------- catalogue

def crossmatch_gaia(ra: float, dec: float, gaia: dict, *, epoch: float = 2026.0, match_arcsec: float = 10.0,
                    isolation_arcsec: float = 43.0) -> dict:
    """Match a position to a Gaia cone answer (catalogs.gaia_cone) at the given epoch. A failed query is not a non-match.

    status: "complete" if the query answered ("ok", even with no rows), "failed" if not.
    association: "matched" (one source within match_arcsec, no comparable rival), "ambiguous" (two or more within
    match_arcsec whose G differ by less than 1 mag), "none_in_answer" (the query answered and nothing is that close),
    "unknown" (the query failed). Gaia positions are moved from 2016.0 to `epoch` with their proper motion, and the
    angular distance is on the sphere. The answer must cover the position (the cone is the caller's business).
    """
    from hipparchus import catalogs
    if gaia.get("status") != "ok":
        return {"status": "failed", "association": "unknown", "errors": gaia.get("errors", [])}
    cand = []
    for r in gaia["rows"]:
        if r["ra"] is None or r["dec"] is None:
            continue
        pr, pd = catalogs.propagate(r["ra"], r["dec"], r["pmra"], r["pmdec"], catalogs.GAIA_EPOCH, epoch)
        cand.append((catalogs.sep_arcsec(ra, dec, pr, pd), r))
    cand.sort(key=lambda t: t[0])
    near = [t for t in cand if t[0] <= match_arcsec]
    out = {"status": "complete", "n_rows_in_answer": len(gaia["rows"]), "server": gaia.get("server"), "answer_sha256": gaia.get("sha256"),
           "epoch": epoch, "match_arcsec": match_arcsec}
    if not near:
        return {**out, "association": "none_in_answer", "nearest_arcsec": round(cand[0][0], 2) if cand else None}
    d0, best = near[0]
    rivals = [r for _, r in near[1:] if r["g"] is None or best["g"] is None or abs(r["g"] - best["g"]) < 1.0]
    return {**out, "association": "ambiguous" if rivals else "matched", "gaia_source_id": best["source_id"], "g": best["g"],
            "separation_arcsec": round(d0, 2), "n_within_match_radius": len(near),
            "isolated": not any(d < isolation_arcsec and r is not best and r["g"] is not None and best["g"] is not None and r["g"] < best["g"] + 2.5
                                for d, r in cand)}

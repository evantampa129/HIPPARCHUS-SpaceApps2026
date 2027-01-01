"""Investigate the two candidates of the first blind-discovery run (development field, read-only on all inputs).

Candidate 1 (hc-6f2e8ca680bf): four flagged pairs share ONE exposure, 2026W38_1A_0673_1. We look at what that
exposure shows at the position: the pixels, variance and decoded flags, how far the flagged pixels are from
the aperture, the shape of the excess, the flux at the same position in every other exposure, and whether
that exposure is unusual in how many flagged pixels and single-exposure detections it has.

Candidate 2 (hc-8df9b490a668): seven flagged pairs are all negative by 5 to 7.5 %. If the cause is a
per-exposure flux-scale offset, other stars measured in the same exposure pairs show the same offset. We
test that with reference stars chosen by rules fixed here, BEFORE looking at the result:

  Reference stars   Gaia DR3 stars of the field cone with G <= REF_G_MAX, proper motion below REF_PM_MAX_MASYR,
                    no other Gaia source with G < G_star + 2.5 within 7 pixels, farther than EXCLUDE_ARCSEC from
                    the candidate (the candidate is never used to estimate its own correction).
  Valid measurement of a reference in a pair   the production photometry gives a finite flux (no flagged pixel in the
                    aperture, so no saturation or non-linearity flag), S/N of the epoch-a flux at least REF_SNR_MIN, and
                    the wavelength rule holds at the star in BOTH epochs.
  Common-mode offset of a pair   the median of the fractional differences (flux_b - flux_a) / flux_a of its valid reference
                    stars, only if there are at least MIN_REFS of them.
  Held-out check    the reference stars of each pair are split into two halves by a fixed rule (alternate by index of
                    the star sorted by Gaia id); the offset from one half is applied to the other half. We report the
                    scatter of the held-out half before and after the correction, and the same by leave-one-star-out.
  Corrected candidate   fractional difference of the candidate minus the pair's common-mode offset, divided by the
                    robust scatter of the held-out residuals (empirical), reported next to the nominal z.

Nothing here changes production photometry. A common-mode correction is an experiment on a development field.

Output: submission/benchmark/candidate_investigation.json.
"""

from __future__ import annotations

import json
import time
import warnings
from pathlib import Path

import numpy as np
from astropy.io import fits
from hipparchus import catalogs, quality
from hipparchus import discovery as D
from hipparchus.cache_io import atomic_write
from hipparchus.compare import photometry

# Inputs and output of the investigation, all inside the repository.
ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = ROOT / "submission" / "benchmark" / "discovery_candidates.json"
MANIFEST = ROOT / "submission" / "benchmark" / "discovery_field_manifest.json"
GAIA = ROOT / "data" / "cache" / "discovery_field" / "gaia.json"
OUT = ROOT / "submission" / "benchmark" / "candidate_investigation.json"
# Reference-star rules, fixed before looking at the result.
REF_G_MAX, REF_PM_MAX_MASYR, REF_SNR_MIN, MIN_REFS, EXCLUDE_ARCSEC = 17.0, 50.0, 20.0, 3, 9.0
# The two candidate ids under investigation.
CAND1, CAND2 = "hc-6f2e8ca680bf", "hc-8df9b490a668"
# Flag planes of the pipeline that are reported for the stamps.
FLAG_WORDS = ("TRANSIENT", "HALO", "OUTLIER", "SOURCE", "GHOST", "OVERFLOW", "NONLINEAR", "PERSIST", "HOT", "COLD")


def clean(o):
    """Non-finite numbers are written as null (and the file says so): JSON has no NaN."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)) and not np.isfinite(o):
        return None
    if isinstance(o, np.generic):
        return o.item()
    return o


# Robust spread of the finite values: 1.4826 times the median absolute deviation.
def robust_sd(v) -> float:
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    return float(1.4826 * np.median(np.abs(v - np.median(v)))) if v.size else float("nan")


def flag_descriptions(header) -> dict:
    """The pipeline's own description of each plane, from the MSKD cards of the FLAGS header."""
    names = {k[4:]: str(header[k]).strip() for k in header if k.startswith("MSKN")}
    return {name: str(header.get("MSKD" + n, "")) for n, name in names.items()}


def stamp_info(path: str, ep, ra: float, dec: float, half: int = 4) -> dict:
    """Pixels around a sky position: image, variance, decoded flags, and the geometry of the flagged ones."""
    with fits.open(path) as h:
        flags = h["FLAGS"].data.astype(np.int64)
        image = h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float)
        var = h["VARIANCE"].data.astype(float)
        planes = quality._plane_masks(h["FLAGS"].header)
        desc = flag_descriptions(h["FLAGS"].header)
    x, y = (float(v) for v in ep.wcs.world_to_pixel_values(ra, dec))
    xi, yi = int(round(x)), int(round(y))
    ny, nx = image.shape
    sl = (slice(max(yi - half, 0), min(yi + half + 1, ny)), slice(max(xi - half, 0), min(xi + half + 1, nx)))
    yy, xx = np.mgrid[sl]
    r = np.hypot(xx - x, yy - y)
    by_plane = {}
    for name in FLAG_WORDS:
        if name in planes:
            m = (flags[sl] & planes[name]) != 0
            if m.any():
                by_plane[name] = {"n_pixels": int(m.sum()), "distance_to_position_px": sorted(round(float(d), 2) for d in r[m])[:6],
                                  "in_aperture_r2": int((m & (r <= 2.0)).sum()), "in_sky_annulus_4_7": int((m & (r >= 4.0) & (r <= 7.0)).sum()),
                                  "description": desc.get(name)}
    sub, subv = image[sl], var[sl]
    bg = float(np.median(image[(np.hypot(*(np.mgrid[0:ny, 0:nx][::-1] - np.array([[[y]], [[x]]]))) >= 4) & (np.hypot(*(np.mgrid[0:ny, 0:nx][::-1] - np.array([[[y]], [[x]]]))) <= 7)]))
    pos = np.clip(sub - bg, 0, None)
    w = pos * (r <= 3.0)
    if w.sum() > 0:
        cx, cy = float((w * xx).sum() / w.sum()), float((w * yy).sum() / w.sum())
        m2 = float((w * ((xx - cx) ** 2 + (yy - cy) ** 2)).sum() / w.sum())
        frac1 = float(pos[r <= 1.0].sum() / max(pos[r <= 3.0].sum(), 1e-30))
    else:
        cx = cy = m2 = frac1 = float("nan")
    return {"pixel": [round(x, 2), round(y, 2)], "cutout_shape": [ny, nx], "background_annulus_median": bg,
            "peak_above_background": float(np.max(sub - bg)), "centroid_offset_px": [round(cx - x, 2), round(cy - y, 2)],
            "second_moment_px2": m2, "flux_fraction_within_1px_of_3px": frac1,
            "variance_at_peak": float(subv.flat[int(np.argmax(sub))]), "flags_in_9x9": by_plane,
            "stamp_image": [[round(float(v), 3) for v in row] for row in (sub - bg)[: 2 * half + 1]],
            "stamp_flags_nonzero": [[int(v != 0) for v in row] for row in flags[sl][: 2 * half + 1]]}


# Study the shared exposure of candidate 1: its pixels, flags, the flux at the position in other exposures and how unusual the exposure is.
def candidate1(c, epochs, files, wl, detections) -> dict:
    ra, dec = c["ra"], c["dec"]
    b_id = "2026W38_1A_0673_1"
    stamps = {o: stamp_info(files[o], epochs[o], ra, dec) for o in sorted({r["obs_a"] for r in c["measurements"]} | {b_id})}
    # the flux at this position in every exposure that covers it, whatever its wavelength (descriptive; the pair rule is not applied)
    curve = []
    for o, ep in sorted(epochs.items(), key=lambda t: t[1].mjd):
        if not ep.usable:
            continue
        x, y = (float(v) for v in ep.wcs.world_to_pixel_values(ra, dec))
        ny, nx = ep.image.shape
        if not (D.EDGE_PX <= x <= nx - 1 - D.EDGE_PX and D.EDGE_PX <= y <= ny - 1 - D.EDGE_PX):
            continue
        ph = photometry(ep.image, ep.variance, ep.bad, x, y)
        lam, _ = wl[o].at(x, y)
        curve.append({"obs_id": o, "mjd": round(ep.mjd, 3), "lambda_um": round(lam, 4), "flux": None if not np.isfinite(ph["flux"]) else ph["flux"],
                      "flux_err": None if not np.isfinite(ph["flux_err"]) else ph["flux_err"], "reason": None if np.isfinite(ph["flux"]) else "aperture_invalid"})
    near = [r for r in curve if abs(r["mjd"] - epochs[b_id].mjd) <= 3.0]
    # is exposure b unusual? counts of the pipeline's transient-type flags over the whole cutout, and of detections with no counterpart elsewhere
    flag_counts = {}
    for o, ep in epochs.items():
        if not ep.usable:
            continue
        with fits.open(files[o]) as h:
            fl = h["FLAGS"].data.astype(np.int64)
            pl = quality._plane_masks(h["FLAGS"].header)
        flag_counts[o] = {n: int(np.count_nonzero(fl & pl[n])) for n in ("TRANSIENT", "HALO", "OUTLIER") if n in pl}
    def rank(name):
        vals = sorted(v[name] for v in flag_counts.values())
        return {"exposure_b": flag_counts[b_id][name], "median_over_exposures": float(np.median(vals)), "max": vals[-1],
                "fraction_of_exposures_with_fewer": float(np.mean([v < flag_counts[b_id][name] for v in vals]))}
    pos_sky = {o: [(*ep.wcs.pixel_to_world_values(s["x"], s["y"]),) for s in detections[o]] for o, ep in epochs.items() if o in detections}
    single = {}
    for o, srcs in pos_sky.items():
        n_single = 0
        for ra_s, dec_s in srcs:
            seen = False
            for o2, ep2 in epochs.items():
                if o2 == o or o2 not in detections:
                    continue
                x2, y2 = (float(v) for v in ep2.wcs.world_to_pixel_values(ra_s, dec_s))
                if any(np.hypot(x2 - s2["x"], y2 - s2["y"]) <= 1.5 for s2 in detections[o2]):
                    seen = True
                    break
            n_single += (not seen)
        single[o] = n_single
    sv = sorted(single.values())
    b = stamps[b_id]
    return {"candidate_id": CAND1, "position": [ra, dec], "exposure_b": b_id, "exposure_b_mjd": epochs[b_id].mjd, "release_b": "QR3",
            "stamps": stamps, "flux_at_position_in_all_exposures": curve, "exposures_within_3_days_of_b": near,
            "flag_counts_over_whole_cutout": {"TRANSIENT": rank("TRANSIENT"), "HALO": rank("HALO"), "OUTLIER": rank("OUTLIER")},
            "single_exposure_detections": {"exposure_b": single[b_id], "median_over_exposures": float(np.median(sv)), "max": sv[-1],
                                           "fraction_of_exposures_with_fewer": float(np.mean([v < single[b_id] for v in sv]))},
            "flag_semantics_from_the_fits_header": {k: v for k, v in flag_descriptions(fits.getheader(files[b_id], "FLAGS")).items() if k in FLAG_WORDS},
            "reading": ("TRANSIENT is described by the file as 'Transient detected during SUR' (sample-up-the-ramp, inside this exposure) and HALO as "
                        "'Pixel part of a transient halo'. Neither is a classification of an astrophysical transient. They show that the pipeline saw a "
                        "within-exposure event near this position in exposure b only. SOURCE means 'Pixel mapped to a known source' and is present in "
                        "every exposure at this position."),
            "peak_vs_background_b": b["peak_above_background"]}


# Test whether the negative offsets of candidate 2 are a common-mode flux-scale offset seen in the reference stars.
def candidate2(c, epochs, files, wl, gaia) -> dict:
    ra_c, dec_c = c["ra"], c["dec"]
    rows = gaia["rows"]
    refs = []
    for r in rows:
        if r["g"] is None or r["g"] > REF_G_MAX or r["ra"] is None:
            continue
        if r["pmra"] is not None and r["pmdec"] is not None and np.hypot(r["pmra"], r["pmdec"]) > REF_PM_MAX_MASYR:
            continue
        pr, pd = catalogs.propagate(r["ra"], r["dec"], r["pmra"], r["pmdec"], catalogs.GAIA_EPOCH, 2026.0)
        if catalogs.sep_arcsec(ra_c, dec_c, pr, pd) < EXCLUDE_ARCSEC:
            continue
        iso = not any(o is not r and o["g"] is not None and o["ra"] is not None and o["g"] < r["g"] + 2.5
                      and catalogs.sep_arcsec(r["ra"], r["dec"], o["ra"], o["dec"]) < 43.0 for o in rows)
        if iso:
            refs.append({"id": r["source_id"], "ra": pr, "dec": pd, "g": r["g"]})
    refs.sort(key=lambda s: s["id"])
    pairs = [(r["obs_a"], r["obs_b"]) for r in c["measurements"]]
    cand_rows = {(r["obs_a"], r["obs_b"]): r for r in c["measurements"]}
    per_pair, all_ref_frac = [], []
    for a_id, b_id in pairs:
        a, b = epochs[a_id], epochs[b_id]
        ny, nx = a.image.shape
        srcs, keep = [], []
        for s in refs:
            x, y = (float(v) for v in a.wcs.world_to_pixel_values(s["ra"], s["dec"]))
            if D.EDGE_PX <= x <= nx - 1 - D.EDGE_PX and D.EDGE_PX <= y <= ny - 1 - D.EDGE_PX:
                srcs.append({"x": x, "y": y})
                keep.append(s)
        meas = D.measure_pair(a, b, srcs, wl[a_id], wl[b_id])
        valid = []
        for s, m in zip(keep, meas):
            if m["reason"] is None and m["flux_a"] > 0 and m["flux_a"] / m["err_a"] >= REF_SNR_MIN:
                valid.append({"id": s["id"], "g": s["g"], "frac": (m["flux_b"] - m["flux_a"]) / m["flux_a"], "snr_a": m["flux_a"] / m["err_a"], "z": m["significance"]})
        cm = cand_rows[(a_id, b_id)]
        cand_frac = (cm["flux_b"] - cm["flux_a"]) / cm["flux_a"]
        entry = {"a": a_id, "b": b_id, "candidate_frac": cand_frac, "candidate_z": cm["significance"], "n_reference_in_field": len(keep),
                 "n_reference_valid": len(valid), "reference_ids": [v["id"] for v in valid], "reference_frac": [round(v["frac"], 5) for v in valid]}
        if len(valid) >= MIN_REFS:
            fr = np.array([v["frac"] for v in valid])
            entry["common_mode_offset"] = float(np.median(fr))
            half_a, half_b = fr[::2], fr[1::2]
            if len(half_a) >= 1 and len(half_b) >= 1:
                entry["heldout"] = {"offset_from_half_a_applied_to_half_b": float(np.median(half_a)), "half_b_values": [round(float(v), 5) for v in half_b],
                                    "residual_b_before": [round(float(v), 5) for v in half_b], "residual_b_after": [round(float(v - np.median(half_a)), 5) for v in half_b]}
            if len(valid) >= 4:
                loo = [float(fr[i] - np.median(np.delete(fr, i))) for i in range(len(fr))]
                entry["leave_one_out_residuals"] = [round(v, 5) for v in loo]
        per_pair.append(entry)
    used = [p for p in per_pair if "common_mode_offset" in p]
    before_b = [v for p in used for v in p.get("heldout", {}).get("residual_b_before", [])]
    after_b = [v for p in used for v in p.get("heldout", {}).get("residual_b_after", [])]
    loo_all = [v for p in used for v in p.get("leave_one_out_residuals", [])]
    out = {"candidate_id": CAND2, "position": [ra_c, dec_c], "n_pairs": len(pairs), "n_reference_stars_in_cone": len(refs),
           "reference_rules": {"G_max": REF_G_MAX, "pm_max_masyr": REF_PM_MAX_MASYR, "snr_min": REF_SNR_MIN, "min_refs": MIN_REFS, "exclude_arcsec": EXCLUDE_ARCSEC},
           "pairs_with_enough_references": len(used), "per_pair": per_pair}
    if used:
        cand_f = np.array([p["candidate_frac"] for p in used])
        off = np.array([p["common_mode_offset"] for p in used])
        corrected = cand_f - off
        hold = np.array(after_b) if after_b else np.array([])
        out["summary"] = {
            "candidate_frac_median_before": float(np.median(cand_f)), "common_mode_offset_median": float(np.median(off)),
            "candidate_frac_median_after": float(np.median(corrected)),
            "corr_candidate_frac_with_common_mode_offset": float(np.corrcoef(cand_f, off)[0, 1]) if len(used) > 2 else None,
            "heldout_half_scatter_before_robust": robust_sd(before_b), "heldout_half_scatter_after_robust": robust_sd(after_b),
            "leave_one_star_out_scatter_robust": robust_sd(loo_all), "n_heldout_values": len(after_b),
            "flagged_pairs_candidate_frac_before": [round(p["candidate_frac"], 4) for p in used if abs(p["candidate_z"]) >= 5],
            "flagged_pairs_candidate_frac_after": [round(p["candidate_frac"] - p["common_mode_offset"], 4) for p in used if abs(p["candidate_z"]) >= 5],
            "flagged_pairs_offset_estimated": sum(1 for p in used if abs(p["candidate_z"]) >= 5), "flagged_pairs_total": sum(1 for r in c["measurements"] if abs(r["significance"]) >= 5)}
        s = robust_sd(hold) if len(hold) > 3 else float("nan")
        out["summary"]["corrected_z_empirical"] = [round(float(v / s), 2) for v in corrected] if np.isfinite(s) and s > 0 else None
    return out


# Load the candidates, epochs and Gaia data, run both investigations and write the JSON.
def main() -> None:
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    cands = {c["candidate_id"]: c for c in json.loads(CANDIDATES.read_text())["candidates"]}
    man = {r["obs_id"]: r for r in json.loads(MANIFEST.read_text())["exposures"] if "path" in r}
    ra0, dec0 = json.loads(MANIFEST.read_text())["ra"], json.loads(MANIFEST.read_text())["dec"]
    epochs, files, wl, detections = {}, {}, {}, {}
    for o, r in man.items():
        files[o] = str(ROOT / r["path"])
        epochs[o] = quality.load(files[o], o, ra0, dec0)
        wl[o] = D.WavelengthMap(files[o])
        if epochs[o].usable:
            detections[o] = D.detect_sources(epochs[o].image, epochs[o].bad)
    gaia = json.loads(GAIA.read_text())
    out = {"schema_version": 1, "label": "development field; descriptive investigation; no production code changed",
           "candidate_1": candidate1(cands[CAND1], epochs, files, wl, detections),
           "candidate_2": candidate2(cands[CAND2], epochs, files, wl, gaia),
           "runtime_s": time.perf_counter() - t0}
    for w in wl.values():
        w.close()
    atomic_write(OUT, (json.dumps(clean(out), indent=1, allow_nan=False, default=str) + "\n").encode())
    print("written", OUT.name, round(out["runtime_s"]), "s")


if __name__ == "__main__":
    main()

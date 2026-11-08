"""Binned co-add of the per-exposure photometry (the points of /explore/spectrum), for the on-the-fly spectrum view.

Pipeline stage: EXPLAIN (spectrum view).
Inputs : per-exposure photometry points from compare.photometry().
Outputs: binned co-added spectrum with date range and chi2_red.

Every input point is ONE exposure measured by compare.photometry(); the exposures of a detector were taken at DIFFERENT TIMES, so a co-add of a
variable star mixes epochs: the result is a summary of measurements, not a snapshot, and the caller must say so (date range included in the output).

Maths. Points are grouped by detector and by wavelength bin [k w, (k + 1) w) with w the bin width in um. In one bin, with fluxes f_i and 1-sigma
errors e_i of the points that are usable, measured, finite and have e_i > 0:
    weights w_i = 1 / e_i^2,   F = sum w_i f_i / sum w_i,   E = 1 / sqrt(sum w_i),   lambda = sum w_i lambda_i / sum w_i
    chi2_red = sum w_i (f_i - F)^2 / (n - 1)  (n >= 2; a value well above 1 means the exposures disagree more than their formal errors: variability or
    an underestimated error, which the formal error E does not contain).
Native units (MJy/sr summed over the aperture) and mJy (converted with each exposure's own pixel solid angle) are co-added separately and never mixed.
Native sums depend on the number of aperture pixels, so a bin whose exposures used different n_pix gets no native value.
"""

from __future__ import annotations

import math

MAX_POINTS = 5000
J2000_MJD = 51544.5


# Calendar date (UTC) for a modified Julian date.
def _date(mjd: float) -> str:
    import datetime
    return (datetime.datetime(1858, 11, 17) + datetime.timedelta(days=float(mjd))).strftime("%Y-%m-%d")


# True for a finite number.
def _good(v) -> bool:
    return isinstance(v, (int, float)) and math.isfinite(v)


def time_windows(points: list[dict], gap_days: float = 20.0) -> list[dict]:
    """Groups of exposures separated by gaps shorter than gap_days: [{mjd_min, mjd_max, n, date_min, date_max}]."""
    mjds = sorted(p["mjd"] for p in points if _good(p.get("mjd")))
    out: list[dict] = []
    for m in mjds:
        if out and m - out[-1]["mjd_max"] <= gap_days:
            out[-1]["mjd_max"] = m
            out[-1]["n"] += 1
        else:
            out.append({"mjd_min": m, "mjd_max": m, "n": 1})
    for w in out:
        w["date_min"], w["date_max"] = _date(w["mjd_min"]), _date(w["mjd_max"])
    return out


# Inverse-variance weighted mean of values and its error.
def _ivar(vals, errs):
    # We weight each exposure by 1/sigma^2 so noisier exposures contribute less to the mean.
    w = [1.0 / (e * e) for e in errs]
    sw = sum(w)
    mean = sum(wi * v for wi, v in zip(w, vals)) / sw
    # We report the reduced chi-square about the weighted mean so scatter beyond the stated errors stays visible.
    chi = sum(wi * (v - mean) ** 2 for wi, v in zip(w, vals)) / (len(vals) - 1) if len(vals) > 1 else None
    return mean, 1.0 / math.sqrt(sw), chi, w


def coadd(points: list[dict], bin_um: float | None = None, mjd_min: float | None = None, mjd_max: float | None = None) -> dict:
    """Per-detector, per-wavelength-bin inverse-variance co-add; see the module docstring for the maths."""
    if len(points) > MAX_POINTS:
        raise ValueError(f"too many points ({len(points)} > {MAX_POINTS})")
    if bin_um is not None and not (_good(bin_um) and bin_um > 0):
        raise ValueError("bin_um must be a positive number")
    # We reject unusable exposures first and record each reason, so nothing is dropped silently.
    excluded, kept = [], []
    for p in points:
        reason = None
        m = p.get("mjd")
        if _good(m) and ((mjd_min is not None and m < mjd_min) or (mjd_max is not None and m > mjd_max)):
            reason = "outside the time window"
        elif not p.get("usable"):
            reason = "rejected by the quality checks" + (": " + ", ".join(p.get("reasons") or []) if p.get("reasons") else "")
        elif not p.get("measured"):
            reason = "no photometry (flagged or missing pixels, or too little clean sky)"
        elif not (_good(p.get("flux")) and _good(p.get("flux_err")) and p["flux_err"] > 0 and _good(p.get("wavelength_um"))):
            reason = "flux or error missing or not positive"
        if reason is None and not (_good(p.get("flux_mjy")) and _good(p.get("flux_err_mjy")) and p["flux_err_mjy"] > 0):
            reason = "no converted flux (pixel solid angle missing)"
        if reason:
            excluded.append({"obs_id": p.get("obs_id"), "reason": reason})
        else:
            kept.append(p)
    bins, n_empty = [], 0
    for det in sorted({p["detector"] for p in kept}):
        pts = [p for p in kept if p["detector"] == det]
        # The default bin is the median channel width of the detector's exposures.
        bws = sorted(p["bandwidth_um"] for p in pts if _good(p.get("bandwidth_um")) and p["bandwidth_um"] > 0)
        w = bin_um or (bws[len(bws) // 2] if bws else 0.05)
        k_all = {}
        for p in pts:
            k_all.setdefault(math.floor(p["wavelength_um"] / w), []).append(p)
        ks = sorted(k_all)
        n_empty += (ks[-1] - ks[0] + 1 - len(ks)) if ks else 0
        for k in ks:
            g = k_all[k]
            mean_mjy, err_mjy, chi_mjy, wts = _ivar([p["flux_mjy"] for p in g], [p["flux_err_mjy"] for p in g])
            sw = sum(wts)
            lam = sum(wi * p["wavelength_um"] for wi, p in zip(wts, g)) / sw
            # We do not combine native sums when the aperture pixel counts differ, because the sums are not comparable.
            mixed = len({p.get("n_pix") for p in g}) > 1
            nat = None if mixed else _ivar([p["flux"] for p in g], [p["flux_err"] for p in g])
            mj = [p["mjd"] for p in g if _good(p.get("mjd"))]
            bins.append({
                "detector": det, "lambda_um": lam, "lambda_lo_um": k * w, "lambda_hi_um": (k + 1) * w, "n": len(g),
                "flux_mjy": mean_mjy, "flux_err_mjy": err_mjy, "chi2_red_mjy": chi_mjy,
                "flux": nat[0] if nat else None, "flux_err": nat[1] if nat else None, "chi2_red": nat[2] if nat else None,
                "native_note": "exposures used different numbers of aperture pixels: native sum not combined" if mixed else None,
                "mjd_min": min(mj) if mj else None, "mjd_max": max(mj) if mj else None,
                "date_min": _date(min(mj)) if mj else None, "date_max": _date(max(mj)) if mj else None,
                "obs_ids": [p["obs_id"] for p in g]})
    mj_all = [p["mjd"] for p in kept if _good(p.get("mjd"))]
    return {"bins": bins, "n_empty_bins": n_empty, "n_used": len(kept), "n_input": len(points), "excluded": excluded,
            "mjd_min": min(mj_all) if mj_all else None, "mjd_max": max(mj_all) if mj_all else None,
            "date_min": _date(min(mj_all)) if mj_all else None, "date_max": _date(max(mj_all)) if mj_all else None,
            "weights": "inverse variance (1 / flux_err^2)"}

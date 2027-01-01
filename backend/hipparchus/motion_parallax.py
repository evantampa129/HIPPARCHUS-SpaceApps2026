"""Proper motion of a target from its per-epoch positions, WITH the annual parallax removed first.

Pipeline stage: EXPLAIN (a measurement beside the brightness verdict; it never touches it).
Inputs : per-epoch centroid positions (ra, dec, mjd, centroid errors in pixels, pixel scale) as stored in submission/evidence/proper_motion.json,
         and a catalogue parallax with its source.
Outputs: east/north proper motion in arcsec/yr with errors, the total, the direction, and the comparison with a catalogue proper motion.

Why a new module. backend/scripts/proper_motion.py fits a straight line per axis and has NO parallax term; its output is frozen evidence. SPHEREx epochs
of one target often span only about six months, so the annual parallax of a nearby star (up to about 0.5 arcsec) is almost the same size as the motion
in that time and biases the slope (WISE 0855: 10.2 arcsec/yr without parallax, 8.2 with it). This module does not edit that script or its evidence. With a
parallax of zero it reproduces the old fit (tests/test_motion_parallax.py), so the old result stays available and labelled as "without parallax".

The parallax is FIXED from a catalogue and cited; it is not fitted (over about 180 days it cannot be separated from the motion). Its catalogue error is
far below the fit error for every target here and is reported, not propagated.

Maths. For a star at (alpha, delta) and the Earth at barycentric position (X, Y, Z) in au, the apparent offset of the star (eastward, northward) is
    d_east  = plx * (X sin(alpha) - Y cos(alpha))
    d_north = plx * (X cos(alpha) sin(delta) + Y sin(alpha) sin(delta) - Z cos(delta))
(plx in arcsec; the offset is minus the Earth's position perpendicular to the line of sight, divided by the distance). SPHEREx orbits the Earth about 7,000 km
from its centre, about 5e-5 au, which moves a star at 0.5 arcsec parallax by 25 micro-arcsec; we use the Earth's position.
"""

from __future__ import annotations

import math

import numpy as np

CLIP_SIGMA = 4.0
COMPASS16 = ["north", "north-north-east", "north-east", "east-north-east", "east", "east-south-east", "south-east", "south-south-east",
             "south", "south-south-west", "south-west", "west-south-west", "west", "west-north-west", "north-west", "north-north-west"]


def parallax_factors(mjd, ra_deg: float, dec_deg: float) -> tuple[np.ndarray, np.ndarray]:
    """(f_east, f_north): the apparent offset in arcsec per arcsec of parallax at each MJD (UTC), for a star at (ra, dec)."""
    from astropy.coordinates import get_body_barycentric
    from astropy.time import Time
    earth = get_body_barycentric("earth", Time(np.asarray(mjd, float), format="mjd", scale="utc"))
    x, y, z = (np.asarray(earth.x.to_value("au")), np.asarray(earth.y.to_value("au")), np.asarray(earth.z.to_value("au")))
    a, d = math.radians(ra_deg), math.radians(dec_deg)
    return x * math.sin(a) - y * math.cos(a), x * math.cos(a) * math.sin(d) + y * math.sin(a) * math.sin(d) - z * math.cos(d)


# Weighted least-squares line fit returning the parameters, their covariance and chi-square.
def _wls(t, y, s):
    w = 1.0 / s ** 2
    A = np.vstack([np.ones_like(t), t]).T
    cov = np.linalg.inv(A.T @ (A * w[:, None]))
    p = cov @ (A.T @ (w * y))
    return p, cov, float((w * (y - A @ p) ** 2).sum())


def _jitter(t, y, s):
    """Smallest extra error, added in quadrature, that brings the reduced chi2 of the line to 1 (0 when it is already at most 1). Same rule as the old fit."""
    dof = max(len(t) - 2, 1)
    if _wls(t, y, s)[2] / dof <= 1.0:
        return 0.0
    lo, hi = 0.0, float(np.ptp(y) + 1.0)
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _wls(t, y, np.sqrt(s ** 2 + mid ** 2))[2] / dof > 1.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def fit_line(t, y, s):
    """Weighted line y = a + b t with jitter and one pass of 4-sigma clipping (the same rule as backend/scripts/proper_motion.py:fit_line).
    Returns (a, b, err_b, jitter, chi2_red_before_jitter, keep)."""
    keep = np.ones(len(t), bool)
    for _ in range(2):
        jit = _jitter(t[keep], y[keep], s[keep])
        se = np.sqrt(s ** 2 + jit ** 2)
        p, _, _ = _wls(t[keep], y[keep], se[keep])
        new = np.abs((y - (p[0] + p[1] * t)) / se) < CLIP_SIGMA
        if (new == keep).all() or new.sum() < 4:
            break
        keep = new
    tk, yk, sk = t[keep], y[keep], s[keep]
    chi_red = _wls(tk, yk, sk)[2] / max(len(tk) - 2, 1)
    jit = _jitter(tk, yk, sk)
    p, cov, _ = _wls(tk, yk, np.sqrt(sk ** 2 + jit ** 2))
    return float(p[0]), float(p[1]), float(np.sqrt(cov[1, 1])), float(jit), float(chi_red), keep


def bearing_deg(mu_east: float, mu_north: float) -> float:
    """Direction of motion in degrees from north through east (0 = north, 90 = east)."""
    return math.degrees(math.atan2(mu_east, mu_north)) % 360.0


# Name of the 16-point compass direction for a bearing in degrees.
def compass(bearing: float) -> str:
    return COMPASS16[int(((bearing % 360.0) + 11.25) // 22.5) % 16]


def fit_motion(rows: list[dict], plx_arcsec: float = 0.0) -> dict:
    """Proper motion of the selected rows with a fixed parallax removed. Each row needs ra, dec, mjd, sx_px, sy_px, pix_arcsec and selected.
    plx_arcsec = 0 gives the straight-line fit without parallax (the old result)."""
    sel = [r for r in rows if r.get("selected")]
    if len(sel) < 4 or float(np.ptp([r["mjd"] for r in sel])) < 30:
        return {"status": "not measurable", "n_selected": len(sel), "reason": "fewer than 4 selected epochs or a baseline under 30 days"}
    ra0 = float(np.median([r["ra"] for r in sel]))
    dec0 = float(np.median([r["dec"] for r in sel]))
    mjd = np.array([r["mjd"] for r in sel], float)
    east = np.array([(r["ra"] - ra0) * math.cos(math.radians(dec0)) * 3600.0 for r in sel])
    north = np.array([(r["dec"] - dec0) * 3600.0 for r in sel])
    se = np.array([r["sx_px"] * r["pix_arcsec"] for r in sel])
    sn = np.array([r["sy_px"] * r["pix_arcsec"] for r in sel])
    fe, fn = parallax_factors(mjd, ra0, dec0)
    t0 = float(mjd.mean())
    t = (mjd - t0) / 365.25
    ae, be, ee, je, ce, ke = fit_line(t, east - plx_arcsec * fe, se)
    an, bn, en, jn, cn, kn = fit_line(t, north - plx_arcsec * fn, sn)
    total = math.hypot(be, bn)
    b = bearing_deg(be, bn)
    return {"status": "measured", "parallax_arcsec_used": plx_arcsec, "n_selected": len(sel), "n_used_E": int(ke.sum()), "n_used_N": int(kn.sum()),
            "baseline_days": float(np.ptp(mjd)), "t0_mjd": t0, "ref_ra_deg": ra0, "ref_dec_deg": dec0,
            "mu_E_arcsec_yr": be, "mu_E_err": ee, "mu_N_arcsec_yr": bn, "mu_N_err": en,
            "jitter_E_arcsec": je, "jitter_N_arcsec": jn, "chi2_red_E": ce, "chi2_red_N": cn,
            "mu_total_arcsec_yr": total, "mu_total_err": math.hypot(be * ee, bn * en) / max(total, 1e-9),
            "bearing_deg": b, "compass": compass(b)}


def compare_catalogue(fit: dict, pm_ra_masyr: float, pm_dec_masyr: float, err_ra_masyr: float = 0.0, err_dec_masyr: float = 0.0) -> dict:
    """Difference between a fit and a catalogue proper motion (mas/yr in, arcsec/yr out), in units of the combined error. Agreement is within 3 sigma on each axis."""
    ce, cn = pm_ra_masyr / 1000.0, pm_dec_masyr / 1000.0
    de, dn = fit["mu_E_arcsec_yr"] - ce, fit["mu_N_arcsec_yr"] - cn
    se = math.hypot(fit["mu_E_err"], err_ra_masyr / 1000.0)
    sn = math.hypot(fit["mu_N_err"], err_dec_masyr / 1000.0)
    ctot = math.hypot(ce, cn)
    dtot = fit["mu_total_arcsec_yr"] - ctot
    stot = math.hypot(fit["mu_total_err"], math.hypot(ce * err_ra_masyr / 1000.0, cn * err_dec_masyr / 1000.0) / max(ctot, 1e-9))
    return {"catalogue_E_arcsec_yr": ce, "catalogue_N_arcsec_yr": cn, "catalogue_total_arcsec_yr": ctot,
            "catalogue_bearing_deg": bearing_deg(ce, cn), "diff_E_arcsec_yr": de, "diff_E_sigma": de / se, "diff_N_arcsec_yr": dn, "diff_N_sigma": dn / sn,
            "diff_total_arcsec_yr": dtot, "diff_total_sigma": dtot / stot, "agrees_within_3_sigma": bool(abs(de / se) < 3 and abs(dn / sn) < 3)}

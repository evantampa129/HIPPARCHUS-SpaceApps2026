"""Blind search for moving objects in the frames of an analysis (EXPERIMENTAL; the same finder as the asteroid validation, no new algorithm).

The steps and the settings are those of backend/scripts/reproduce_motion.py (the blind recovery of Kleopatra, Tamriko and Agnes): detect point sources
in every usable frame (hipparchus.motion.detect, 5 sigma), drop sources that stay put (motion.flag_static), link the rest into tracks of one source
moving at 1.5 to 120 arcsec per hour (motion.link, quadratic in time, at least three visits). Only afterwards is a track compared with the known
small bodies of JPL's identification service (sb_ident), within 12 arcsec of the fitted position at the middle of the track. A track that matches
nothing is NOT called false and a match is NOT a discovery claim: the list says what was found and what it was compared with.

Differences from the validation, stated on purpose: the validation kept the OUTLIER flag plane unmasked (a mover disagrees with the other exposures by
definition) and used fixed-sky cutouts several times larger than the app's default; here the frames are the ones already loaded, with the app's
usual mask, so a mover can be hidden or cut by the small field. An empty answer is "none found in these frames", not "none exists".
"""
from __future__ import annotations

import math
import threading

import httpx
import numpy as np

from hipparchus import archive
from hipparchus import motion as M

NSIGMA = 5.0
STATIC_RADIUS = 6.0
V_MIN, V_MAX = 1.5, 120.0
MIN_DT_STATIC = STATIC_RADIUS / V_MIN
LINK_TOL = 12.0
MIN_VISITS = 3
ORDER = 2
MATCH_RADIUS = 12.0
SB_IDENT_URL = "https://ssd-api.jpl.nasa.gov/sb_ident.api"
MAX_TRACKS = 10
LABEL = ("EXPERIMENTAL blind search with the finder validated on three known asteroids; settings: 5 sigma detections, static sources removed, "
         "1.5 to 120 arcsec per hour, at least three visits. An empty list means none were found in these frames, not that none exist.")
_CACHE: dict[str, dict] = {}
_LOCK = threading.Lock()


def sb_ident(mjd: float, ra: float, dec: float, half_width_deg: float = 0.03, timeout: float = 60.0) -> dict:
    """Known small bodies in a box around (ra, dec) at `mjd`, from JPL's identification API (geocentric; the few-arcsec parallax is small next to the box)."""
    from astropy.coordinates import Angle
    from astropy.time import Time
    ts = Time(mjd, format="mjd", scale="utc").strftime("%Y-%m-%d_%H:%M:%S")
    rah = Angle(ra, "deg").to_string(unit="hourangle", sep="-", precision=2, pad=True)
    dd = Angle(abs(dec), "deg").to_string(unit="deg", sep="-", precision=1, pad=True)
    p = {"obs-time": ts, "mpc-code": "500", "fov-ra-center": rah, "fov-dec-center": ("M" if dec < 0 else "") + dd,
         "fov-ra-hwidth": str(half_width_deg), "fov-dec-hwidth": str(half_width_deg), "two-pass": "true", "suppress-first-pass": "true"}
    try:
        r = httpx.get(SB_IDENT_URL, params=p, timeout=timeout)
        r.raise_for_status()
        js = r.json()
        rows = [dict(zip(js.get("fields_second", []), d)) for d in js.get("data_second_pass", [])]
        return {"ok": True, "objects": rows}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__, "objects": []}


# Angular separation of two sky positions in arcseconds.
def _sep_arcsec(ra1, dec1, ra2, dec2) -> float:
    xi, eta = M.to_plane([ra2], [dec2], ra1, dec1)
    return float(math.hypot(xi[0], eta[0]))


def _known_match(ra: float, dec: float, mjd: float) -> dict:
    """Is a known small body within MATCH_RADIUS of the fitted position? {"status": "matched"|"no_match"|"unavailable", ...}"""
    if archive.OFFLINE:
        return {"status": "unavailable", "note": "This server does not make outgoing requests, so the known-asteroid list cannot be asked."}
    ans = sb_ident(mjd, ra, dec)
    if not ans["ok"]:
        return {"status": "unavailable", "note": f"The JPL identification service could not be reached ({ans['error']})."}
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    best = None
    for o in ans["objects"]:
        kr = next((k for k in o if k.startswith("Astrometric RA")), None)
        kd = next((k for k in o if k.startswith("Astrometric Dec")), None)
        if not kr or not kd:
            continue
        try:
            c = SkyCoord(o[kr], o[kd], unit=(u.hourangle, u.deg))
        except Exception:
            continue
        s = _sep_arcsec(ra, dec, float(c.ra.deg), float(c.dec.deg))
        if best is None or s < best[0]:
            best = (s, o.get("Object name") or "unnamed")
    if best is not None and best[0] <= MATCH_RADIUS:
        return {"status": "matched", "name": best[1], "separation_arcsec": round(best[0], 1),
                "note": f"A known small body, {best[1]}, lies {best[0]:.1f} arcsec from the fitted position (JPL identification service). This is a match with a known object, not a discovery."}
    return {"status": "no_match", "note": "No known small body within 12 arcsec of the fitted position in JPL's identification service. That does not make the track new: it may be an artefact."}


def search(epochs: list) -> dict:
    """The tracks found in the usable frames of one analysis (each an Epoch with image, variance, bad, wcs, mjd, obs_id, x, y)."""
    eps = sorted((e for e in epochs if e.usable), key=lambda e: e.mjd)
    base = {"label": LABEL, "n_frames": len(eps), "settings": {"nsigma": NSIGMA, "v_min_arcsec_hour": V_MIN, "v_max_arcsec_hour": V_MAX, "min_visits": MIN_VISITS}}
    if len(eps) < MIN_VISITS:
        return {**base, "status": "too_few_frames", "reason": f"The search needs at least {MIN_VISITS} usable frames; this analysis has {len(eps)}.", "tracks": []}
    dets = []
    for k, ep in enumerate(eps):
        fwhm = ep.psf_fwhm_arcsec if np.isfinite(ep.psf_fwhm_arcsec) else 9.0
        dets += M.detect(ep.image, ep.variance, ep.bad, ep.wcs, ep.mjd, epoch=k, fwhm_arcsec=fwhm, nsigma=NSIGMA)
    if len(dets) < MIN_VISITS:
        return {**base, "status": "ok", "n_detections": len(dets), "reason": "Too few point sources were detected for any track.", "tracks": []}
    ra0, dec0 = (float(v) for v in eps[0].wcs.celestial.pixel_to_world_values((eps[0].image.shape[1] - 1) / 2.0, (eps[0].image.shape[0] - 1) / 2.0))
    t = np.array([d.mjd for d in dets])
    xi, eta = M.to_plane([d.ra for d in dets], [d.dec for d in dets], ra0, dec0)
    err = np.array([d.err_arcsec for d in dets])
    epi = np.array([d.epoch for d in dets])
    static = M.flag_static(t, xi, eta, STATIC_RADIUS, MIN_DT_STATIC)
    tracks = M.link(t, xi, eta, err, epoch=epi, v_min=V_MIN, v_max=V_MAX, tol_arcsec=LINK_TOL, min_visits=MIN_VISITS, order=ORDER, exclude=static)[:MAX_TRACKS]
    out = []
    for n, tr in enumerate(tracks, 1):
        members = [int(i) for i in tr.members]
        tm = float(np.mean(t[members]))
        fxi, feta = tr.fit.at(tm)
        mra, mdec = M.from_plane(float(fxi), float(feta), ra0, dec0)
        vxi, veta, _, _ = tr.fit.rate_arcsec_per_hour
        frames = {}
        for ep in eps:                                   # the fitted position on every frame in the time range of the track
            if ep.mjd < t[members].min() - 1.0 or ep.mjd > t[members].max() + 1.0:
                continue
            gx, gy = tr.fit.at(ep.mjd)
            r_, d_ = M.from_plane(float(gx), float(gy), ra0, dec0)
            x, y = (float(v) for v in ep.wcs.celestial.world_to_pixel_values(r_, d_))
            if math.isfinite(x) and math.isfinite(y):
                frames[ep.obs_id] = {"x": x, "y": y, "detected": any(eps[int(epi[i])].obs_id == ep.obs_id for i in members)}
        out.append({"id": n, "n_detections": len(members), "n_frames": int(tr.n_epochs), "n_visits": int(tr.n_visits),
                    "speed_arcsec_per_hour": round(float(tr.speed_arcsec_per_hour), 2),
                    "bearing_deg": round(float(math.degrees(math.atan2(vxi, veta)) % 360.0), 1), "rms_arcsec": round(float(tr.fit.rms_arcsec), 2),
                    "first_date": eps[int(epi[members[int(np.argmin(t[members]))]])].date_obs, "last_date": eps[int(epi[members[int(np.argmax(t[members]))]])].date_obs,
                    "frames": frames, "match": _known_match(float(mra), float(mdec), tm)})
    return {**base, "status": "ok", "shape": [int(v) for v in eps[0].image.shape], "n_detections": len(dets), "n_static": int(static.sum()), "tracks": out,
            "reason": None if out else "No moving track was found in these frames."}


# Search result for an archive id, kept in a small cache so repeated requests are quick.
def cached(aid: str, epochs: list) -> dict:
    with _LOCK:
        if aid in _CACHE:
            return _CACHE[aid]
    ans = search(epochs)
    with _LOCK:
        _CACHE[aid] = ans
        if len(_CACHE) > 20:
            _CACHE.pop(next(iter(_CACHE)))
    return ans

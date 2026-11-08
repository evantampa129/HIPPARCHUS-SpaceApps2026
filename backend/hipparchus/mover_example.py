"""A stored example for the moving-object search: the known asteroid (216) Kleopatra in seven stored SPHEREx cutouts (EXPERIMENTAL, display only).

Inputs : data/manifests/example_kleopatra_d3.json (the seven exposures, the cutout centre and the JPL Horizons positions copied from
         submission/evidence/motion_check.json) and the seven stored 3-arcmin cutouts it names (read from the cutout cache, never downloaded here).
Outputs: the answer of GET /explore/mover_example, in the shape of the ordinary moving-object answer (so the player draws it with the same overlay), with the
         match against the stored Horizons positions.
It runs the same finder as hipparchus/mover_search.py (5 sigma detections, static sources removed, 1.5 to 120 arcsec per hour, at least three visits). As in the
asteroid validation (scripts/reproduce_motion.py) the OUTLIER flag plane is kept, because the pipeline sets it on a moving body; every other bad plane stays masked.
The comparison is with stored ephemeris positions, so it needs no network: a match is "the track follows the known asteroid", not a discovery.
"""
from __future__ import annotations

import json
import math
import threading

import numpy as np

from hipparchus import archive, cutouts, quality
from hipparchus import motion as M
from hipparchus import mover_search as MS
from hipparchus.typography import typo_deep

EXAMPLE_FILE = "example_kleopatra_d3.json"
_CACHE: dict | None = None
_LOCK = threading.Lock()


# Read the stored definition of the example from the manifests folder.
def definition() -> dict:
    return json.loads((archive.DATA_DIR / "manifests" / EXAMPLE_FILE).read_text())


def cutout_files() -> frozenset[str]:
    """File names (<key>.fits) of the stored cutouts of the example."""
    return frozenset(e["cache_file"] for e in definition()["exposures"])


# Sky position and detector of the example.
def position() -> tuple[float, float, str]:
    d = definition()
    return d["ra"], d["dec"], d["detector"]


def stored_listing(ra: float, dec: float) -> dict:
    """The listing of the example (the trimmed, tracked manifest of its seven exposures), never a request to the archive. Same shape as archive.query."""
    path = archive.DATA_DIR / "manifests" / f"obs_{ra:.4f}_{dec:+.4f}.json"
    m = json.loads(path.read_text())
    m["archive_status"] = "cached"
    m["errors"] = ["stored example: the listing is read from the tracked manifest, IRSA is not queried"]
    return m


def stored_cutout(access_url: str, ra: float, dec: float, size: float = cutouts.DEFAULT_SIZE_DEG) -> dict:
    """A verified stored cutout; it never downloads (cutouts.fetch with offline=True)."""
    return cutouts.fetch(access_url, ra, dec, size, offline=True)


def missing_cutouts() -> list[str]:
    """Names of the example's cutouts that are not stored (verified against their checksum) on this server; empty when all seven are there."""
    d = definition()
    return [e["obs_id"] for e in d["exposures"] if not cutouts.is_cached(e["access_url"], d["ra"], d["dec"], d["size_deg"])]


# Load the stored cutouts of the example with their bad-pixel masks, without downloading.
def _load(d: dict):
    from astropy.io import fits
    out = []
    for e in d["exposures"]:
        path = cutouts.fetch(e["access_url"], d["ra"], d["dec"], d["size_deg"], offline=True)["path"]
        ep = quality.load(path, e["obs_id"], d["ra"], d["dec"])
        with fits.open(path) as h:
            flags = h["FLAGS"].data.astype(np.int64)
            planes = quality._plane_masks(h["FLAGS"].header)
        ep.bad = (flags & sum(b for n, b in planes.items() if n in quality.BAD_PLANES - {"OUTLIER"})) != 0
        out.append((e, ep))
    return out


# Run the moving-object search on the stored example and describe the result.
def search() -> dict:
    d = definition()
    try:
        pairs = _load(d)
    except FileNotFoundError:
        return {"status": "unavailable", "example": True, "label": MS.LABEL, "reason": "The stored cutouts of this example are not on this server.", "n_frames": 0, "tracks": []}
    pairs.sort(key=lambda p: p[1].mjd)
    eps = [p[1] for p in pairs]
    dets = []
    for k, ep in enumerate(eps):
        fwhm = ep.psf_fwhm_arcsec if np.isfinite(ep.psf_fwhm_arcsec) else 9.0
        dets += M.detect(ep.image, ep.variance, ep.bad, ep.wcs, ep.mjd, epoch=k, fwhm_arcsec=fwhm, nsigma=MS.NSIGMA)
    ra0, dec0 = (float(v) for v in eps[0].wcs.celestial.pixel_to_world_values((eps[0].image.shape[1] - 1) / 2.0, (eps[0].image.shape[0] - 1) / 2.0))
    t = np.array([x.mjd for x in dets])
    xi, eta = M.to_plane([x.ra for x in dets], [x.dec for x in dets], ra0, dec0)
    err = np.array([x.err_arcsec for x in dets])
    epi = np.array([x.epoch for x in dets])
    static = M.flag_static(t, xi, eta, MS.STATIC_RADIUS, MS.MIN_DT_STATIC)
    tracks = M.link(t, xi, eta, err, epoch=epi, v_min=MS.V_MIN, v_max=MS.V_MAX, tol_arcsec=MS.LINK_TOL, min_visits=MS.MIN_VISITS, order=MS.ORDER, exclude=static)[:MS.MAX_TRACKS]
    hx, hy = M.to_plane([e["horizons_ra"] for e, _ in pairs], [e["horizons_dec"] for e, _ in pairs], ra0, dec0)
    out = []
    for n, tr in enumerate(tracks, 1):
        members = [int(i) for i in tr.members]
        vxi, veta, _, _ = tr.fit.rate_arcsec_per_hour
        offs, frames = [], {}
        seen = {int(epi[i]) for i in members}
        for k, ep in enumerate(eps):
            gx, gy = tr.fit.at(ep.mjd)
            offs.append(math.hypot(float(gx) - float(hx[k]), float(gy) - float(hy[k])))
            r_, d_ = M.from_plane(float(gx), float(gy), ra0, dec0)
            x, y = (float(v) for v in ep.wcs.celestial.world_to_pixel_values(r_, d_))
            if math.isfinite(x) and math.isfinite(y):
                frames[ep.obs_id] = {"x": x, "y": y, "detected": k in seen}
        med = float(np.median(offs))
        match = ({"status": "matched", "name": d["object"], "separation_arcsec": round(med, 1),
                  "note": f"The track follows the known asteroid {d['object']}: its fitted positions lie {med:.1f} arcsec (median over the frames) from the JPL Horizons positions stored with this example. A match with a known object, not a discovery."}
                 if med <= MS.MATCH_RADIUS else
                 {"status": "no_match", "note": "This track does not follow the known asteroid of the example."})
        out.append({"id": n, "n_detections": len(members), "n_frames": int(tr.n_epochs), "n_visits": int(tr.n_visits),
                    "speed_arcsec_per_hour": round(float(tr.speed_arcsec_per_hour), 2),
                    "bearing_deg": round(float(math.degrees(math.atan2(vxi, veta)) % 360.0), 1), "rms_arcsec": round(float(tr.fit.rms_arcsec), 2),
                    "first_date": eps[int(epi[min(members, key=lambda i: t[i])])].date_obs, "last_date": eps[int(epi[max(members, key=lambda i: t[i])])].date_obs,
                    "frames": frames, "match": match})
    return {"status": "ok", "example": True, "label": MS.LABEL, "shape": [int(v) for v in eps[0].image.shape], "n_frames": len(eps), "n_detections": len(dets), "n_static": int(static.sum()), "tracks": out,
            "reason": None if out else "No moving track was found in these frames.",
            "object": d["object"], "horizons": d["horizons"]["source"], "ra": d["ra"], "dec": d["dec"], "detector": d["detector"],
            "what": f"Stored example: {len(eps)} SPHEREx cutouts (detector 3, three visits, {eps[0].date_obs[:10]} to {eps[-1].date_obs[:10]}) of a field the asteroid {d['object']} crosses. The same finder as in the asteroid validation; the track is compared with stored JPL Horizons positions."}


# Result of the example search, computed once and then reused.
def cached() -> dict:
    global _CACHE
    with _LOCK:
        if _CACHE is None:
            _CACHE = typo_deep(search())
        return _CACHE

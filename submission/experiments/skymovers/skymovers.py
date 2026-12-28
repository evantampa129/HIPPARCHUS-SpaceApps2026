"""EXPERIMENTAL (v0.1): which sources in the sky film move from one visit to the next?

Input is the film's per-visit frames BEFORE they are stretched into pictures. A source that stays in one place over months is dropped; the rest are linked
into straight tracks. What comes out is a list of candidates to look at, not discoveries: there is no calibrated false-alarm probability, and the settings were
fixed before the method was first run (they are not tuned to the challenge targets).

This finds slow movers (nearby stars and brown dwarfs, arcseconds per year). It cannot find asteroids, which cross the field within hours and are removed by
the median of a visit; hipparchus.mover_search does that on single exposures.

Pipeline stage: CHALLENGE (candidate finding, display). No measurement or verdict of the app uses it.
"""
from __future__ import annotations

import itertools
import warnings

import numpy as np
from scipy.ndimage import gaussian_filter, maximum_filter
from scipy.optimize import least_squares

VERSION = "0.1"
NSIGMA = 5.0
STATIC_ARCSEC, STATIC_YEARS = 2.5, 0.75
SPEED_MIN, SPEED_MAX = 4.0, 15.0          # arcsec per year
MIN_VISITS = 3
MIN_DISPLACEMENT = 6.0                    # arcsec, first to last detection
MATCH_ARCSEC = 4.0
MAX_RMS = 2.5
MAX_SOURCES_PER_FRAME = 150               # the brightest; bounds the number of pairs
MAX_TRACKS = 8


def detect(frame: np.ndarray, pixel_arcsec: float) -> list[tuple[float, float, float]]:
    """(east, north, snr) in arcsec from the grid centre, of the point sources of one frame. Array rows run south to north, columns east to west."""
    good = np.isfinite(frame)
    if good.sum() < 100:
        return []
    filled = np.where(good, frame - np.median(frame[good]), 0.0)
    smooth = gaussian_filter(filled, 1.0)
    noise = 1.4826 * np.median(np.abs(smooth[good] - np.median(smooth[good])))
    if not noise > 0:
        return []
    peak = (smooth == maximum_filter(smooth, size=5)) & (smooth > NSIGMA * noise) & good
    ys, xs = np.nonzero(peak)
    order = np.argsort(-smooth[ys, xs])[:MAX_SOURCES_PER_FRAME]
    n = frame.shape[0]
    half = (n - 1) / 2
    out = []
    for y, x in zip(ys[order], xs[order]):
        r = 3
        if not (r <= x < n - r and r <= y < n - r):
            continue
        yy, xx = np.mgrid[y - r:y + r + 1, x - r:x + r + 1]
        data = filled[yy, xx]

        def res(p, xx=xx, yy=yy, data=data):
            a, cx, cy, s, b = p
            return (a * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * s * s)) + b - data).ravel()

        fit = least_squares(res, [max(filled[y, x], noise), x, y, 1.6, 0.0], bounds=([0, x - 2, y - 2, 0.7, -np.inf], [np.inf, x + 2, y + 2, 4.0, np.inf]))
        _, cx, cy, _, _ = fit.x
        out.append(((half - cx) * pixel_arcsec, (cy - half) * pixel_arcsec, float(smooth[y, x] / noise)))
    return out


def _fit(times: np.ndarray, pos: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Straight line through (time, position): (position at the mean time, velocity, RMS residual)."""
    t = times - times.mean()
    design = np.vstack([np.ones_like(t), t]).T
    coef = np.linalg.lstsq(design, pos, rcond=None)[0]
    return coef[0], coef[1], float(np.sqrt(np.mean(np.sum((pos - design @ coef) ** 2, axis=1))))


def link(detections: list[list[tuple[float, float, float]]], years: list[float], drop_static: bool = True) -> list[dict]:
    """Tracks through the moving detections of the visits. detections[i] and years[i] belong to visit i."""
    moving = []
    for i, frame in enumerate(detections):
        keep = []
        for e, n, snr in frame:
            static = drop_static and any(abs(years[j] - years[i]) >= STATIC_YEARS and any(np.hypot(e - e2, n - n2) <= STATIC_ARCSEC for e2, n2, _ in other)
                         for j, other in enumerate(detections))
            if not static:
                keep.append((np.array([e, n]), snr))
        moving.append(keep)
    found = []
    for i, j in itertools.combinations(range(len(moving)), 2):
        dt = years[j] - years[i]
        if abs(dt) < 0.3:                                   # too short a baseline to define a velocity
            continue
        for a, (pa, _) in enumerate(moving[i]):
            for b, (pb, _) in enumerate(moving[j]):
                v = (pb - pa) / dt
                if not SPEED_MIN <= np.hypot(*v) <= SPEED_MAX:
                    continue
                members = {i: a, j: b}
                for k, others in enumerate(moving):
                    if k in members or not others:
                        continue
                    want = pa + v * (years[k] - years[i])
                    dist = [np.hypot(*(p - want)) for p, _ in others]
                    best = int(np.argmin(dist))
                    if dist[best] <= MATCH_ARCSEC:
                        members[k] = best
                if len(members) < MIN_VISITS:
                    continue
                ks = sorted(members, key=lambda k: years[k])
                t = np.array([years[k] for k in ks])
                pos = np.array([moving[k][members[k]][0] for k in ks])
                mid, vel, rms = _fit(t, pos)
                speed = float(np.hypot(*vel))
                if rms > MAX_RMS or not SPEED_MIN <= speed <= SPEED_MAX or np.hypot(*(pos[-1] - pos[0])) < MIN_DISPLACEMENT:
                    continue
                found.append({"members": members, "n_visits": len(ks), "rms": rms, "speed": speed, "vel": vel, "mid": mid, "year": float(t.mean()),
                              "snr": float(np.median([moving[k][members[k]][1] for k in ks])), "points": [(k, *moving[k][members[k]][0]) for k in ks]})
    # One source, one track: the track with the most visits, then the smallest residual, takes its detections.
    used: set[tuple[int, int]] = set()
    out = []
    for tr in sorted(found, key=lambda t: (-t["n_visits"], t["rms"])):
        mine = set(tr["members"].items())
        if used & mine:
            continue
        used |= mine
        out.append({"n_visits": tr["n_visits"], "rms_arcsec": round(tr["rms"], 2), "speed_arcsec_yr": round(tr["speed"], 2),
                    "velocity_arcsec_yr": [round(float(v), 2) for v in tr["vel"]], "position_arcsec": [round(float(v), 2) for v in tr["mid"]],
                    "year": round(tr["year"], 4), "median_snr": round(tr["snr"], 1),
                    "detections": [{"visit": int(k), "east": round(float(e), 2), "north": round(float(n), 2)} for k, e, n in tr["points"]]})
        if len(out) == MAX_TRACKS:
            break
    return out


def differences(frames: list[np.ndarray]) -> list[np.ndarray]:
    """v0.2: each visit minus the median of the other visits, so what stays in place cancels. NaN where either side has no data."""
    out = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for i, f in enumerate(frames):
            out.append(f - np.nanmedian(np.stack(frames[:i] + frames[i + 1:]), axis=0))
    return out


def find(frames: list[np.ndarray], mjds: list[float], pixel_arcsec: float, method: str = "0.1") -> list[dict]:
    """Candidate slow movers in the per-visit frames of one film."""
    if len(frames) < MIN_VISITS:
        return []
    years = [2000.0 + (m - 51544.5) / 365.25 for m in mjds]
    if method == "0.2":
        return link([detect(f, pixel_arcsec) for f in differences(frames)], years, drop_static=False)
    return link([detect(f, pixel_arcsec) for f in frames], years)

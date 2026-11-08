"""Display geometry of a frame: where north and east point in its pixel grid and how many arcseconds one pixel spans (compass and scale bar of the player).

DISPLAY ONLY. It reads the WCS of an already built epoch and returns two unit vectors and a scale; nothing here enters photometry, a comparison,
a quality rule or a threshold.
"""
from __future__ import annotations

import math

import numpy as np

STEP_DEG = 1e-3      # about 3.6 arcsec, a step small enough for the local direction and large enough for floating point


# Scales a 2-vector to unit length, or zeros if it has no length.
def _unit(v) -> list[float]:
    n = math.hypot(float(v[0]), float(v[1]))
    return [round(float(v[0]) / n, 5), round(float(v[1]) / n, 5)] if n > 0 else [0.0, 0.0]


def frame_geometry(wcs, x: float, y: float, shape) -> dict | None:
    """North and east as unit vectors in the pixel grid (x to the right, y upwards as in the PNGs), the pixel scale in arcsec and the grid shape.
    None when the WCS cannot be evaluated (the page then draws nothing)."""
    try:
        cel = wcs.celestial
        ra, dec = (float(v) for v in cel.all_pix2world([[x, y]], 0)[0])
        cosd = max(math.cos(math.radians(dec)), 1e-6)
        n_pix, e_pix = (cel.all_world2pix([[ra + dra, dec + ddec]], 0)[0] for dra, ddec in ((0.0, STEP_DEG), (STEP_DEG / cosd, 0.0)))
        scales = [float(getattr(v, "value", v)) for v in cel.proj_plane_pixel_scales()]
        arcsec = float(np.mean(scales)) * 3600
        north, east = _unit((n_pix[0] - x, n_pix[1] - y)), _unit((e_pix[0] - x, e_pix[1] - y))
        if not (math.isfinite(arcsec) and arcsec > 0) or north == [0.0, 0.0] or east == [0.0, 0.0]:
            return None
        return {"north": north, "east": east, "pixel_arcsec": round(arcsec, 4), "shape": [int(shape[0]), int(shape[1])]}
    except Exception:    # a frame without a usable WCS simply has no compass
        return None

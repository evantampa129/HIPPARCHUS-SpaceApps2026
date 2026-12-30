# Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
"""A north-up "video" of one patch of sky, made from SPHEREx exposures.

SPHEREx looks at a position with the detector turned differently on different visits (about 180 degrees between some of them), so frames drawn straight from
the detector array jump around and a moving object cannot be followed. Here every exposure is moved onto one grid (north up, east left, the same centre and
pixel size), and the exposures of one visit or one day are combined into one frame.

This is a picture for the eye. Nothing here is a measurement: exposures of one detector see the sky at different wavelengths (linear variable filters), the
combination is a median of surface brightness, and the grid is interpolated. The measurements stay in compare.py and are not touched.

Pipeline stage: EXPLAIN (display only).
Inputs : loaded epochs (image with the zodiacal model removed, flag mask, celestial WCS).
Outputs: PNG frames with their dates, exposure counts and wavelength range.
"""

from __future__ import annotations

import base64
import io
import warnings

import numpy as np
from astropy.wcs import WCS
from PIL import Image
from scipy.ndimage import map_coordinates

NATIVE_PIXEL_ARCSEC = 6.15
# Half the native pixel: rotating onto a finer grid keeps a star's position to better than a native pixel. It adds no detail.
GRID_PIXEL_ARCSEC = NATIVE_PIXEL_ARCSEC / 2
# A gap longer than this starts a new group. SPHEREx returns to a position about every six months; inside a visit the exposures are days apart at most.
GAP_DAYS = {"visit": 20.0, "day": 0.5}
MAX_DAY_FRAMES = 40
# Colour of pixels that no exposure of the frame covered (the corners of a turned cutout).
NO_DATA_RGB = (24, 34, 52)


def sky_grid(ra: float, dec: float, fov_arcmin: float) -> tuple[WCS, int]:
    """A tangent-plane grid centred on (ra, dec): first array row is SOUTH, first column is EAST. render_* flips the rows, so north is up."""
    n = int(round(fov_arcmin * 60.0 / GRID_PIXEL_ARCSEC)) | 1          # odd, so the typed position is the centre of the middle pixel
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [ra, dec]
    w.wcs.crpix = [(n + 1) / 2, (n + 1) / 2]
    w.wcs.cdelt = [-GRID_PIXEL_ARCSEC / 3600.0, GRID_PIXEL_ARCSEC / 3600.0]
    return w, n


def to_grid(epoch, sky_ra: np.ndarray, sky_dec: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(values, clean) of one epoch at the sky positions of the grid. values is NaN outside the cutout; clean is False where a flag bit sits."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        x, y = epoch.wcs.all_world2pix(sky_ra, sky_dec, 0, quiet=True)
    ny, nx = epoch.image.shape
    inside = (x >= -0.5) & (x <= nx - 0.5) & (y >= -0.5) & (y <= ny - 0.5)
    finite = np.isfinite(epoch.image)
    # We remove the leftover sky level of each exposure, so frames of different exposures can be shown on one brightness scale.
    ref = epoch.image[finite & ~epoch.bad] if (finite & ~epoch.bad).any() else epoch.image[finite]
    level = float(np.median(ref)) if ref.size else 0.0
    filled = np.where(finite, epoch.image - level, 0.0)
    coords = np.array([np.where(inside, y, 0.0), np.where(inside, x, 0.0)])
    values = map_coordinates(filled, coords, order=1, mode="nearest")
    weight = map_coordinates(finite.astype(float), coords, order=1, mode="nearest")
    flagged = map_coordinates(epoch.bad.astype(float), coords, order=0, mode="nearest")
    values = np.where(inside & (weight > 0.999), values, np.nan)
    return values, (flagged < 0.5) & np.isfinite(values)


def combine_frame(samples: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Median of the clean samples of each pixel; where no exposure has a clean sample, the median of what there is.

    The fallback matters: a bright star is flagged in every exposure (Barnard's Star), and masking it would erase the very object that moves."""
    values = np.stack([v for v, _ in samples])
    clean = np.stack([np.where(c, v, np.nan) for v, c in samples])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)              # an all-NaN pixel stays NaN
        best = np.nanmedian(clean, axis=0)
        return np.where(np.isfinite(best), best, np.nanmedian(values, axis=0))


def group_epochs(epochs: list, mode: str) -> list[list]:
    """Epochs in time order, split wherever the gap to the previous one is longer than the mode allows."""
    groups: list[list] = []
    for e in sorted(epochs, key=lambda e: e.mjd):
        if groups and e.mjd - groups[-1][-1].mjd <= GAP_DAYS[mode]:
            groups[-1].append(e)
        else:
            groups.append([e])
    return groups


def stretch(frames: list[np.ndarray]) -> tuple[float, float]:
    """One brightness scale for every frame, from all of them: (sky noise, bright end). A change between frames is then a change in the data."""
    v = np.concatenate([f[np.isfinite(f)] for f in frames] or [np.zeros(1)])
    if v.size == 0:
        return 1.0, 1.0
    noise = float(1.4826 * np.median(np.abs(v - np.median(v)))) or 1e-6
    return noise, max(float(np.percentile(v, 99.8)), noise * 10)


def _png_uri(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def render_frame(frame: np.ndarray, scale: tuple[float, float]) -> str:
    """Grey image, asinh stretch (faint stars stay visible beside bright ones). One byte per pixel: 255 grey levels and one palette colour for "no data"."""
    noise, top = scale
    soft = 3.0 * noise
    hi = np.arcsinh(top / soft)
    lo = np.arcsinh(-2.0 * noise / soft)
    grey = np.clip((np.arcsinh(np.nan_to_num(frame) / soft) - lo) / (hi - lo), 0, 1)
    index = np.where(np.isfinite(frame), np.round(grey * 254), 255).astype(np.uint8)
    img = Image.fromarray(index[::-1], "P")                                            # rows flipped: north up
    img.putpalette([v for g in range(255) for v in (round(g * 255 / 254),) * 3] + list(NO_DATA_RGB))
    return _png_uri(img)


def render_change(frame: np.ndarray, first: np.ndarray, scale: tuple[float, float]) -> str:
    """This frame minus the first one: orange where light appeared, blue where it left, black where nothing changed."""
    noise, top = scale
    d = frame - first
    soft = 3.0 * noise
    t = np.clip(np.arcsinh(np.nan_to_num(d) / soft) / np.arcsinh(top / soft), -1, 1)
    up, down = np.clip(t, 0, 1), np.clip(-t, 0, 1)
    rgb = np.stack([255 * up + 40 * down, 150 * up + 140 * down, 20 * up + 255 * down], axis=-1).astype(np.uint8)
    rgb[~np.isfinite(d)] = NO_DATA_RGB
    return _png_uri(Image.fromarray(rgb[::-1], "RGB"))


def _frames(groups: list[list], samples: dict, scale: tuple[float, float] | None) -> tuple[list[np.ndarray], list[dict]]:
    arrays = [combine_frame([samples[e.obs_id] for e in g]) for g in groups]
    facts = [{"first_date": g[0].date_obs[:10], "last_date": g[-1].date_obs[:10], "mjd": round(float(np.mean([e.mjd for e in g])), 3),
              "n_exposures": len(g), "wavelength_min_um": round(float(min(e.wavelength_um for e in g)), 4),
              "wavelength_max_um": round(float(max(e.wavelength_um for e in g)), 4), "obs_ids": [e.obs_id for e in g]} for g in groups]
    return arrays, facts


def build(epochs: list, ra: float, dec: float, fov_arcmin: float) -> dict:
    """The two films of one position and detector: one frame per visit, and one frame per day (for things that move within days)."""
    grid, n = sky_grid(ra, dec, fov_arcmin)
    yy, xx = np.mgrid[0:n, 0:n]
    sky_ra, sky_dec = grid.all_pix2world(xx, yy, 0)
    samples = {e.obs_id: to_grid(e, sky_ra, sky_dec) for e in epochs}
    # A frame must cover something: an exposure whose cutout misses the grid adds nothing.
    epochs = [e for e in epochs if np.isfinite(samples[e.obs_id][0]).any()]
    out = {"size_px": n, "pixel_arcsec": GRID_PIXEL_ARCSEC, "native_pixel_arcsec": NATIVE_PIXEL_ARCSEC, "n_exposures": len(epochs),
           "orientation": "north up, east left", "is_measurement": False, "centre_no_data": False, "visits": [], "days": [], "days_truncated": False}
    if not epochs:
        return out
    visits = group_epochs(epochs, "visit")
    arrays, facts = _frames(visits, samples, None)
    scale = stretch(arrays)
    # A very bright star saturates and its core has no value at all: the picture shows a dark hole, which the page must explain.
    c = n // 2
    out["centre_no_data"] = bool(any((~np.isfinite(a[c - 3:c + 4, c - 3:c + 4])).any() for a in arrays))
    out["visits"] = [{**f, "png": render_frame(a, scale), "change_png": render_change(a, arrays[0], scale)} for a, f in zip(arrays, facts)]
    days = group_epochs(epochs, "day")
    if len(days) > MAX_DAY_FRAMES:
        keep = sorted({int(i) for i in np.linspace(0, len(days) - 1, MAX_DAY_FRAMES).round()})
        days = [days[i] for i in keep]
        out["days_truncated"] = True
    d_arrays, d_facts = _frames(days, samples, scale)
    out["days"] = [{**f, "png": render_frame(a, scale), "change_png": render_change(a, d_arrays[0], scale)} for a, f in zip(d_arrays, d_facts)]
    return out

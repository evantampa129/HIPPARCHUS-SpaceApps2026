"""Display data for the optional overlays of the pixel viewer: the stored variance as a 1-sigma map and one picture per named flag plane.

Pipeline stage: EXPLAIN (display only, never enters photometry).
Inputs : The variance of an already built epoch and the FLAGS extension of its source file (SHA-256 checked).
Outputs: A 1-sigma map and one picture per named flag plane for the pixel viewer.

DISPLAY ONLY. Nothing here enters photometry, a comparison, a quality rule or a threshold: the aperture and annulus come from
hipparchus.compare, the plane names and their reject/warning role from hipparchus.quality, and the pixels from the epoch that /analyze
already built (the variance) and from the FLAGS extension of the very file it was built from (the planes, re-read and checked against
the SHA-256 recorded in the provenance). The page draws what is returned and recomputes nothing.
"""

from __future__ import annotations

import hashlib
import io
import math
from typing import Annotated, Literal

import numpy as np
from astropy.io import fits
from pydantic import BaseModel, ConfigDict, Field

from hipparchus import compare, cutouts, quality

Finite = Annotated[float, Field(allow_inf_nan=False)]

UNCERTAINTY_UNIT = "MJy/sr"
UNCERTAINTY_NOTE = (
    "Display of the VARIANCE extension of the file, as the archive stored it, shown as its square root. It is not a measurement made here and not a "
    "calibrated error bar: we do not know the pipeline's calibration of it, and the zodiacal-light model that is subtracted from the image is not "
    "propagated into it.")
UNCERTAINTY_NONE = "No pixel of this epoch has a finite, non-negative variance, so no uncertainty map can be drawn."
FLAGS_NOTE = ("A flag plane is the archive's own per-pixel marking. The meanings are the pipeline's, read from the file; whether a plane rejects an epoch "
              "here is decided only by the quality rules, never by this overlay.")
NO_MEANING = "No plain-language meaning is recorded for this plane; see the pipeline's own definition."
UNNAMED_MEANING = "A bit that is set in the FLAGS plane but that the header of the file gives no name; its meaning is not known here."


# Base model for the overlay data: unknown fields are an error.
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Position and aperture size of the target in pixel coordinates.
class OverlayGeometry(_Strict):
    x: Finite | None
    y: Finite | None
    aperture_radius_px: Finite
    sky_annulus_px: tuple[Finite, Finite]
    n_aperture_px: int
    n_annulus_px: int
    # Row-major pixels (index = row * nx + column, row 0 at the bottom, as every grid of /explore/pixels) inside the aperture and the annulus.
    aperture_runs: list[int]
    annulus_runs: list[int]


# Display data of the uncertainty map, or the reason there is none.
class UncertaintyMap(_Strict):
    available: bool
    unit: str
    quantity: str
    note: str
    message: str | None
    grid: list[list[Finite | None]] | None
    min: Finite | None
    median: Finite | None
    max: Finite | None
    n_finite: int
    n_nonfinite: int
    n_negative: int


# One flag plane of the archive file with its meaning and its role in the quality rules.
class FlagPlaneOverlay(_Strict):
    name: str
    bit: int
    named: bool
    role: Literal["reject", "warning", "other"]
    meaning: str
    pipeline_definition: str
    n_set: int
    n_in_aperture: int
    n_in_annulus: int
    # Flat [start0, length0, start1, length1, ...]: runs of consecutive set pixels in the row-major order above.
    runs: list[int]


# Flag planes of one epoch, with the note that explains how to read them.
class FlagOverlays(_Strict):
    available: bool
    message: str | None
    note: str
    n_named_in_header: int
    run_format: str
    planes: list[FlagPlaneOverlay]


# Everything the viewer draws for one epoch: geometry, uncertainty map and flags.
class EpochOverlays(_Strict):
    analysis_id: str
    obs_id: str
    shape: tuple[int, int]
    origin: Literal["lower"]
    display_only: Literal[True]
    geometry: OverlayGeometry
    uncertainty: UncertaintyMap
    flags: FlagOverlays


RUN_FORMAT = "flat list [start, length, ...] of consecutive set pixels in row-major order, index = row * nx + column, row 0 at the bottom"


def encode_runs(mask: np.ndarray) -> list[int]:
    """Run-length code of a 2-D boolean mask: [start, length, ...] over the row-major index."""
    # We find the edges of the True stretches of the flattened mask.
    flat = np.asarray(mask, dtype=bool).ravel()
    if not flat.any():
        return []
    padded = np.concatenate(([False], flat, [False]))
    edges = np.flatnonzero(padded[1:] != padded[:-1])
    starts, ends = edges[0::2], edges[1::2]
    return [int(v) for pair in zip(starts, ends - starts) for v in pair]


def decode_runs(runs: list[int], shape: tuple[int, int]) -> np.ndarray:
    """Inverse of encode_runs (used by the tests and by anything that wants the mask back)."""
    ny, nx = shape
    if len(runs) % 2:
        raise ValueError("runs must hold (start, length) pairs")
    flat = np.zeros(ny * nx, dtype=bool)
    for start, length in zip(runs[0::2], runs[1::2]):
        if start < 0 or length < 1 or start + length > flat.size:
            raise ValueError("a run leaves the grid")
        flat[start:start + length] = True
    return flat.reshape(ny, nx)


# Round a number to a few significant digits, or None when it is not finite.
def _num(v, nd: int = 6):
    v = float(v)
    return float(f"{v:.{nd}g}") if math.isfinite(v) else None


def uncertainty_map(variance: np.ndarray) -> UncertaintyMap:
    """1-sigma = sqrt(variance) where the variance is finite and not negative; everything else is null (never NaN in JSON)."""
    var = np.asarray(variance, dtype=float)
    finite = np.isfinite(var)
    negative = finite & (var < 0)
    # We take the square root only where it is defined; a negative variance has no square root, so it is counted and left empty.
    sigma = np.full(var.shape, np.nan)
    ok = finite & ~negative
    sigma[ok] = np.sqrt(var[ok])
    shown = np.isfinite(sigma)
    n_finite = int(shown.sum())
    base = dict(unit=UNCERTAINTY_UNIT, quantity="1σ = sqrt(VARIANCE), as stored", note=UNCERTAINTY_NOTE,
                n_finite=n_finite, n_nonfinite=int((~finite).sum()), n_negative=int(negative.sum()))
    if n_finite == 0:
        return UncertaintyMap(available=False, message=UNCERTAINTY_NONE, grid=None, min=None, median=None, max=None, **base)
    vals = sigma[shown]
    grid = [[_num(v, 5) for v in row] for row in sigma]
    return UncertaintyMap(available=True, message=None, grid=grid, min=_num(vals.min()), median=_num(np.median(vals)), max=_num(vals.max()), **base)


def _read_flags(r: dict, ep) -> tuple[np.ndarray | None, dict, dict, str | None]:
    """(flags array, {plane: bit}, {plane: pipeline definition}, None) from the file the epoch was loaded from, or (None, {}, {}, reason)."""
    entry = next((e for e in r.get("epochs", []) if e.get("obs_id") == ep.obs_id), None)
    prov = (entry or {}).get("provenance") or {}
    want = (prov.get("cutout") or {}).get("sha256")
    if not want:
        return None, {}, {}, "The provenance of this epoch records no cutout checksum, so its flag planes cannot be re-read."
    data = None
    te = r.get("target_evidence")
    try:
        if te:
            from hipparchus import target_evidence
            v = target_evidence.verify(te["id"])
            f = next((f for f in v["files"] if f["sha256"] == want), None) if v.get("available") else None
            if f is not None:
                path = v["directory"] / "cutouts" / f["file"]
                if not path.is_symlink():
                    data = path.read_bytes()
        else:
            obs = prov.get("obs") or {}
            key = cutouts._key(obs["access_url"], r["ra"], r["dec"], float((r.get("config") or {}).get("cutout_size_deg", cutouts.DEFAULT_SIZE_DEG)))
            data = (cutouts.CACHE_DIR / f"{key}.fits").read_bytes()
    except (OSError, KeyError, TypeError, ValueError):
        data = None
    if data is None or hashlib.sha256(data).hexdigest() != want:
        return None, {}, {}, "The stored cutout of this epoch could not be re-read and verified against its recorded SHA-256, so its flag planes are not shown."
    try:
        with fits.open(io.BytesIO(data)) as h:
            flags = np.asarray(h["FLAGS"].data).astype(np.int64)
            hd = h["FLAGS"].header
            descr = {str(hd[k]).strip(): str(hd.get("MSKD" + k[4:], "")).strip() for k in hd if k.startswith("MSKN")}
    except (OSError, KeyError, ValueError):
        return None, {}, {}, "The FLAGS extension of this cutout could not be read."
    return flags, quality.plane_bits(hd), descr, None


def flag_overlays(flags: np.ndarray, planes: dict[str, int], descr: dict[str, str], ap: np.ndarray, sky: np.ndarray) -> FlagOverlays:
    """One entry per plane named in the header (in bit order), then one 'unnamed bit N' per set bit the header does not name."""
    from hipparchus import target_evidence
    out: list[FlagPlaneOverlay] = []

    # Add one flag plane with its pixel count, role and meaning.
    def entry(name, bit, named, meaning, definition):
        m = (flags & bit) != 0
        role = "reject" if name in quality.BAD_PLANES else "warning" if name in quality.WARN_PLANES else "other"
        out.append(FlagPlaneOverlay(name=name, bit=int(bit), named=named, role=role if named else "other", meaning=meaning, pipeline_definition=definition,
                                    n_set=int(m.sum()), n_in_aperture=int((m & ap).sum()), n_in_annulus=int((m & sky).sum()), runs=encode_runs(m)))

    for name, bit in sorted(planes.items(), key=lambda kv: (kv[1], kv[0])):
        entry(name, bit, True, target_evidence.FLAG_GLOSSARY.get(name, NO_MEANING), descr.get(name, ""))
    # We look for bits that are set somewhere but belong to no named plane: they are reported, never dropped.
    named_bits = 0
    for bit in planes.values():
        named_bits |= int(bit)
    seen = int(np.bitwise_or.reduce((flags & 0xFFFFFFFF).ravel())) if flags.size else 0
    for n in range(32):
        b = 1 << n
        if seen & b and not named_bits & b:
            entry(f"unnamed bit {n}", b, False, UNNAMED_MEANING, "")
    return FlagOverlays(available=True, message=None if out else "The FLAGS extension of this cutout names no plane and sets no bit.",
                        note=FLAGS_NOTE, n_named_in_header=len(planes), run_format=RUN_FORMAT, planes=out)


# Build the overlays of one epoch from its analysis result.
def build(aid: str, r: dict, ep) -> EpochOverlays:
    ny, nx = ep.image.shape
    ap, sky = compare._rings((ny, nx), ep.x, ep.y)
    geom = OverlayGeometry(x=_num(ep.x), y=_num(ep.y), aperture_radius_px=quality.APERTURE_PX,
                           sky_annulus_px=(compare.SKY_INNER, compare.SKY_OUTER), n_aperture_px=int(ap.sum()), n_annulus_px=int(sky.sum()),
                           aperture_runs=encode_runs(ap), annulus_runs=encode_runs(sky))
    flags, planes, descr, why = _read_flags(r, ep)
    if flags is not None and flags.shape != (ny, nx):
        flags, why = None, "The FLAGS plane of the file does not have the shape of the image."
    if flags is None:
        fl = FlagOverlays(available=False, message=why, note=FLAGS_NOTE, n_named_in_header=0, run_format=RUN_FORMAT, planes=[])
    else:
        fl = flag_overlays(flags, planes, descr, ap, sky)
    return EpochOverlays(analysis_id=aid, obs_id=ep.obs_id, shape=(ny, nx), origin="lower", display_only=True, geometry=geom,
                         uncertainty=uncertainty_map(ep.variance), flags=fl)

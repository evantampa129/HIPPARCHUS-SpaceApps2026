"""EXPLORATORY image combination, on-the-fly co-added spectrum and predicted-motion overlay (read-only).

NOT mounted in api.py: a test mounts `router` on its own app; the integrator adds, in api.py (after the other include_router lines),
    from hipparchus import api_combine
    app.include_router(api_combine.router)
Everything reads an analysis that /analyze already made (api._get); nothing is downloaded, nothing is written, and nothing here produces a
measurement or a claim: the only measurements are the valid pairs of compare.compare(). Endpoints (prefix /combine):

  GET /combine/{aid}?epochs=a,b,c&op=sum|mean|difference|significance&weights=auto|ivar|none&background=median|none&ref=<obs_id>&include_pixels=0|1
  GET /combine/{aid}/image.png?...same...&kind=result|valid&common_scale=0|1
  GET /combine/{aid}/motion?epochs=a,b,c&ref=<obs_id>          (epochs optional: every epoch of the analysis)
  GET /combine/{aid}/spectrum?bin_um=&mjd_min=&mjd_max=&gap_days=&extra=<aid2,aid3,...>

Bounds: at most MAX_EPOCHS epochs per combination, grids of at most MAX_GRID_PIXELS pixels, at most 6 analyses in a spectrum.

Pipeline stage: EXPLAIN (exploratory API over an existing analysis).
Inputs : an analysis id made by /analyze and view parameters.
Outputs: combined images, co-added spectrum and predicted-motion overlay (read-only).
"""

from __future__ import annotations

import math
import re
import warnings
from typing import Literal

import numpy as np
from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import Response
from pydantic import BaseModel

from hipparchus import (
    archive,
    combine_ops,
    cutouts,
    compare,
    position,
    predicted_motion,
    quality,
    render,
    spectrum_coadd,
)

router = APIRouter(prefix="/combine", tags=["combine"])

MAX_EPOCHS = 12
MAX_GRID_PIXELS = 128 * 128
MAX_MOTION_EPOCHS = 60
MAX_SPECTRUM_ANALYSES = 6
AID = Path(..., pattern=r"^[0-9a-f]{16}$")
_EPOCH_ID = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")

NOTICE = ("EXPLORATORY VISUALISATION, not a measurement. Combined and differenced images are for looking only; the measurements of this tool are "
          "the valid pairs (same detector, wavelength within half a channel at the target) of the comparison view.")


# Imports the api module on first use, because that module holds the finished analyses and must not be imported by us at load time.
def _api():
    # We import api lazily: it is the module that holds the finished analyses, and it must not import us at load time.
    from hipparchus import api
    return api


# ---------------------------------------------------------------- response models (mirrored by frontend/src/combine.ts)

# Response shape for one epoch used in a combination.
class EpochFact(BaseModel):
    obs_id: str
    detector: str
    mjd: float
    date_obs: str
    wavelength_um: float
    bandwidth_um: float
    usable: bool


# Response shape for one pair of epochs and whether they can be compared.
class PairFact(BaseModel):
    a: str
    b: str
    comparable: bool
    kind: str
    codes: list[str]
    reasons: list[str]
    dlambda_um: float | None      # None: a wavelength of this pair is not known (the lookup at the target failed)
    limit_um: float | None
    dt_days: float


# Response shape for the compatibility facts of the chosen epochs.
class CompatFacts(BaseModel):
    detectors: list[str]
    mixes_detectors: bool
    mixes_wavelengths: bool
    wavelength_span_um: float | None      # None when any chosen epoch has no wavelength (whatever its position in the selection)
    half_channel_limit_um: float | None
    mjd_span_days: float
    min_separation_days: float
    n_same_visit_pairs: int
    passes_measurement_rule: bool
    rejected_epochs: list[str]
    pairs: list[PairFact]


# Response shape for the pixels left out of one epoch, by reason.
class ExcludedPixels(BaseModel):
    obs_id: str
    n_pixels: int
    flagged: int
    outside_footprint: int
    nonfinite: int
    no_variance: int


# Response shape for summary numbers of an image.
class Stats(BaseModel):
    n_pixels: int
    n_valid: int
    valid_fraction: float
    median: float | None
    robust_sigma: float | None
    min: float | None
    max: float | None
    max_abs_z: float | None = None


# Response shape for how the image is to be displayed.
class Display(BaseModel):
    kind: Literal["flux", "diff", "z"]
    unit: str
    lo: float
    hi: float
    stretch: Literal["asinh", "linear"]
    scale: Literal["own", "common", "fixed"]


# Response shape for the combined pixel grid and how many inputs each pixel used.
class Pixels(BaseModel):
    result: list[list[float | None]]
    n_used: list[list[int]]


# Response shape for the position of a moving object at one epoch.
class MotionPosition(BaseModel):
    obs_id: str
    date_obs: str
    mjd: float
    year: float
    ra: float
    dec: float
    x: float | None
    y: float | None
    in_image: bool


# Response shape for how far an object moves between epochs.
class MotionShift(BaseModel):
    years: float
    east_arcsec: float
    north_arcsec: float
    total_arcsec: float


# Response shape for one object with a known proper motion.
class MotionObject(BaseModel):
    id: str
    name: str
    pm_ra_masyr: float
    pm_dec_masyr: float
    source: str
    positions: list[MotionPosition]
    shift_first_to_last: MotionShift


# Response shape for the proper-motion information of a combination.
class Motion(BaseModel):
    label: str
    objects: list[MotionObject]
    not_in_field: list[str]
    reason: str | None


# Response shape for a finished combination.
class CombineResponse(BaseModel):
    analysis_id: str
    op: str
    weights_used: str
    background: str
    background_levels: list[float]
    ref: str
    shape: list[int]
    epochs: list[EpochFact]
    compat: CompatFacts
    visual_only: bool
    is_measurement: Literal[False]
    notice: str
    warnings: list[str]
    notes: list[str]
    stats: Stats
    excluded_pixels: list[ExcludedPixels]
    bad_planes: list[str]
    display: Display
    measured_pair_id: int | None
    motion: Motion
    pixels: Pixels | None = None


# Response shape for the time range of the epochs combined.
class TimeWindow(BaseModel):
    mjd_min: float
    mjd_max: float
    n: int
    date_min: str
    date_max: str


# Response shape for one wavelength bin of a co-added spectrum.
class SpectrumBin(BaseModel):
    detector: str
    lambda_um: float
    lambda_lo_um: float
    lambda_hi_um: float
    n: int
    flux_mjy: float
    flux_err_mjy: float
    chi2_red_mjy: float | None
    flux: float | None
    flux_err: float | None
    chi2_red: float | None
    native_note: str | None
    mjd_min: float | None
    mjd_max: float | None
    date_min: str | None
    date_max: str | None
    obs_ids: list[str]


# Response shape for an epoch left out of a co-added spectrum, with the reason.
class Excluded(BaseModel):
    obs_id: str | None
    reason: str


# Response shape for a spectrum co-added over several analyses.
class SpectrumCoadd(BaseModel):
    analysis_ids: list[str]
    detectors: list[str]
    ra: float
    dec: float
    bins: list[SpectrumBin]
    n_empty_bins: int
    n_used: int
    n_input: int
    excluded: list[Excluded]
    mjd_min: float | None
    mjd_max: float | None
    date_min: str | None
    date_max: str | None
    weights: str
    bin_um_requested: float | None
    window_requested: list[float | None]
    windows: list[TimeWindow]
    releases: list[str]
    dois: list[str]
    aperture_radius_px: float
    sky_annulus_px: list[float]
    units: dict[str, str]
    is_snapshot: Literal[False]
    notice: str


# ---------------------------------------------------------------- helpers

# Rounds to significant digits, with None for a missing or non-finite value.
def _num(x, nd: int = 7):
    if x is None:
        return None
    x = float(x)
    return float(f"{x:.{nd}g}") if math.isfinite(x) else None


# Applies _num to every cell of a 2-D array.
def _grid(a, nd: int = 6) -> list:
    return [[_num(v, nd) for v in row] for row in np.asarray(a, dtype=float)]


# Splits a comma-separated list of epoch ids and checks the count and that none repeats.
def _ids(csv: str, lo: int, hi: int) -> list[str]:
    ids = [s.strip() for s in csv.split(",") if s.strip()]
    if not lo <= len(ids) <= hi:
        raise HTTPException(422, f"Give between {lo} and {hi} epochs, separated by commas (got {len(ids)}).")
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Each epoch can be listed only once.")
    for i in ids:
        if not _EPOCH_ID.match(i):
            raise HTTPException(422, "An epoch id has characters that are not allowed.")
    return ids


# Looks up the named epochs in an analysis, or answers 404 for an unknown one.
def _epochs(r: dict, ids: list[str]) -> list:
    by = {e.obs_id: e for e in r["_epochs"]}
    missing = [i for i in ids if i not in by]
    if missing:
        raise HTTPException(404, f"No such epoch in this analysis: {missing[0]}.")
    eps = [by[i] for i in ids]
    for e in eps:
        if e.image.size > MAX_GRID_PIXELS:
            raise HTTPException(413, f"Epoch {e.obs_id} has {e.image.size} pixels; the limit is {MAX_GRID_PIXELS}.")
    return eps


def _layers(eps: list, ref) -> tuple[list[combine_ops.Layer], list[dict]]:
    """Every epoch on the pixel grid of `ref`. The reference itself is used as it is (no resampling); the others go through
    compare.reproject_epoch, the same bilinear reprojection as the comparison, and their variance gets the same interpolation correction."""
    layers, report = [], []
    factor_cache: dict[str, np.ndarray] = {}
    for e in eps:
        if e is ref:
            nonfinite = ~np.isfinite(e.image) & ~e.bad
            var_ok = np.isfinite(e.variance) & (e.variance > 0)
            layers.append(combine_ops.Layer(e.image, e.variance, e.bad | ~np.isfinite(e.image)))
            rep = {"flagged": int(e.bad.sum()), "outside_footprint": 0, "nonfinite": int(nonfinite.sum()),
                   "no_variance": int((~e.bad & np.isfinite(e.image) & ~var_ok).sum())}
        else:
            img, fp, var, badf = compare.reproject_epoch(e, ref)
            # reproject_interp also fills the half-pixel rim around the other epoch's footprint with clamped (not interpolated) values;
            # we call those pixels outside the footprint, so every pixel of the result rests on a true bilinear interpolation.
            yy, xx = np.mgrid[0:ref.image.shape[0], 0:ref.image.shape[1]]
            bx, by = e.wcs.world_to_pixel_values(*ref.wcs.pixel_to_world_values(xx, yy))
            ny_in, nx_in = e.image.shape
            rim = ~((bx >= 0) & (bx <= nx_in - 1) & (by >= 0) & (by <= ny_in - 1))
            outside = ~np.isfinite(fp) | (fp == 0) | rim
            flagged = (np.nan_to_num(badf, nan=0.0) > 0) & ~outside
            nonfinite = ~np.isfinite(img) & ~outside & ~flagged
            if e.obs_id not in factor_cache:
                factor_cache[e.obs_id] = compare.bilinear_var_factor(ref.wcs, e.wcs, ref.image.shape)
            var = var * factor_cache[e.obs_id]
            bad = outside | flagged | ~np.isfinite(img)
            layers.append(combine_ops.Layer(img, var, bad))
            rep = {"flagged": int(flagged.sum()), "outside_footprint": int(outside.sum()), "nonfinite": int(nonfinite.sum()),
                   "no_variance": int((~bad & ~(np.isfinite(var) & (var > 0))).sum())}
        report.append({"obs_id": e.obs_id, "n_pixels": int(ref.image.size), **rep})
    return layers, report


# A finite float, or None.
def _fin(x: float) -> float | None:
    return float(x) if math.isfinite(x) else None


# Checks every pair of the chosen epochs for compatibility and collects the warnings.
def _compat(eps: list) -> tuple[CompatFacts, list[str]]:
    pairs, warnings = [], []
    for i in range(len(eps)):
        for j in range(i + 1, len(eps)):
            a, b = eps[i], eps[j]
            v = compare.compatibility(a, b)
            pairs.append(PairFact(a=a.obs_id, b=b.obs_id, comparable=v.comparable, kind=v.kind, codes=v.codes, reasons=v.reasons,
                                  dlambda_um=_fin(abs(a.wavelength_um - b.wavelength_um)),
                                  limit_um=_fin(compare.MAX_DLAMBDA_FRACTION * min(a.bandwidth_um, b.bandwidth_um)), dt_days=abs(b.mjd - a.mjd)))
    dets = sorted({f"SPHEREx-D{e.detector}" for e in eps})
    lam = [e.wavelength_um for e in eps]
    # An epoch whose wavelength lookup failed (NaN) makes the span and the half-channel limit unknown, whatever its place in the selection (min/max with NaN depend on
    # the order). We then report them as None, say so, and the selection cannot satisfy the measurement rule.
    unknown = [e.obs_id for e in eps if not (math.isfinite(e.wavelength_um) and math.isfinite(e.bandwidth_um))]
    half = None if unknown else compare.MAX_DLAMBDA_FRACTION * min(e.bandwidth_um for e in eps)
    span = None if unknown else max(lam) - min(lam)
    mjds = sorted(e.mjd for e in eps)
    seps = [b - a for a, b in zip(mjds, mjds[1:])]
    rejected = [e.obs_id for e in eps if not e.usable]
    facts = CompatFacts(detectors=dets, mixes_detectors=len(dets) > 1, mixes_wavelengths=bool(unknown) or span > half, wavelength_span_um=span,
                        half_channel_limit_um=half, mjd_span_days=mjds[-1] - mjds[0], min_separation_days=min(seps),
                        n_same_visit_pairs=sum(1 for p in pairs if "same_visit" in p.codes), passes_measurement_rule=not unknown and all(p.comparable for p in pairs),
                        rejected_epochs=rejected, pairs=pairs)
    if facts.mixes_detectors:
        warnings.append(f"This combination mixes detectors ({', '.join(dets)}), which see different wavelength ranges. Visual only, not a measurement.")
    if unknown:
        warnings.append(f"The wavelength at the target is unknown for {', '.join(unknown)} (the lookup failed), so the wavelength span cannot be checked. Visual only, not a measurement.")
    elif facts.mixes_wavelengths:
        warnings.append(f"The wavelengths at the target span {span:.3f} um, more than half a channel ({half:.3f} um): a brightness difference could "
                        "be the spectrum, not a change. Visual only, not a measurement.")
    if rejected:
        warnings.append(f"Rejected by the quality checks at the target: {', '.join(rejected)}. Their flagged pixels are excluded, but they are not valid for measurement.")
    if not facts.passes_measurement_rule and not (facts.mixes_detectors or facts.mixes_wavelengths or rejected):
        warnings.append("At least one pair fails the measurement compatibility rule. Visual only, not a measurement.")
    return facts, warnings


# Chooses the display range and scale for a combined image.
def _display(comb: combine_ops.Combined, layers: list, scale: bool) -> Display:
    if comb.op == "significance":
        return Display(kind="z", unit="sigma", lo=-5.0, hi=5.0, stretch="linear", scale="fixed")
    if comb.op == "difference":
        lim = float(np.nanpercentile(np.abs(comb.result), 99.5)) if comb.valid.any() else 1.0
        return Display(kind="diff", unit="MJy/sr", lo=-lim, hi=lim, stretch="linear", scale="own")
    n = len(layers)
    unit = "MJy/sr" if comb.weights_used != "none" or comb.op == "mean" else f"MJy/sr, sum of {n} images"
    if scale:
        # We reuse the epochs' own common scale (render.stretch_limits over the valid input pixels), times n for a plain sum.
        lo, hi = render.stretch_limits(*[np.where(L.bad, np.nan, L.image) for L in layers])
        k = n if (comb.op == "sum" and comb.weights_used == "none") else 1
        return Display(kind="flux", unit=unit, lo=lo * k, hi=hi * k, stretch="asinh", scale="common")
    lo, hi = render.stretch_limits(comb.result)
    return Display(kind="flux", unit=unit, lo=lo, hi=hi, stretch="asinh", scale="own")


# Plain holder for the pieces of a finished combination.
class _Built:
    pass


def _refuse_display_only(r: dict) -> None:
    """A display-only analysis (stored target whose epochs are all flagged, hipparchus/target_evidence.py) has nothing valid to combine: 409 with the reason."""
    reason = r.get("_display_only_reason")
    if reason:
        raise HTTPException(409, f"Combination is disabled for this analysis. {reason}")


# Runs one combination of the chosen epochs of an analysis and returns all its parts.
def _build(aid: str, epochs: str, op: str, weights: str, background: str, ref: str | None, scale: bool) -> _Built:
    r = _api()._get(aid)
    _refuse_display_only(r)
    ids = _ids(epochs, 2, MAX_EPOCHS)
    eps = _epochs(r, ids)
    refe = next((e for e in eps if e.obs_id == ref), None) if ref else eps[0]
    if refe is None:
        raise HTTPException(422, "The reference epoch must be one of the chosen epochs.")
    if any(e.image.shape != e.variance.shape or e.image.shape != e.bad.shape for e in eps):
        raise HTTPException(422, "An epoch has inconsistent array shapes.")
    layers, report = _layers(eps, refe)
    try:
        comb = combine_ops.combine(layers, op, weights, background)
    except combine_ops.CombineError as e:
        raise HTTPException(422, str(e)) from None
    b = _Built()
    b.r, b.eps, b.ref, b.layers, b.report, b.comb = r, eps, refe, layers, report, comb
    b.display = _display(comb, layers, scale)
    return b


# Rejects an unknown operation, weights or background option.
def _query_check(op: str, weights: str, background: str) -> None:
    if op not in combine_ops.OPS or weights not in combine_ops.WEIGHTS or background not in combine_ops.BACKGROUNDS:
        raise HTTPException(422, "Unknown operation, weights or background option.")


@router.get("/{aid}", response_model=CombineResponse)
def combine_epochs(aid: str = AID, epochs: str = Query(..., max_length=2000), op: str = Query("sum", max_length=16),
                   weights: str = Query("auto", max_length=8), background: str = Query("median", max_length=8),
                   ref: str | None = Query(None, max_length=80), include_pixels: bool = Query(False),
                   common_scale: bool = Query(False)) -> CombineResponse:
    """The combined image of 2..MAX_EPOCHS epochs on the grid of `ref`, with compatibility facts, exclusions and statistics. Exploratory only."""
    _query_check(op, weights, background)
    b = _build(aid, epochs, op, weights, background, ref, common_scale)
    facts, warnings = _compat(b.eps)
    stats = combine_ops.summary_stats(b.comb)
    pair_ids = {frozenset((c["a"], c["b"])): c.get("pair_id") for c in b.r["comparisons"] + b.r["null_tests"]}
    measured = pair_ids.get(frozenset(e.obs_id for e in b.eps)) if len(b.eps) == 2 else None
    notice = NOTICE + (" VISUAL ONLY: this selection does not satisfy the measurement compatibility rule." if not facts.passes_measurement_rule else "")
    motion = predicted_motion.overlay(b.eps, b.ref, b.r.get("_motion_records"))
    out = CombineResponse(
        analysis_id=aid, op=op, weights_used=b.comb.weights_used, background=background,
        background_levels=[float(v) for v in b.comb.background_levels], ref=b.ref.obs_id, shape=list(b.ref.image.shape),
        epochs=[EpochFact(obs_id=e.obs_id, detector=f"SPHEREx-D{e.detector}", mjd=e.mjd, date_obs=e.date_obs, wavelength_um=e.wavelength_um,
                          bandwidth_um=e.bandwidth_um, usable=e.usable) for e in b.eps],
        compat=facts, visual_only=not facts.passes_measurement_rule, is_measurement=False, notice=notice, warnings=warnings, notes=b.comb.notes,
        stats=Stats(**{k: (_num(v) if isinstance(v, float) and k not in ("valid_fraction",) else v) for k, v in stats.items()}),
        excluded_pixels=[ExcludedPixels(**x) for x in b.report], bad_planes=sorted(quality.BAD_PLANES), display=b.display,
        measured_pair_id=measured, motion=Motion(**motion),
        pixels=Pixels(result=_grid(b.comb.result), n_used=b.comb.n_used.tolist()) if include_pixels else None)
    return out


@router.get("/{aid}/image.png")
def combine_image(aid: str = AID, epochs: str = Query(..., max_length=2000), op: str = Query("sum", max_length=16),
                  weights: str = Query("auto", max_length=8), background: str = Query("median", max_length=8),
                  ref: str | None = Query(None, max_length=80), kind: Literal["result", "valid"] = Query("result"),
                  common_scale: bool = Query(False)) -> Response:
    """The result (or its per-pixel validity map) as a PNG, drawn like the epoch and pair images, with the target ring."""
    _query_check(op, weights, background)
    b = _build(aid, epochs, op, weights, background, ref, common_scale)
    x, y = b.ref.x, b.ref.y
    if kind == "valid":
        png = render._png(b.comb.n_used.astype(float), "viridis", 0, len(b.eps), mark=(x, y))
    elif b.display.kind == "z":
        png = render.z_png(b.comb.result, x, y)
    elif b.display.kind == "diff":
        png = render.diff_png(b.comb.result, x, y)
    else:
        png = render.epoch_png(b.comb.result, ~b.comb.valid, x, y, (b.display.lo, b.display.hi))
    return Response(png, media_type="image/png")


@router.get("/{aid}/motion", response_model=Motion)
def motion(aid: str = AID, epochs: str | None = Query(None, max_length=4000), ref: str | None = Query(None, max_length=80),
           pm_ra: float | None = Query(None, ge=-100000, le=100000, allow_inf_nan=False), pm_dec: float | None = Query(None, ge=-100000, le=100000, allow_inf_nan=False),
           at_year: float | None = Query(None, ge=1900, le=2100, allow_inf_nan=False),
           pm_source: str | None = Query(None, pattern=r"^stored$")) -> Motion:
    """Predicted positions (stored proper motion, straight line) of catalogued objects at each epoch, on the grid of `ref`.

    A live analysis (one with no stored record of its own) can also be asked for the path of its own target from a catalogue proper motion the person
    gave (pm_ra is mu_alpha cos delta, in mas/yr; at_year is the Julian epoch at which the analysed position is the target's position, 2026.0 for a
    position that was moved by the form). Only those three together; the answer is labelled as coming from that proper motion."""
    r = _api()._get(aid)
    ids = _ids(epochs, 1, MAX_MOTION_EPOCHS) if epochs else [e.obs_id for e in r["_epochs"]][:MAX_MOTION_EPOCHS]
    if not ids:
        raise HTTPException(404, "This analysis holds no epochs.")
    eps = _epochs(r, ids)
    refe = next((e for e in eps if e.obs_id == ref), None) if ref else eps[0]
    if refe is None:
        raise HTTPException(422, "The reference epoch must be one of the chosen epochs.")
    # An analysis that carries its own stored catalogue records (target_evidence) is overlaid with those; every other analysis keeps the stored_records() default.
    given = (pm_ra, pm_dec, at_year)
    if any(v is not None for v in given) and not all(v is not None for v in given):
        raise HTTPException(422, "Give pm_ra, pm_dec and at_year together, or none of them.")
    if pm_ra is not None and r.get("_motion_records") is None:
        # The target of this analysis, moved back to the catalogue epoch so that predicted_motion.predict() (which starts from J2000) reads it unchanged.
        ra0, dec0 = position.propagate(float(r["ra"]), float(r["dec"]), pm_ra, pm_dec, at_year, position.SIMBAD_EPOCH)
        stored = pm_source == "stored"   # the page read this proper motion from /targets (stored in the repository for a known star), not from the form
        rec = {"id": "entered", "main_id": "the position analysed", "ra_j2000": ra0, "dec_j2000": dec0, "pm_ra": pm_ra, "pm_dec": pm_dec,
               "evidence": "the proper motion stored in the repository for this star" if stored else "the catalogue proper motion given with the position"}
        out = predicted_motion.overlay(eps, refe, [rec])
        out["label"] = ("prediction from the stored proper motion of this star, not a detection" if stored
                        else "prediction from the proper motion given with the position, not a detection")
        return Motion(**out)
    return Motion(**predicted_motion.overlay(eps, refe, r.get("_motion_records")))


# The spectrum of an analysis and its list of points.
def _spectrum_points(aid: str) -> tuple[dict, list[dict]]:
    from hipparchus import api_explore
    sp = api_explore.spectrum(aid)
    return sp, sp["points"]


@router.get("/{aid}/spectrum", response_model=SpectrumCoadd)
def spectrum_coadd_view(aid: str = AID, bin_um: float | None = Query(None, gt=0, le=2.0), mjd_min: float | None = Query(None, ge=0, le=1e6),
                        mjd_max: float | None = Query(None, ge=0, le=1e6), gap_days: float = Query(20.0, gt=0, le=3650),
                        extra: str | None = Query(None, max_length=200)) -> SpectrumCoadd:
    """Binned inverse-variance co-add of the already measured exposures (per detector), with the date range and time windows."""
    if mjd_min is not None and mjd_max is not None and mjd_min > mjd_max:
        raise HTTPException(422, "mjd_min must not exceed mjd_max.")
    aids = [aid]
    if extra:
        more = [s.strip() for s in extra.split(",") if s.strip()]
        if len(more) + 1 > MAX_SPECTRUM_ANALYSES or any(not re.fullmatch(r"[0-9a-f]{16}", s) for s in more):
            raise HTTPException(422, f"Give at most {MAX_SPECTRUM_ANALYSES - 1} further analysis ids (16 hex characters).")
        aids += [s for s in more if s != aid]
    _refuse_display_only(_api()._get(aid))
    sp0, pts = _spectrum_points(aid)
    pts = list(pts)          # the analysis keeps its own list; we never extend it
    seen = {p["obs_id"] for p in pts}
    for other in aids[1:]:
        spo, po = _spectrum_points(other)
        if abs(spo["ra"] - sp0["ra"]) > 1e-9 or abs(spo["dec"] - sp0["dec"]) > 1e-9:
            raise HTTPException(422, "All analyses must be of the same position.")
        for p in po:
            if p["obs_id"] not in seen:
                seen.add(p["obs_id"])
                pts.append(p)
    try:
        res = spectrum_coadd.coadd(pts, bin_um, mjd_min, mjd_max)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    wins = spectrum_coadd.time_windows([p for p in pts if p.get("usable") and p.get("measured")], gap_days)
    used = [p for p in pts if p["obs_id"] in {o for b in res["bins"] for o in b["obs_ids"]}]
    notice = ("CO-ADD OF MEASUREMENTS TAKEN AT DIFFERENT TIMES"
              + (f" ({res['date_min']} to {res['date_max']})" if res["date_min"] else "")
              + ". A variable star's spectrum is not a snapshot: choose a narrow time window to limit the mixing. Exploratory display, not a calibrated spectrum.")
    return SpectrumCoadd(
        analysis_ids=aids, detectors=sorted({p["detector"] for p in pts}), ra=sp0["ra"], dec=sp0["dec"],
        bins=[SpectrumBin(**b) for b in res["bins"]], n_empty_bins=res["n_empty_bins"], n_used=res["n_used"], n_input=res["n_input"],
        excluded=[Excluded(**e) for e in res["excluded"]], mjd_min=res["mjd_min"], mjd_max=res["mjd_max"], date_min=res["date_min"],
        date_max=res["date_max"], weights=res["weights"], bin_um_requested=bin_um, window_requested=[mjd_min, mjd_max],
        windows=[TimeWindow(**w) for w in wins], releases=sorted({p["release"] for p in used if p.get("release")}),
        dois=sorted({p["doi"] for p in used if p.get("doi")}), aperture_radius_px=sp0["aperture_radius_px"], sky_annulus_px=list(sp0["sky_annulus_px"]),
        units=sp0["units"], is_snapshot=False, notice=notice)

# ---- one co-added image per detector (display only) ------------------------------------------------------------------------------
MAX_COADD_EPOCHS = 24


def _stored_epochs_of(r: dict, detector: int) -> list:
    """Epochs of another detector of the same position whose cutouts are already stored here (never downloaded by this call); loaded once per analysis."""
    cache = r.setdefault("_coadd_extra", {})
    if detector not in cache:
        eps = []
        try:
            size = float((r.get("config") or {}).get("cutout_size_deg") or cutouts.DEFAULT_SIZE_DEG)
            if "_coadd_listing" not in r:       # one listing per analysis, not one per detector
                r["_coadd_listing"] = archive.query(r["ra"], r["dec"]).get("observations", [])
            for o in r["_coadd_listing"]:
                if o["detector"] == f"SPHEREx-D{detector}" and cutouts.is_cached(o["access_url"], r["ra"], r["dec"], size):
                    path = cutouts.fetch(o["access_url"], r["ra"], r["dec"], size, offline=True)["path"]
                    eps.append(quality.load(path, o["obs_id"], r["ra"], r["dec"]))
        except Exception:      # a missing listing or file only means that this detector has nothing stored here
            eps = []
            r.setdefault("_coadd_listing", [])
        cache[detector] = eps
    return cache[detector]


def _coadd_epochs(r: dict, detector: int) -> list:
    """The usable epochs of one detector (loaded by the analysis, else already stored here), at most MAX_COADD_EPOCHS spread evenly in time."""
    loaded = [e for e in r["_epochs"] if int(e.detector) == detector]
    eps = sorted((e for e in (loaded or _stored_epochs_of(r, detector)) if e.usable), key=lambda e: e.mjd)
    if len(eps) > MAX_COADD_EPOCHS:
        idx = np.linspace(0, len(eps) - 1, MAX_COADD_EPOCHS).round().astype(int)
        eps = [eps[i] for i in sorted(set(idx.tolist()))]
    return eps


@router.get("/{aid}/detector_coadds")
def detector_coadds(aid: str = AID) -> dict:
    """Which detectors have a median image, and from how many usable epochs; the others are listed with the reason. Display only; nothing here is a measurement."""
    r = _api()._get(aid)
    _refuse_display_only(r)
    loaded = {int(e.detector) for e in r["_epochs"]}
    items = [{"detector": d, "n_epochs": len(_coadd_epochs(r, d))} for d in range(1, 7)]
    shown = [i for i in items if i["n_epochs"] >= 2]
    others = [{**i, "reason": ("only one usable epoch" if i["n_epochs"] == 1 else "no usable epoch" if i["detector"] in loaded
                               else "no stored epochs: this analysis loaded the exposures of another detector, and none of this one is stored here")} for i in items if i["n_epochs"] < 2]
    return {"detectors": shown, "others": others,
            "note": "Median of the usable epochs of one detector, each moved onto the grid of the first one with the comparison's own reprojection. "
                    "The epochs differ in wavelength, so this image shows what is there at every wavelength (the stars), not a brightness at one wavelength."}


@router.get("/{aid}/detector_coadd.png")
def detector_coadd_image(aid: str = AID, detector: int = Query(..., ge=1, le=6)) -> Response:
    """The median image of the usable epochs of one detector, drawn like the epoch images, with the target ring."""
    r = _api()._get(aid)
    _refuse_display_only(r)
    eps = _coadd_epochs(r, detector)
    if len(eps) < 2:
        raise HTTPException(422, f"Detector {detector} has fewer than two usable epochs in this analysis, so there is nothing to co-add.")
    for e in eps:
        if e.image.size > MAX_GRID_PIXELS:
            raise HTTPException(413, f"Epoch {e.obs_id} has {e.image.size} pixels; the limit is {MAX_GRID_PIXELS}.")
    ref = eps[0]
    layers, _ = _layers(eps, ref)
    stack = np.stack([np.where(L.bad, np.nan, L.image) for L in layers])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)       # nanmedian of an all-NaN pixel
        med = np.nanmedian(stack, axis=0)
    valid = np.isfinite(med)
    if not valid.any():
        raise HTTPException(422, "No pixel is valid in any of the epochs of this detector.")
    lo, hi = render.stretch_limits(med)
    return Response(render.epoch_png(med, ~valid, ref.x, ref.y, (lo, hi)), media_type="image/png")

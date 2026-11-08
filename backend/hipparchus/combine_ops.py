"""Pixel arithmetic behind the EXPLORATORY image-combination view (sum / mean / difference / significance).

Nothing here is a measurement. The only path that produces measurements and claims is compare.compare() on a pair that passes
compare.compatibility(); this module only gives a person a quick look at several epochs on one pixel grid.

Maths. Every layer i holds an image v_i, a variance s_i (both on one common grid) and a boolean map bad_i. A pixel is VALID in layer i when it is not
bad and v_i is finite. With weights "ivar" the pixel must also have a finite s_i > 0. Let U be the set of layers valid at a pixel, n = |U|.

    mean         m = (1/n) sum_U v_i                     var = (1/n^2) sum_U s_i
    sum, ivar    c = sum_U w_i v_i / sum_U w_i, w_i = 1/s_i   var = 1 / sum_U w_i          (the co-add: same units as one image)
    sum, none    t = sum_U v_i                           var = sum_U s_i                    (plain total, units of n images)
    difference   d = (v_A - b_A) - (v_B - b_B)           var = s_A + s_B                    (two layers, valid only where both are)
    significance z = d / sqrt(var)                                                          (only where var > 0)

b_X is the median of layer X over its valid pixels when background == "median" (the zodiacal model is already removed, but each epoch keeps a small
sky offset), and 0 when background == "none". A pixel that is invalid in a required layer is NaN in the result; the validity map n_used counts the
layers that contributed to every pixel, so a reader sees exactly where each result rests on fewer images.

Pipeline stage: EXPLAIN (exploratory view only, no measurement).
Inputs : layers (value, variance, bad mask) on one common grid.
Outputs: combined value, variance and significance maps.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

OPS = ("sum", "mean", "difference", "significance")
WEIGHTS = ("auto", "ivar", "none")
BACKGROUNDS = ("none", "median")


class CombineError(ValueError):
    """A request the combination refuses (wrong number of layers, shapes that differ, unknown option)."""


# One input image with its variance and a mask of pixels that must not be used.
@dataclass
class Layer:
    image: np.ndarray
    variance: np.ndarray
    bad: np.ndarray                       # True where the pixel must not be used (flagged, outside the footprint, ...)
    excluded: dict = field(default_factory=dict)   # counts by reason, filled by the caller for the report


# The result of a combination: the image, its variance and a record of how it was made.
@dataclass
class Combined:
    op: str
    weights_used: str                     # "ivar", "none" or "n/a" (difference/significance/mean)
    background: str
    result: np.ndarray                    # NaN where invalid
    variance: np.ndarray                  # NaN where unknown
    n_used: np.ndarray                    # int, layers that contributed to each pixel
    valid: np.ndarray                     # bool: result is finite
    background_levels: list[float]
    notes: list[str]


def robust_sigma(values) -> float | None:
    """1.4826 x the median absolute deviation of the finite values (a scatter that a few bright pixels do not inflate)."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return None
    return float(1.4826 * np.median(np.abs(v - np.median(v))))


# Mask of pixels that can be used: not flagged, finite, and with a positive variance when one is needed.
def layer_valid(layer: Layer, need_variance: bool) -> np.ndarray:
    ok = ~layer.bad & np.isfinite(layer.image)
    if need_variance:
        ok &= np.isfinite(layer.variance) & (layer.variance > 0)
    return ok


# Combines the layers by the chosen operation, weighting and background handling.
def combine(layers: list[Layer], op: str, weights: str = "auto", background: str = "median", min_valid: int = 1) -> Combined:
    if op not in OPS:
        raise CombineError(f"unknown operation {op!r}; use one of {', '.join(OPS)}")
    if weights not in WEIGHTS or background not in BACKGROUNDS:
        raise CombineError("unknown weights or background option")
    if not layers:
        raise CombineError("no images to combine")
    shape = layers[0].image.shape
    for L in layers:
        if L.image.shape != shape or L.variance.shape != shape or L.bad.shape != shape:
            raise CombineError("all layers must share one pixel grid")
    n_layers = len(layers)
    notes: list[str] = []
    if op in ("difference", "significance"):
        if n_layers != 2:
            raise CombineError(f"{op} needs exactly two epochs (A - B), not {n_layers}")
    elif n_layers < 2:
        raise CombineError(f"{op} needs at least two epochs")
    if not 1 <= min_valid <= n_layers:
        raise CombineError("min_valid must be between 1 and the number of epochs")

    if op in ("difference", "significance"):
        a, b = layers
        va, vb = layer_valid(a, False), layer_valid(b, False)
        levels = [0.0, 0.0]
        if background == "median":
            levels = [float(np.median(a.image[va])) if va.any() else float("nan"),
                      float(np.median(b.image[vb])) if vb.any() else float("nan")]
            if not all(np.isfinite(levels)):
                levels = [0.0, 0.0]
                notes.append("a layer has no valid pixel, so no background level could be removed")
        both = va & vb
        d = np.where(both, (a.image - levels[0]) - (b.image - levels[1]), np.nan)
        var = np.where(both & np.isfinite(a.variance) & np.isfinite(b.variance), a.variance + b.variance, np.nan)
        n_used = va.astype(int) + vb.astype(int)
        if op == "difference":
            res = d
        else:
            # We divide only where the combined variance is positive; elsewhere the significance is undefined, not zero.
            ok = np.isfinite(d) & np.isfinite(var) & (var > 0)
            res = np.where(ok, d / np.sqrt(np.where(ok, var, 1.0)), np.nan)
        return Combined(op, "n/a", background, res, var, n_used, np.isfinite(res), levels, notes)

    use_w = weights
    if op == "mean":
        use_w = "none"
    elif weights == "auto":
        # We weight by inverse variance only when every pixel that is otherwise usable has a usable variance.
        usable = [layer_valid(L, False) for L in layers]
        withvar = [layer_valid(L, True) for L in layers]
        use_w = "ivar" if all(np.array_equal(u, w) for u, w in zip(usable, withvar)) else "none"
        if use_w == "none":
            notes.append("some pixels have no usable variance, so the co-add is the plain sum")
    need_var = use_w == "ivar"
    valid = np.stack([layer_valid(L, need_var) for L in layers])          # (n, ny, nx)
    img = np.stack([np.where(valid[i], layers[i].image, 0.0) for i in range(n_layers)])
    var = np.stack([np.where(valid[i] & np.isfinite(layers[i].variance), layers[i].variance, np.nan) for i in range(n_layers)])
    n_used = valid.sum(axis=0)
    enough = n_used >= min_valid
    safe_n = np.where(enough, n_used, 1)
    var0 = np.where(valid, var, 0.0)
    var_known = ~np.any(valid & ~np.isfinite(var), axis=0)               # one unknown variance makes the sum's variance unknown
    if op == "mean":
        res = img.sum(axis=0) / safe_n
        res_var = var0.sum(axis=0) / safe_n ** 2
    elif use_w == "ivar":
        w = np.where(valid, 1.0 / np.where(valid, var, 1.0), 0.0)
        sw = w.sum(axis=0)
        sw_safe = np.where(sw > 0, sw, 1.0)
        res = (w * img).sum(axis=0) / sw_safe
        res_var = 1.0 / sw_safe
    else:
        res = img.sum(axis=0)
        res_var = var0.sum(axis=0)
    res = np.where(enough, res, np.nan)
    res_var = np.where(enough & var_known, res_var, np.nan)
    return Combined(op, use_w if op == "sum" else "n/a", background, res, res_var, n_used.astype(int), np.isfinite(res), [], notes)


def summary_stats(c: Combined) -> dict:
    """n pixels, valid fraction and robust scatter of the result (for significance, of z: about 1 for noise alone)."""
    n = int(c.result.size)
    vals = c.result[c.valid]
    out = {"n_pixels": n, "n_valid": int(c.valid.sum()), "valid_fraction": float(c.valid.sum() / n) if n else 0.0,
           "median": float(np.median(vals)) if vals.size else None, "robust_sigma": robust_sigma(vals),
           "min": float(vals.min()) if vals.size else None, "max": float(vals.max()) if vals.size else None}
    if c.op == "significance":
        out["max_abs_z"] = float(np.max(np.abs(vals))) if vals.size else None
    return out

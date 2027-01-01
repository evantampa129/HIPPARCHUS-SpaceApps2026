"""EXPERIMENTAL: independent evaluation of a detection table against an independent truth table (M1 infrastructure).

Pipeline stage: VERIFY (independent scoring of detections against injected truth).
Inputs : a detection table and an independent truth table.
Outputs: matched/unmatched counts, completeness and false-positive tables for synthetic injections.

INDEPENDENCE. This module imports NOTHING from the detector or the photometry code (a test inspects the imports). It only
sees two tables handed in by the caller: the detections (what the detector under test reported) and the truth (what was
injected). A detection table that carries truth columns is refused, so a detector cannot leak the answer into its output.

SYNTHETIC. Every number computed from synthetic injections is a property of that synthetic experiment. It is NOT a
real-sky completeness or false-positive rate and must not be quoted as one.

Tables are lists of dicts (plain Python; no pandas):
  images:      image_id, unit, area (any consistent unit; e.g. arcmin^2 or pixels), optional width, height (pixels)
  truth:       truth_id, image_id, x, y, snr (injected S/N on the stated axis), optional flags (list/str)
  detections:  det_id, image_id, x, y, optional snr (the detector's own, not used for truth)
``unit`` is the explicit independent unit (e.g. host epoch) over which the cluster bootstrap and the design effect are
computed; it must be declared for every image, and the unit of a truth row is that of its image.

What we compute: one-to-one matching within a stated radius (greedy on distance, ties broken by truth_id then det_id, so the
result does not depend on row order), completeness in bins of the stated S/N axis with three intervals (Clopper-Pearson
assuming independence, design-effect-corrected Clopper-Pearson, cluster bootstrap over units), and false-positive counts
per image and per area (exact Poisson/Garwood interval on the pooled rate).
"""

from __future__ import annotations

import math

import numpy as np
from scipy import stats
from scipy.optimize import linear_sum_assignment

# Keys that may exist only in the truth table; a detection row carrying one of them is a leak.
LEAK_KEYS = frozenset({"truth_id", "injected", "is_injected", "injected_snr", "injected_flux", "true_x", "true_y",
                       "true_snr", "true_flux", "truth", "is_true", "matched_truth"})
DEFAULT_EDGE_PX = 10.0


# ------------------------------------------------------------------------------------------------ intervals

def clopper_pearson(k: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    """Exact binomial interval (independent trials assumed). Empty input gives (nan, nan), never a silent 0/1."""
    if n < 0 or k < 0 or k > n:
        raise ValueError("need 0 <= k <= n")
    if n == 0:
        return float("nan"), float("nan")
    a = (1.0 - conf) / 2.0
    lo = 0.0 if k == 0 else float(stats.beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1.0 - a, k + 1, n - k))
    return lo, hi


def poisson_interval(k: int, exposure: float, conf: float = 0.95) -> tuple[float, float]:
    """Exact (Garwood) interval for a Poisson rate k / exposure."""
    if exposure <= 0:
        raise ValueError("exposure must be positive")
    a = (1.0 - conf) / 2.0
    lo = 0.0 if k == 0 else float(stats.chi2.ppf(a, 2 * k)) / 2.0
    hi = float(stats.chi2.ppf(1.0 - a, 2 * k + 2)) / 2.0
    return lo / exposure, hi / exposure


def design_effect(detected, units) -> float:
    """Variance of the unit-total estimator of a proportion over the binomial variance, units = the independent unit.

    NaN if fewer than 2 units or the proportion is 0 or 1 (the estimate is then undefined, and we say so)."""
    d = np.asarray(detected, float)
    u = np.asarray(units)
    labs = sorted(set(u.tolist()))
    tot = np.array([d[u == lab].sum() for lab in labs])
    nn = np.array([(u == lab).sum() for lab in labs], float)
    m, n = len(labs), nn.sum()
    pbar = tot.sum() / n if n else float("nan")
    if m < 2 or not 0.0 < pbar < 1.0:
        return float("nan")
    v = m / (m - 1) * float(((tot - pbar * nn) ** 2).sum()) / n ** 2
    return float(v / (pbar * (1.0 - pbar) / n))


def effective_cp(k: int, n: int, deff: float, conf: float = 0.95) -> tuple[float, float]:
    """Clopper-Pearson on the effective sample n / max(deff, 1), keeping the observed proportion."""
    if n <= 0:
        return float("nan"), float("nan")
    f = 1.0 / max(deff if np.isfinite(deff) else 1.0, 1.0)
    n_e, k_e = n * f, k * f
    a = (1 - conf) / 2
    lo = 0.0 if k_e <= 0 else float(stats.beta.ppf(a, k_e, n_e - k_e + 1))
    hi = 1.0 if k_e >= n_e else float(stats.beta.ppf(1 - a, k_e + 1, n_e - k_e))
    return lo, hi


def cluster_bootstrap_interval(detected, units, n_boot: int = 2000, seed: int = 0, conf: float = 0.95):
    """Percentile interval of the pooled proportion, resampling whole units with replacement (deterministic for a seed).

    Returns None when there are fewer than 2 units: with one unit a cluster bootstrap has nothing to resample."""
    d = np.asarray(detected, float)
    u = np.asarray(units)
    labs = sorted(set(u.tolist()))
    if len(labs) < 2:
        return None
    k_u = np.array([d[u == lab].sum() for lab in labs])
    n_u = np.array([(u == lab).sum() for lab in labs], float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(labs), size=(n_boot, len(labs)))
    num, den = k_u[idx].sum(axis=1), n_u[idx].sum(axis=1)
    p = num / den
    a = 100 * (1 - conf) / 2
    return [float(np.percentile(p, a)), float(np.percentile(p, 100 - a))]


# ------------------------------------------------------------------------------------------------ validation

# Turn a flags field (empty, delimited string or list) into a set of flag names.
def _flags(v) -> frozenset:
    if v is None or v == "":
        return frozenset()
    if isinstance(v, str):
        return frozenset(s for s in v.replace(",", " ").split() if s)
    return frozenset(str(s) for s in v)


# Convert a value to a finite float, or raise an error that names what it was.
def _finite(v, what: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} is not a number: {v!r}") from None
    if not math.isfinite(f):
        raise ValueError(f"{what} is NaN or inf")
    return f


def validate_tables(images, truth, detections, *, unit_key: str | None) -> dict:
    """Refuse silently-wrong inputs. Returns normalised copies keyed by id."""
    if not unit_key:
        raise ValueError("the independent unit must be declared (unit_key=...)")
    img = {}
    for r in images:
        for k in ("image_id", unit_key, "area"):
            if k not in r or r[k] is None:
                raise ValueError(f"image row lacks {k!r}: {r}")
        if r["image_id"] in img:
            raise ValueError(f"duplicate image_id {r['image_id']!r}")
        area = _finite(r["area"], "image area")
        if area <= 0:
            raise ValueError("image area must be positive")
        img[r["image_id"]] = {"unit": r[unit_key], "area": area,
                              "width": None if r.get("width") is None else _finite(r["width"], "width"),
                              "height": None if r.get("height") is None else _finite(r["height"], "height")}
    if not img:
        raise ValueError("no images: the area and the units are undefined")
    tr, seen = [], set()
    for r in truth:
        for k in ("truth_id", "image_id", "x", "y", "snr"):
            if k not in r or r[k] is None:
                raise ValueError(f"truth row lacks {k!r}: {r}")
        if r["truth_id"] in seen:
            raise ValueError(f"duplicate truth_id {r['truth_id']!r}")
        seen.add(r["truth_id"])
        if r["image_id"] not in img:
            raise ValueError(f"truth {r['truth_id']!r} refers to an unknown image {r['image_id']!r}")
        tr.append({"id": r["truth_id"], "image": r["image_id"], "x": _finite(r["x"], "truth x"),
                   "y": _finite(r["y"], "truth y"), "snr": _finite(r["snr"], "truth snr"),
                   "flags": _flags(r.get("flags")), "unit": img[r["image_id"]]["unit"]})
    de, seen = [], set()
    for r in detections:
        leak = sorted(LEAK_KEYS & set(r))
        if leak:
            raise ValueError(f"detection row carries truth columns {leak}: the truth leaks into the detections")
        for k in ("det_id", "image_id", "x", "y"):
            if k not in r or r[k] is None:
                raise ValueError(f"detection row lacks {k!r}: {r}")
        if r["det_id"] in seen:
            raise ValueError(f"duplicate det_id {r['det_id']!r}")
        seen.add(r["det_id"])
        if r["image_id"] not in img:
            raise ValueError(f"detection {r['det_id']!r} refers to an unknown image {r['image_id']!r}")
        de.append({"id": r["det_id"], "image": r["image_id"], "x": _finite(r["x"], "det x"), "y": _finite(r["y"], "det y")})
    return {"images": img, "truth": tr, "dets": de}


# ------------------------------------------------------------------------------------------------ matching

def match(truth: list[dict], dets: list[dict], radius: float) -> dict:
    """One-to-one matching inside one stated radius, per image. Candidate pairs are sorted by (distance, truth id, det id)
    and accepted greedily while both members are free, so the result does not depend on the order of the rows.
    Returns {truth id: det id}."""
    if not radius > 0:
        raise ValueError("match radius must be positive")
    by_img: dict = {}
    for d in dets:
        by_img.setdefault(d["image"], []).append(d)
    cand = []
    for t in truth:
        for d in by_img.get(t["image"], ()):
            dist = math.hypot(t["x"] - d["x"], t["y"] - d["y"])
            if dist <= radius:
                cand.append((dist, str(t["id"]), str(d["id"]), t["id"], d["id"]))
    cand.sort(key=lambda c: c[:3])
    used_t, used_d, out = set(), set(), {}
    for _, _, _, tid, did in cand:
        if tid in used_t or did in used_d:
            continue
        used_t.add(tid)
        used_d.add(did)
        out[tid] = did
    return out


def match_optimal(truth: list[dict], dets: list[dict], radius: float) -> dict:
    """Candidate: maximise in-radius matches, then minimise total distance independently per image."""
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("match radius must be finite and positive")
    by_truth, by_det = {}, {}
    for row in truth:
        by_truth.setdefault(row["image"], []).append(row)
    for row in dets:
        by_det.setdefault(row["image"], []).append(row)
    out = {}

    # Matching key of a row: its id together with the id's type, so 1 and "1" stay different.
    def key(row):
        return str(row["id"]), type(row["id"]).__qualname__

    for image, targets in by_truth.items():
        detections = by_det.get(image, ())
        if not detections:
            continue
        targets = sorted(targets, key=key)
        detections = sorted(detections, key=key)
        n, m = len(targets), len(detections)
        xy_t = np.array([(t["x"], t["y"]) for t in targets], float)
        xy_d = np.array([(d["x"], d["y"]) for d in detections], float)
        dist = np.hypot(xy_t[:, None, 0] - xy_d[None, :, 0], xy_t[:, None, 1] - xy_d[None, :, 1])
        # We give each truth a possible dummy assignment. Its penalty exceeds the cost of all real links combined.
        weights = np.full((n, m + n), n + 1.0)
        real = weights[:, :m]
        real.fill(np.inf)
        np.divide(dist, radius, out=real, where=dist <= radius)
        rows, cols = linear_sum_assignment(weights)
        out.update((targets[i]["id"], detections[j]["id"]) for i, j in zip(rows, cols) if j < m)
    return out


# ------------------------------------------------------------------------------------------------ evaluation

def evaluate(images, truth, detections, *, unit_key: str | None, radius: float, snr_edges, exclude_flags=("masked",),
             edge_px: float = DEFAULT_EDGE_PX, n_boot: int = 2000, seed: int = 0, conf: float = 0.95,
             matching: str = "greedy") -> dict:
    """Completeness vs the stated S/N axis (bins [e_i, e_i+1)), false positives per image and area, with all intervals.

    ``exclude_flags``: truths carrying such a flag leave the completeness denominators (they still take part in matching,
    so a detection on them is not counted as a false positive) and are counted under ``excluded``. Strata ``edge`` (within
    ``edge_px`` of the image border; needs width/height) and ``blend`` (another truth within 2 * radius in the same image)
    are reported separately from the pooled bins. Nothing here is a real-sky rate."""
    edges = [float(e) for e in snr_edges]
    if len(edges) < 2 or any(b <= a for a, b in zip(edges[:-1], edges[1:])):
        raise ValueError("snr_edges must be strictly increasing with at least 2 entries")
    t = validate_tables(images, truth, detections, unit_key=unit_key)
    imgs, tr, dets = t["images"], t["truth"], t["dets"]
    if matching == "greedy":
        mt = match(tr, dets, radius)
        match_rule = "greedy one-to-one, (distance, truth_id, det_id)"
    elif matching == "optimal":
        mt = match_optimal(tr, dets, radius)
        match_rule = "maximum-cardinality one-to-one, then minimum total distance"
    else:
        raise ValueError("matching must be 'greedy' or 'optimal'")

    # We mark blends before looking at the detections, from the truth geometry alone.
    by_img: dict = {}
    for r in tr:
        by_img.setdefault(r["image"], []).append(r)
    for r in tr:
        r["blend"] = any(o is not r and math.hypot(o["x"] - r["x"], o["y"] - r["y"]) <= 2.0 * radius
                         for o in by_img[r["image"]])
        im = imgs[r["image"]]
        r["edge"] = bool(im["width"] is not None and im["height"] is not None and
                         (r["x"] < edge_px or r["y"] < edge_px or r["x"] > im["width"] - 1 - edge_px
                          or r["y"] > im["height"] - 1 - edge_px))
        r["found"] = r["id"] in mt
        r["excluded"] = bool(r["flags"] & set(exclude_flags))

    # Count, fraction and exact interval for one group of rows.
    def cell(rows) -> dict:
        n = len(rows)
        if n == 0:
            return {"n": 0, "k": 0, "fraction": None, "cp95_assuming_independence": [None, None]}
        d = [float(r["found"]) for r in rows]
        u = [r["unit"] for r in rows]
        k = int(sum(d))
        cp = clopper_pearson(k, n, conf)
        out = {"n": n, "k": k, "fraction": k / n, "cp95_assuming_independence": list(cp), "n_units": len(set(u))}
        de = design_effect(d, u)
        out["design_effect"] = None if not np.isfinite(de) else de
        out["cp95_design_effect_corrected"] = list(effective_cp(k, n, de, conf)) if len(set(u)) > 1 else None
        bs = cluster_bootstrap_interval(d, u, n_boot, seed, conf)
        out["cluster_bootstrap95_over_units"] = bs
        if bs is None:
            out["cluster_interval_note"] = "fewer than 2 units: no cluster interval exists; the independence-assuming CP is too narrow"
        return out

    kept = [r for r in tr if not r["excluded"]]
    bins = {}
    for a, b in zip(edges[:-1], edges[1:]):
        bins[f"[{a:g},{b:g})"] = cell([r for r in kept if a <= r["snr"] < b])
    outside = sum(1 for r in kept if not (edges[0] <= r["snr"] < edges[-1]))

    matched_det = set(mt.values())
    fp = [d for d in dets if d["id"] not in matched_det]
    per_image = {iid: 0 for iid in imgs}
    for d in fp:
        per_image[d["image"]] += 1
    total_area = float(sum(v["area"] for v in imgs.values()))
    lo, hi = poisson_interval(len(fp), total_area, conf)
    return {
        "label": "SYNTHETIC evaluation; not a real-sky completeness or false-positive rate",
        "unit_key": unit_key,
        "match_radius": float(radius),
        "snr_axis_edges": edges,
        "n_images": len(imgs),
        "n_units": len({v["unit"] for v in imgs.values()}),
        "n_truth": len(tr),
        "n_detections": len(dets),
        "excluded": {"flags": list(exclude_flags), "n": sum(1 for r in tr if r["excluded"])},
        "truth_outside_snr_axis": outside,
        "completeness_by_snr": bins,
        "completeness_pooled": cell(kept),
        "strata": {
            "edge": cell([r for r in kept if r["edge"]]),
            "interior": cell([r for r in kept if not r["edge"]]),
            "blend": cell([r for r in kept if r["blend"]]),
            "isolated": cell([r for r in kept if not r["blend"]]),
        },
        "false_positives": {
            "n": len(fp),
            "per_image": per_image,
            "mean_per_image": len(fp) / len(imgs),
            "total_area": total_area,
            "rate_per_area": len(fp) / total_area,
            "rate_per_area_poisson95": [lo, hi],
            "ids": sorted(str(d["id"]) for d in fp),
        },
        "matching": {"n_matched": len(mt), "n_missed_truth": len(tr) - len(mt), "rule": match_rule},
    }

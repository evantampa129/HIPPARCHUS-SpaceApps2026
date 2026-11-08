"""EXPERIMENTAL: complete, detector-independent validation workflow for a detection table (M1 stays EXPERIMENTAL).

Pipeline stage: CHALLENGE (detector-independent validation workflow).
Inputs : detection and truth tables plus a block key.
Outputs: block-level completeness and false-positive intervals with their caveats.

Method reference: resampling whole blocks follows the block bootstrap of Kunsch (1989, Ann. Stat. 17, 1217, doi:10.1214/aos/1176347265).

INDEPENDENCE. This module imports only math, numpy, scipy and hipparchus.m1_evaluation (which itself imports nothing of the
detector); a test inspects the imports. It sees tables, never a detector, never an image. A detection row that carries a truth
column is refused by m1_evaluation.validate_tables.

The independent unit is the BLOCK (a field: images of one field share sky, background structure, noise level and PSF), declared
by the caller as ``unit_key``. Every interval below is either exact (Clopper-Pearson, Garwood) or resamples whole blocks; the
independence-assuming intervals are labelled as too narrow when blocks are few.

Tables (lists of dicts, plain Python):
  images:      image_id, <unit_key>, area, optional width, height, and any numeric/categorical covariates the caller wants to
               stratify on (e.g. bkg_level, epochs_missing_fraction): passed in ``covariates``
  truth:       truth_id, image_id, x, y, snr, optional flags
  detections:  det_id, image_id, x, y

Everything computed from synthetic injections is a property of that synthetic experiment, never a real-sky rate.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import optimize, stats

from hipparchus import m1_evaluation as E

ORIGIN = "SYNTHETIC; not a real-sky completeness, precision or false-positive rate"


# ---------------------------------------------------------------------------------------------- helpers

# Match detections to truth and mark each truth row as found and each detection as matched.
def _units_table(images, truth, detections, unit_key, radius):
    t = E.validate_tables(images, truth, detections, unit_key=unit_key)
    mt = E.match(t["truth"], t["dets"], radius)
    for r in t["truth"]:
        r["found"] = r["id"] in mt
    matched_det = set(mt.values())
    for d in t["dets"]:
        d["matched"] = d["id"] in matched_det
    return t, mt


# Exact (Clopper-Pearson) interval for k found out of n, as a list.
def _wilson_free_interval(k, n):
    lo, hi = E.clopper_pearson(k, n)
    return [lo, hi]


# Block-bootstrap estimate of a proportion with its interval.
def _prop(rows_flag, rows_unit, n_boot, seed):
    d = [float(x) for x in rows_flag]
    n = len(d)
    k = int(sum(d))
    out = {"k": k, "n": n, "fraction": (k / n) if n else None, "cp95_assuming_independence": _wilson_free_interval(k, n),
           "n_blocks": len(set(rows_unit))}
    if n and len(set(rows_unit)) > 1:
        de = E.design_effect(d, rows_unit)
        out["design_effect"] = None if not np.isfinite(de) else de
        out["cp95_design_effect_corrected"] = list(E.effective_cp(k, n, de))
        out["cluster_bootstrap95_over_blocks"] = E.cluster_bootstrap_interval(d, rows_unit, n_boot, seed)
    else:
        out["cluster_bootstrap95_over_blocks"] = None
        out["note"] = "fewer than 2 blocks: no block-level interval exists; the exact interval assumes independent trials and is too narrow"
    return out


def block_bootstrap_statistic(blocks: list, stat, n_boot: int = 500, seed: int = 0, conf: float = 0.95):
    """Percentile interval of stat(list of resampled blocks), where blocks is a list of per-block payloads. Deterministic."""
    if len(blocks) < 2:
        return None
    rng = np.random.default_rng(seed)
    vals = []
    # We resample whole blocks with replacement, because trials inside one block share exposures and are not independent.
    for _ in range(n_boot):
        idx = rng.integers(0, len(blocks), len(blocks))
        v = stat([blocks[i] for i in idx])
        if v is not None and np.isfinite(v):
            vals.append(v)
    if len(vals) < max(20, n_boot // 5):
        return None
    a = 100 * (1 - conf) / 2
    return [float(np.percentile(vals, a)), float(np.percentile(vals, 100 - a))]


def logistic_snr_fit(snr, found):
    """Detection probability p(snr) = 1 / (1 + exp(-(snr - s50) / w)) by maximum likelihood. Returns (s50, w) or None if the data
    do not constrain it (all found, none found, or a failed optimisation): we never return a number we cannot defend."""
    s, f = np.asarray(snr, float), np.asarray(found, float)
    if len(s) < 20 or f.min() == f.max():
        return None

    # Negative log-likelihood of the logistic detection curve for parameters p.
    def nll(p):
        z = (s - p[0]) / max(abs(p[1]), 1e-3)
        return float(np.sum(np.logaddexp(0.0, -z) * f + np.logaddexp(0.0, z) * (1 - f)))

    best = None
    # We restart the simplex from three S/N values so that one poor start cannot decide the fit.
    for s0 in (np.median(s), np.quantile(s, 0.25), np.quantile(s, 0.75)):
        r = optimize.minimize(nll, [s0, 1.0], method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-8, "maxiter": 800})
        if best is None or r.fun < best.fun:
            best = r
    if not best.success and best.fun > 1e9:
        return None
    return float(best.x[0]), float(abs(best.x[1]))


def sensitivity_thresholds(truth_rows, n_boot=300, seed=0) -> dict:
    """S/N at 50 % and 90 % completeness from a logistic fit, with a bootstrap over BLOCKS (refit per resample)."""
    snr = [r["snr"] for r in truth_rows]
    found = [r["found"] for r in truth_rows]
    fit = logistic_snr_fit(snr, found)
    if fit is None:
        return {"s50": None, "s90": None, "note": "completeness does not vary across the sampled S/N range: the fit is not constrained"}
    s50, w = fit
    # We invert the logistic curve: p = 0.9 lies at s50 + w*ln(0.9/0.1).
    s90 = s50 + w * math.log(9.0)
    by_block = {}
    for r in truth_rows:
        by_block.setdefault(r["unit"], []).append((r["snr"], r["found"]))
    blocks = list(by_block.values())

    # Build the statistic that gives the SNR at which the fitted detection probability equals q.
    def stat_for(q):
        # Fit the curve to the resampled blocks and return the SNR at probability q.
        def f(bs):
            pts = [p for b in bs for p in b]
            ft = logistic_snr_fit([p[0] for p in pts], [p[1] for p in pts])
            return None if ft is None else ft[0] + ft[1] * math.log(q / (1 - q))
        return f

    return {"s50": s50, "s90": s90, "width": w, "s50_block_bootstrap95": block_bootstrap_statistic(blocks, stat_for(0.5), n_boot, seed),
            "s90_block_bootstrap95": block_bootstrap_statistic(blocks, stat_for(0.9), n_boot, seed + 1),
            "n_bootstrap": n_boot, "model": "logistic in the stated S/N axis; blocks resampled"}


# ---------------------------------------------------------------------------------------------- the workflow

def score_campaign(images, truth, detections, *, unit_key: str, radius: float, snr_edges, covariates=(), exclude_flags=("masked",),
                   fp_halo_factor: float = 3.0, n_boot: int = 1000, seed: int = 0) -> dict:
    """Full validation of one detection table against one truth table. See the module docstring for the table formats.

    Returns completeness/recall (pooled and by S/N), precision, false positives per image and area with a dispersion check,
    sensitivity thresholds, block-level heterogeneity (field independence), stratification by every covariate, and failure modes."""
    base = E.evaluate(images, truth, detections, unit_key=unit_key, radius=radius, snr_edges=snr_edges, exclude_flags=exclude_flags,
                      n_boot=n_boot, seed=seed)
    t, mt = _units_table(images, truth, detections, unit_key, radius)
    tr = [r for r in t["truth"] if not (r["flags"] & set(exclude_flags))]
    imgs = t["images"]
    raw_img = {r["image_id"]: r for r in images}
    out = {"label": ORIGIN, "unit": unit_key, "n_blocks": base["n_units"], "base": base}

    n_det = len(t["dets"])
    n_tp = sum(1 for d in t["dets"] if d["matched"])
    det_unit = [imgs[d["image"]]["unit"] for d in t["dets"]]
    out["recall"] = _prop([r["found"] for r in tr], [r["unit"] for r in tr], n_boot, seed)
    out["precision"] = _prop([d["matched"] for d in t["dets"]], det_unit, n_boot, seed + 1) if n_det else {
        "k": 0, "n": 0, "fraction": None, "note": "no detections: precision undefined"}
    out["precision"]["definition"] = "detections matched one-to-one to a truth source / all detections (false positives include duplicates and halos)"

    # False positives: counts per block (the independent unit), over-dispersion against Poisson, rate per area
    fp = [d for d in t["dets"] if not d["matched"]]
    per_block, area_block = {}, {}
    for iid, im in imgs.items():
        per_block.setdefault(im["unit"], 0)
        area_block[im["unit"]] = area_block.get(im["unit"], 0.0) + im["area"]
    for d in fp:
        per_block[imgs[d["image"]]["unit"]] += 1
    counts = np.array([per_block[b] for b in sorted(per_block)], float)
    areas = np.array([area_block[b] for b in sorted(per_block)], float)
    mean_rate = counts.sum() / areas.sum()
    disp = None
    if len(counts) > 1 and counts.sum() > 0:
        expected = mean_rate * areas
        chi2 = float(np.sum((counts - expected) ** 2 / expected))
        disp = {"pearson_chi2": chi2, "df": len(counts) - 1, "p_value_overdispersion": float(stats.chi2.sf(chi2, len(counts) - 1))}
    blocks_fp = [(c, a) for c, a in zip(counts, areas)]
    out["false_positives"] = {"n": len(fp), "per_image_mean": len(fp) / len(imgs), "rate_per_area": mean_rate,
                              "rate_per_area_poisson95_assuming_independent_images": list(E.poisson_interval(len(fp), float(areas.sum()))),
                              "rate_per_area_block_bootstrap95": block_bootstrap_statistic(
                                  blocks_fp, lambda bs: sum(b[0] for b in bs) / sum(b[1] for b in bs), n_boot, seed + 2),
                              "block_overdispersion_vs_poisson": disp}

    # Sensitivity: S/N at 50 % and 90 % completeness
    out["faint_object_sensitivity"] = sensitivity_thresholds(tr, n_boot=min(n_boot, 300), seed=seed + 3)

    # Field independence: does completeness depend on the block? ANOVA ICC of the 0/1 outcome and Cochran Q across blocks
    by_b = {}
    for r in tr:
        by_b.setdefault(r["unit"], []).append(float(r["found"]))
    out["field_independence"] = _heterogeneity(by_b)

    # Observational heterogeneity: stratify by every declared covariate (terciles for numeric ones, labels otherwise)
    strata = {}
    for cov in covariates:
        vals = {iid: raw_img[iid].get(cov) for iid in imgs}
        if any(v is None for v in vals.values()):
            raise ValueError(f"covariate {cov!r} missing on some images")
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals.values()):
            q = np.quantile(list(vals.values()), [1 / 3, 2 / 3])
            lab = {iid: ("low" if v <= q[0] else "mid" if v <= q[1] else "high") for iid, v in vals.items()}
        else:
            lab = {iid: str(v) for iid, v in vals.items()}
        cell = {}
        for name in sorted(set(lab.values())):
            rows = [r for r in tr if lab[r["image"]] == name]
            cell[name] = {"completeness": _prop([r["found"] for r in rows], [r["unit"] for r in rows], n_boot, seed + 4),
                          "false_positives_per_image": (sum(1 for d in fp if lab[d["image"]] == name)
                                                        / max(1, sum(1 for v in lab.values() if v == name))),
                          "n_images": sum(1 for v in lab.values() if v == name)}
        strata[cov] = {"cells": cell, "high_minus_low_completeness": _stratum_difference(tr, lab, seed + 5)}
    out["observational_heterogeneity"] = strata

    # Failure modes: why truths were missed, what the false positives are
    by_img = {}
    for r in t["truth"]:
        by_img.setdefault(r["image"], []).append(r)
    modes = {"faint_below_axis": 0, "blended": 0, "edge": 0, "other": 0}
    miss = [r for r in tr if not r["found"]]
    for r in miss:
        im = imgs[r["image"]]
        near = any(o is not r and math.hypot(o["x"] - r["x"], o["y"] - r["y"]) <= 2 * radius for o in by_img[r["image"]])
        edge = im["width"] is not None and (r["x"] < E.DEFAULT_EDGE_PX or r["y"] < E.DEFAULT_EDGE_PX
                                            or r["x"] > im["width"] - 1 - E.DEFAULT_EDGE_PX or r["y"] > im["height"] - 1 - E.DEFAULT_EDGE_PX)
        if near:
            modes["blended"] += 1
        elif edge:
            modes["edge"] += 1
        elif r["snr"] < snr_edges[0] + 0.5 * (snr_edges[-1] - snr_edges[0]) / 3:
            modes["faint_below_axis"] += 1
        else:
            modes["other"] += 1
    halo = {"duplicate_or_halo_of_a_truth": 0, "isolated_no_truth_nearby": 0}
    for d in fp:
        close = any(math.hypot(o["x"] - d["x"], o["y"] - d["y"]) <= fp_halo_factor * radius for o in by_img.get(d["image"], []))
        halo["duplicate_or_halo_of_a_truth" if close else "isolated_no_truth_nearby"] += 1
    out["failure_modes"] = {"missed_truths_by_cause": modes, "n_missed": len(miss), "false_positives_by_kind": halo,
                            "note": "causes are assigned in the order blended, edge, faint, other from truth geometry alone"}
    return out


# Spread of the found fraction between blocks: intra-block correlation and leave-one-block-out range.
def _heterogeneity(by_block: dict) -> dict:
    labs = sorted(by_block)
    n_i = np.array([len(by_block[b]) for b in labs], float)
    k_i = np.array([sum(by_block[b]) for b in labs], float)
    N, m = n_i.sum(), len(labs)
    if m < 2 or N == 0:
        return {"n_blocks": m, "note": "fewer than 2 blocks"}
    p = k_i.sum() / N
    out = {"n_blocks": m, "per_block_fraction": {str(b): (float(k / n) if n else None) for b, k, n in zip(labs, k_i, n_i)},
           "min_block_fraction": float(np.min(k_i / n_i)), "max_block_fraction": float(np.max(k_i / n_i))}
    if 0 < p < 1:
        q = float(np.sum((k_i - n_i * p) ** 2 / (n_i * p * (1 - p))))
        out["cochran_q"] = {"q": q, "df": m - 1, "p_value": float(stats.chi2.sf(q, m - 1))}
        # one-way ANOVA estimator of the intraclass correlation of the outcome (block share of the variance)
        msb = float(np.sum(n_i * (k_i / n_i - p) ** 2) / (m - 1))
        msw = float(np.sum(k_i * (1 - k_i / n_i)) / (N - m))
        n0 = (N - np.sum(n_i ** 2) / N) / (m - 1)
        out["icc_anova"] = float(max((msb - msw) / (msb + (n0 - 1) * msw), 0.0)) if msb + (n0 - 1) * msw > 0 else None
        loo = [float((k_i.sum() - k) / (N - n)) for k, n in zip(k_i, n_i) if N - n > 0]
        out["leave_one_block_out_pooled_range"] = [float(min(loo)), float(max(loo))]
    else:
        out["note"] = "pooled completeness is 0 or 1: heterogeneity statistics are undefined"
    return out


# Difference in found fraction between the high and low strata, with a block bootstrap.
def _stratum_difference(tr, lab, seed):
    blocks = {}
    for r in tr:
        blocks.setdefault(r["unit"], []).append((lab[r["image"]], float(r["found"])))
    bl = list(blocks.values())

    # Mean found fraction of the high stratum minus that of the low stratum.
    def diff(bs):
        hi = [f for b in bs for s, f in b if s == "high"]
        lo = [f for b in bs for s, f in b if s == "low"]
        return None if not hi or not lo else float(np.mean(hi) - np.mean(lo))

    return {"value": diff(bl), "block_bootstrap95": block_bootstrap_statistic(bl, diff, 400, seed)}


# ---------------------------------------------------------------------------------------------- leakage

def leakage_checks(dev: dict, test: dict) -> dict:
    """Checks between a development set (where thresholds and settings were chosen) and a test set (where they are scored).

    dev/test: {"blocks": [...], "seeds": [...], "image_hashes": [...], "operating_point_selected_on": [block ids]  (test only)}.
    A failing check means the test result is not independent of the choice of operating point."""
    res = {}

    # Record whether two id lists share any member, and which ones.
    def disjoint(name, a, b):
        both = sorted(set(map(str, a)) & set(map(str, b)))
        res[name] = {"passes": not both, "overlap": both[:20], "n_overlap": len(both)}

    disjoint("block_ids_disjoint", dev["blocks"], test["blocks"])
    disjoint("seeds_disjoint", dev["seeds"], test["seeds"])
    disjoint("image_content_hashes_disjoint", dev["image_hashes"], test["image_hashes"])
    sel = set(map(str, test.get("operating_point_selected_on", [])))
    res["operating_point_selected_only_on_dev_blocks"] = {"passes": sel <= set(map(str, dev["blocks"])),
                                                           "selected_on_test_blocks": sorted(sel - set(map(str, dev["blocks"])))}
    res["all_pass"] = all(v["passes"] for v in res.values())
    return res


def truth_leak_in_detections(detections) -> dict:
    """True if any detection row carries a truth column (the scorer refuses such a table anyway; this reports instead of raising)."""
    leaks = sorted({k for r in detections for k in r if k in E.LEAK_KEYS})
    return {"passes": not leaks, "leaking_columns": leaks}


# ---------------------------------------------------------------------------------------------- object / pair level evidence

def object_level_scores(rows: list[dict], *, conf: float = 0.95, n_boot: int = 2000, seed: int = 0) -> dict:
    """Scores for evidence in which the independent unit is an OBJECT with one outcome.
    rows: {"id", "label": 'positive'|'negative', "flagged": bool|None (None = not evaluable), optional "split"}.
    Non-evaluable objects (no valid comparison) are counted but never scored as a miss or a hit."""
    # We drop non-evaluable objects before scoring so that a missing comparison is never counted as a miss.
    ev = [r for r in rows if r["flagged"] is not None]
    pos = [r for r in ev if r["label"] == "positive"]
    neg = [r for r in ev if r["label"] == "negative"]
    tp = sum(1 for r in pos if r["flagged"])
    fp = sum(1 for r in neg if r["flagged"])
    out = {"n_objects": len(rows), "n_not_evaluable": len(rows) - len(ev), "positives_evaluable": len(pos), "negatives_evaluable": len(neg),
           "recall": {"k": tp, "n": len(pos), "cp95": list(E.clopper_pearson(tp, len(pos), conf))},
           "false_positive_rate": {"k": fp, "n": len(neg), "cp95": list(E.clopper_pearson(fp, len(neg), conf))},
           "precision": {"k": tp, "n": tp + fp, "cp95": list(E.clopper_pearson(tp, tp + fp, conf))} if tp + fp else {"k": 0, "n": 0}}
    return out


def pair_level_false_positive(pairs_by_object: dict, threshold: float, *, n_boot: int = 5000, seed: int = 0) -> dict:
    """Pair-level false-positive rate of controls at |significance| >= threshold, resampling OBJECTS (pairs of one object share
    exposures, so pairs are not independent). pairs_by_object: {object: [significance, ...]}."""
    objs = sorted(pairs_by_object)
    k = np.array([sum(1 for s in pairs_by_object[o] if abs(s) >= threshold) for o in objs], float)
    n = np.array([len(pairs_by_object[o]) for o in objs], float)
    out = {"threshold": threshold, "objects": objs, "k": int(k.sum()), "n": int(n.sum()), "rate": float(k.sum() / n.sum()),
           "cp95_assuming_independent_pairs": list(E.clopper_pearson(int(k.sum()), int(n.sum()))),
           "object_bootstrap95": E.cluster_bootstrap_interval(
               np.concatenate([np.repeat([1.0, 0.0], [int(a), int(b - a)]) for a, b in zip(k, n)]),
               np.concatenate([np.full(int(b), i) for i, b in enumerate(n)]), n_boot, seed),
           "per_object": {o: [int(a), int(b)] for o, a, b in zip(objs, k, n)}}
    allz = np.concatenate([np.asarray(pairs_by_object[o], float) for o in objs])
    out["significance_sd"] = float(allz.std(ddof=1))
    out["significance_robust_sd"] = float(1.4826 * np.median(np.abs(allz - np.median(allz))))
    out["gaussian_expected_rate_at_threshold"] = float(2 * stats.norm.sf(threshold))
    return out

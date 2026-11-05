"""Graph-based association of detections into tracklets (ADV-16, EXPERIMENTAL; linking.link_detections stays the default).

Pipeline stage: Challenge (a second, independent way to build tracklets, to check the first).
Inputs : a Detections table and LinkParams, exactly as for linking.link_detections.
Outputs: a linking.LinkResult with the same Tracklet records.

Method. The candidate-edge graph is the one the default engine builds (rate bound, same exposures excluded, error-scaled gate).
Instead of growing every path by a fit-gated depth-first search, we decide the links by a global assignment at every node:
for node i, each in-edge (h -> i) is matched to at most one out-edge (i -> j) and each out-edge to at most one in-edge, by a
minimum-cost assignment (Hungarian algorithm) on the normalised velocity change of the triple (h, i, j), keeping only triples
that pass the same triple test as the exhaustive mode. Following the chosen links gives chains of edges, which are the
candidate paths. Every chain then goes through the SAME acceptance test as the default engine (weighted fit with the
acceleration prior, chi-square p-value, rate bounds, no trimming) and the same selection step. Nothing is re-attached.

What this does and does not do. It never branches, so it cannot report two paths that share an edge, and a spurious node that
wins an assignment can split a true path in two (the comparison in submission/evidence/graph_association.json measures how
often). It is a comparison method, not a replacement: no claim about a real object rests on it.
"""

from __future__ import annotations

import math
import time

import numpy as np
from scipy.optimize import linear_sum_assignment

from hipparchus import linking as LK

BIG = 1e9


def triple_cost(h, i, js, t_tt, u, sig, p: LK.LinkParams):
    """|H| x |J| normalised velocity change of triples (h -> i -> j); infinite where the triple test of the default engine fails.

    The numerator and the variance are the ones of linking.triple_ok_matrix; we divide instead of comparing with k_triple."""
    xh, yh = LK._tangent(u[i], u[h])
    xj, yj = LK._tangent(u[i], u[js])
    dt1 = (t_tt[i] - t_tt[h]) * 24.0
    dt2 = (t_tt[js] - t_tt[i]) * 24.0
    v1x, v1y = -xh / dt1, -yh / dt1
    v2x, v2y = xj / dt2, yj / dt2
    dv = np.hypot(v2x[None, :] - v1x[:, None], v2y[None, :] - v1y[:, None])
    a, b = dt1[:, None], dt2[None, :]
    sv2 = (sig[h][:, None] / a) ** 2 + (sig[i] * (1 / a + 1 / b)) ** 2 + (sig[js][None, :] / b) ** 2
    sv2 = sv2 + (p.accel_sigma_arcsec_h2 * (a + b) / 2.0) ** 2
    z = dv / np.sqrt(sv2)
    return np.where(z <= p.k_triple, z, np.inf)


def epoch_rank(t_tt, tol_days):
    """Index of each node's epoch among the distinct epochs (times closer than tol_days are one epoch); nodes are in time order."""
    order = np.argsort(t_tt, kind="stable")
    rank = np.zeros(t_tt.size, dtype=np.int64)
    r, last = -1, None
    for k in order:
        if last is None or t_tt[k] - last > tol_days:
            r += 1
            last = t_tt[k]
        rank[k] = r
    return rank


def assign_links(n, src, dst, t_tt, u, sig, p: LK.LinkParams):
    """succ[e] = the out-edge chosen after edge e (or -1), by one minimum-cost assignment per middle node.

    A link that jumps over epochs where the object could have been seen costs `k_triple` more per skipped epoch, so the
    assignment prefers the next epoch and bridges a gap only when nothing fits there."""
    rank = epoch_rank(t_tt, max(p.dt_min_hours / 2.0, p.epoch_tol_s / 3600.0) / 24.0)
    m = src.size
    succ = np.full(m, -1, dtype=np.int64)
    out_ptr = np.searchsorted(src, np.arange(n + 1))
    in_order = np.lexsort((src, dst))
    in_ptr = np.searchsorted(dst[in_order], np.arange(n + 1))
    n_assign = 0
    for i in range(n):
        A = in_order[in_ptr[i]:in_ptr[i + 1]]
        B = np.arange(out_ptr[i], out_ptr[i + 1])
        if A.size == 0 or B.size == 0:
            continue
        z = triple_cost(src[A], i, dst[B], t_tt, u, sig, p)
        if not np.isfinite(z).any():
            continue
        skips = (rank[i] - rank[src[A]] - 1)[:, None] + (rank[dst[B]] - rank[i] - 1)[None, :]
        z = z + p.k_triple * skips
        z = np.where(np.isfinite(z), z, np.inf)
        r, c = linear_sum_assignment(np.where(np.isfinite(z), z, BIG))
        for a, b in zip(r, c):
            if np.isfinite(z[a, b]):
                succ[A[a]] = B[b]
                n_assign += 1
    return succ, n_assign


def chains(src, dst, succ):
    """Node paths (time order) from the chosen links: one per chain of edges that has no chosen predecessor."""
    has_pred = np.zeros(src.size, bool)
    has_pred[succ[succ >= 0]] = True
    out = []
    for e in np.nonzero(~has_pred)[0]:
        path = [int(src[e]), int(dst[e])]
        f = succ[e]
        while f >= 0:
            path.append(int(dst[f]))
            f = succ[f]
        out.append(tuple(path))
    return out


def prune_edges(src, dst, succ):
    """Keep only the edges that take part in a chosen link (as the first or the second edge of it)."""
    keep = np.zeros(src.size, bool)
    chosen = np.nonzero(succ >= 0)[0]
    keep[chosen] = True
    keep[succ[chosen]] = True
    return src[keep], dst[keep]


def link_graph(det: LK.Detections, p: LK.LinkParams, use: str = "prune") -> LK.LinkResult:
    """Same inputs and outputs as linking.link_detections, with the graph assignment in place of the grow search.

    use="chains": the chains of chosen links are the candidate paths (strict, one path per chain).
    use="prune": the assignment only removes edges that no node chose, and the usual grow search runs on what is left."""
    tm = {}
    t0 = time.perf_counter()
    t_tt, u, sig, rep, stat, active, limit = LK._prepare(det, p)
    idx = np.nonzero(active)[0]
    ti, ui, si, ei = t_tt[idx], u[idx], sig[idx], det.exposure_id[idx]
    vi = LK.visit_ids(ti, p.visit_gap_hours)
    s, d = LK.build_edges(ti, ui, si, ei, p)
    tm["edges"] = time.perf_counter() - t0
    res = LK.LinkResult("OK", [], len(det), int(np.sum(rep != np.arange(len(det)))), int(stat.sum()), int(idx.size),
                        int(s.size), 0, 0.0, 0, 0, 0, stationary_ids=sorted(det.det_id[stat].tolist()),
                        stationary_rate_limit_arcsec_h=limit)
    t0 = time.perf_counter()
    succ, n_assigned = assign_links(idx.size, s, d, ti, ui, si, p)
    res.n_triples = int(n_assigned)
    if use == "chains":
        paths = [c for c in chains(s, d, succ) if len(c) >= p.min_detections]
        res.n_paths_counted = float(len(paths))
    else:
        s2, d2 = prune_edges(s, d, succ)
        grown, res.n_expansions = LK.grow_paths(ti, ui, si, s2, d2, p, keep_min=p.min_detections)
        paths = sorted(g for g in grown if len(g) >= p.min_detections)
        res.n_paths_counted = float(len(grown))
    tm["search"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    uniq = {}
    for path in paths:
        r = LK.accept_path(path, ti, ui, si, vi, p)
        if r is not None:
            g = tuple(idx[np.asarray(path)].tolist())
            ids = tuple(det.det_id[list(g)].tolist())
            uniq.setdefault(ids, LK._Accepted(ids, g, r[0], r[1]))
    acc = [uniq[k] for k in sorted(uniq)]
    res.n_paths_fitted, res.n_paths_accepted = len(paths), len(acc)
    res.accepted_paths = [a.det_ids for a in acc]
    dup_of = {}
    for k in np.nonzero(rep != np.arange(len(det)))[0]:
        dup_of.setdefault(int(rep[k]), []).append(str(det.det_id[k]))
    dup_of = {k: sorted(v) for k, v in dup_of.items()}
    visit_all = np.zeros(len(det), int)
    visit_all[idx] = vi
    res.tracklets = [LK._make_tracklet(det, a.path, t_tt, u, dup_of, visit_all, a.fit, a.pv)
                     for a in LK.select_tracklets(acc, p)]
    tm["fit"] = time.perf_counter() - t0
    res.timings_s = tm
    return res

"""DESCRIPTIVE per-place structure of the development field WD 0947+857 for the M2 feasibility assessment.

This is NOT a benchmark and NOT validation: the field was used to build the pipeline. We only re-run the detection
and pair measurement of run_blind_discovery.py (same functions, same settings, cached cutouts, no network, no blank sky,
no Gaia) and keep, for every place, what a null-model design needs to know:

  * the set of valid pairs of each place (can two places share an identical pair set?);
  * how many places are valid in each pair (the resolution of a within-pair rank);
  * the robust scale and median of z per place against its S/N (does an S/N stratum fix the z-scale?);
  * the sign of z by detection origin (detected in a only / b only / both) to look at detect-then-measure selection;
  * (revision 1) for every place, the 95% null range of its robust scale, median and max|z| under unit Gaussian
    per-epoch noise with the place's OWN pair structure (pairs share epochs), so a scale can be compared with sampling
    noise; and the structure of the comparability graph (is comparability transitive inside each connected group?).
  * (revision 2) wider nulls per place (half of the per-epoch variance shared by all epochs of one VISIT; Student-t5
    errors), the scale and median the section-3 noise model predicts (1.41% floor, -0.83% bias), the comparability
    graph restricted to measured comparison pairs, greedy clique partitions and the per-place clique degrees of freedom,
    the matched-control rejection probability on the REAL pair graph of the brightest place with a shared term, and the
    pair-set overlap (Jaccard) of every two places against their angular separation.

Output: submission/benchmark/m2_feasibility_devfield.json. Nothing else is written. All random draws use fixed seeds.
Run from backend/:  python -m scripts.m2_feasibility_devfield
"""

from __future__ import annotations

import itertools
import json
import time
import warnings
from collections import Counter, defaultdict

import numpy as np
from hipparchus import discovery as D
from hipparchus import falsealarm as F
from hipparchus import quality
from hipparchus.cache_io import atomic_write
from hipparchus.compare import DETECTION_SIGMA, compatibility
from hipparchus.protection import is_protected_name
from scripts.run_blind_discovery import MANIFEST, MERGE_ARCSEC, ROOT, visit_ids

# Where the descriptive result file is written.
OUT = ROOT / "submission" / "benchmark" / "m2_feasibility_devfield.json"
# Merge radius in pixels, the same one union_sources uses on the grid of epoch a.
MATCH_PX = 1.5        # the merge radius union_sources uses on a's grid


def union_with_origin(a, b, det_a, det_b):
    """The union_sources() list of run_blind_discovery, plus where each source was detected: 'a_only', 'b_only' or 'both'."""
    ny, nx = a.image.shape
    mapped_b = []
    for s in det_b:
        sky = b.wcs.pixel_to_world_values(s["x"], s["y"])
        mapped_b.append(tuple(float(v) for v in a.wcs.world_to_pixel_values(*sky)) + (s,))
    srcs = []
    for s in det_a:
        # We call a source "both" when a b detection maps within the merge radius of it, as union_sources would merge them.
        both = any(np.hypot(x - s["x"], y - s["y"]) <= MATCH_PX for x, y, _ in mapped_b)
        srcs.append(dict(s, origin="both" if both else "a_only"))
    for x, y, s in mapped_b:
        if D.EDGE_PX <= x <= nx - 1 - D.EDGE_PX and D.EDGE_PX <= y <= ny - 1 - D.EDGE_PX:
            if all(np.hypot(x - t["x"], y - t["y"]) > MATCH_PX for t in srcs):
                srcs.append({"x": x, "y": y, "peak_snr": s["peak_snr"], "n_pix": s["n_pix"], "origin": "b_only"})
    return srcs


FLOOR_S3, BIAS_S3 = 0.0141, -0.0083   # the section-3 floor sqrt(f^2+tau^2) and the median reprojection bias


def _components(adj):
    """Connected components of an undirected adjacency dict."""
    seen, comps = set(), []
    for k in adj:
        if k in seen:
            continue
        stack, comp = [k], set()
        while stack:
            u = stack.pop()
            if u not in comp:
                comp.add(u)
                stack.extend(adj[u] - comp)
        seen |= comp
        comps.append(comp)
    return comps


def greedy_clique_partition(adj, nodes):
    """Number of cliques in a greedy partition of `nodes` (an upper bound on the minimum). We take the node with most
    neighbours left, then add every remaining node adjacent to all members, highest degree first."""
    left, n = set(nodes), 0
    while left:
        u = max(sorted(left), key=lambda x: len(adj[x] & left))
        cl = {u}
        for v in sorted(left - {u}, key=lambda x: (-len(adj[x] & left), x)):
            if cl <= adj[v]:
                cl.add(v)
        left -= cl
        n += 1
    return n


def exact_clique_partition(adj, nodes):
    """Minimum number of cliques partitioning `nodes` (EXACT, by backtracking bounded by the greedy count). Used per
    connected component; the components here have at most a few tens of nodes."""
    order = sorted(nodes, key=lambda u: (-len(adj[u] & set(nodes)), u))
    best = [greedy_clique_partition(adj, nodes)]

    def rec(i, cls):
        if len(cls) >= best[0]:
            return
        if i == len(order):
            best[0] = len(cls)
            return
        u = order[i]
        for cl in cls:                 # put u into an existing clique if it is adjacent to all its members
            if cl <= adj[u]:
                cl.add(u); rec(i + 1, cls); cl.discard(u)
        cls.append({u}); rec(i + 1, cls); cls.pop()
    rec(0, [])
    return best[0]


def clique_dof(adj, nodes):
    """(exact, greedy) degrees of freedom of a clique chi-square on `nodes`: nodes minus cliques, per component of the
    graph restricted to `nodes`."""
    sub = {e: adj[e] & set(nodes) for e in nodes}
    comps = _components(sub)
    return (len(nodes) - sum(exact_clique_partition(sub, c) for c in comps),
            len(nodes) - sum(greedy_clique_partition(sub, c) for c in comps))




# Split calibration-star pairs that share exposures by fit and holdout membership.
def recount_shared_calibration_exposures(coverage: dict) -> dict:
    """Section 3 recount (revision 3): which calibration-star pairs share D1 exposures, by split membership. Reads ONLY
    names, split membership and obs_ids from the archive-coverage file (no photometry); protected stars are skipped."""
    split = coverage["proposed_split"]
    side = {n: "fit" for n in split["fit"]} | {n: "holdout" for n in split["holdout"]}
    out = {"fit-fit": [], "fit-holdout": [], "holdout-holdout": [], "other": []}
    for c in coverage["conflicts"]:
        if is_protected_name(c["a"]) or is_protected_name(c["b"]):
            continue
        key = "-".join(sorted((side.get(c["a"], "x"), side.get(c["b"], "x"))))
        out[key if key in out else "other"].append({"a": c["a"], "b": c["b"], "n_shared_exposures": len(c["shared_exposures"])})
    return out


# Counts and degrees of freedom of a comparability graph: components, cliques and the greedy and exact clique partitions.
def _graph_summary(adj):
    comps = _components(adj)
    nq = sum(greedy_clique_partition(adj, c) for c in comps)
    return {"epochs": len(adj), "edges": sum(len(v) for v in adj.values()) // 2, "components": len(comps),
            "component_sizes": sorted(len(c) for c in comps),
            "components_that_are_cliques": sum(all(len(adj[u] & c) == len(c) - 1 for u in c) for c in comps),
            "dof_one_mean_per_component": len(adj) - len(comps),
            "greedy_clique_partition_cliques": nq, "dof_greedy_clique_partition": len(adj) - nq,
            "dof_exact_clique_partition": clique_dof(adj, list(adj))[0]}


def _wider_nulls(rs, rng, visits, n_draw=20000):
    """95% null ranges of robust scale and median under two wider nulls: (i) half of the unit per-epoch variance is a
    term shared by all epochs of one visit; (ii) Student-t5 errors scaled to unit variance. Pair structure as in data."""
    eps = sorted({r["ep_a"] for r in rs} | {r["ep_b"] for r in rs})
    ix = {e: i for i, e in enumerate(eps)}
    ia = np.array([ix[r["ep_a"]] for r in rs]); ib = np.array([ix[r["ep_b"]] for r in rs])
    vs = sorted({visits[e] for e in eps}); vx = np.array([vs.index(visits[e]) for e in eps])
    out = {"n_visits": len(vs)}
    # We draw the visit term once per visit, so every epoch of a visit carries the same offset.
    e1 = np.sqrt(0.5) * rng.standard_normal((n_draw, len(eps))) + np.sqrt(0.5) * rng.standard_normal((n_draw, len(vs)))[:, vx]
    e2 = rng.standard_t(5, (n_draw, len(eps))) / np.sqrt(5.0 / 3.0)
    for name, e in (("visit_term_half_variance", e1), ("student_t5", e2)):
        zs = (e[:, ib] - e[:, ia]) / np.sqrt(2.0)
        med = np.median(zs, 1); sc = 1.4826 * np.median(np.abs(zs - med[:, None]), 1)
        out[name] = {"null95_robust_scale": [float(np.percentile(sc, 2.5)), float(np.percentile(sc, 97.5))],
                     "null95_median": [float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5))]}
    return out


def _matched_on_real_graph(rs, rng, snr_t=140.0, n=40000, k=39):
    """Rejection probability of the matched-control rule (reject when at most one of K controls has max|z| >= the test's)
    on the REAL pair graph of one place, with a floor split between a per-source part and a part shared by all places in
    an exposure. Test at S/N 140, controls all at the window edge (119) or spread over 119-161."""
    eps = sorted({r["ep_a"] for r in rs} | {r["ep_b"] for r in rs})
    ix = {e: i for i, e in enumerate(eps)}
    ia = np.array([ix[r["ep_a"]] for r in rs]); ib = np.array([ix[r["ep_b"]] for r in rs]); E = len(eps)

    # Rejection rate of the matched-control rule for one setup of controls, floor and shared exposure term.
    def run(snr_c, floor, shared, crowd=None, c_test=1.0):
        tau, f = floor * np.sqrt(shared), floor * np.sqrt(1.0 - shared)
        snr = np.concatenate([[snr_t], snr_c]); hits = 0
        for _ in range(n // 4000):
            if crowd is None:
                # We give each place its own noise and floor term per epoch, plus one exposure term shared by the controls,
                # whose amplitude grows with the place's S/N (the same fractional offset for every source). The test
                # place's offset has correlation c_test with the controls' one (1: all 40 places share it, the most
                # favourable case; 0: the test place has its own, e.g. the offset decorrelates across the cutout).
                com = rng.standard_normal((4000, 1, E))
                dl = np.repeat(com, k + 1, 1)
                if c_test < 1.0:
                    dl[:, 0] = c_test * com[:, 0] + np.sqrt(1.0 - c_test ** 2) * rng.standard_normal((4000, E))
                e = rng.standard_normal((4000, k + 1, E)) * np.sqrt(1 + (f * snr[None, :, None]) ** 2) + tau * snr[None, :, None] * dl
            else:
                e = rng.standard_normal((4000, k + 1, E)); e[:, 0] *= crowd
            x = np.abs(e[:, :, ib] - e[:, :, ia]).max(-1)
            hits += int(((x[:, 1:] >= x[:, :1]).sum(1) <= 1).sum())
        return hits / (n // 4000 * 4000)
    # Controls all at the window edge, or spread across the S/N window.
    edge, spread = np.full(k, 119.0), np.linspace(119, 161, k)
    out = {"n_pairs": len(rs), "n_epochs": E, "n_draws": n, "K": k, "test_snr": snr_t}
    for floor in (0.02, 0.0141):
        for shared in (0.0, 0.5, 1.0):
            out[f"floor{floor}_shared{shared}"] = {"edge": run(edge, floor, shared), "spread": run(spread, floor, shared)}
    # Sensitivity to the spatial coherence of the exposure term (test offset correlation c_test).
    eq = np.full(k, snr_t)
    for floor, shared in ((0.0141, 0.5), (0.0141, 1.0), (0.02, 1.0)):
        out[f"R3_floor{floor}_shared{shared}"] = {"equal_snr_c1": run(eq, floor, shared), "equal_snr_c0": run(eq, floor, shared, c_test=0.0),
                                                  "equal_snr_c0.5": run(eq, floor, shared, c_test=0.5),
                                                  "edge_c0": run(edge, floor, shared, c_test=0.0), "spread_c0": run(spread, floor, shared, c_test=0.0)}
    out["crowded_x1.5_no_floor"] = run(edge, 0.0, 0.0, crowd=1.5)
    out["exchangeable_check_floor0.02_shared0.5"] = run(np.full(k, snr_t), 0.02, 0.5)
    return out


def _null_ranges(rs, z, rng, n_draw=20000):
    """95% ranges of robust scale, median and max|z| for this place under the null 'one unit Gaussian error per epoch,
    z = (e_b - e_a)/sqrt(2)', keeping the place's own pairs (which share epochs). Also the epoch concentration."""
    eps = sorted({r["ep_a"] for r in rs} | {r["ep_b"] for r in rs})
    ix = {e: i for i, e in enumerate(eps)}
    ia = np.array([ix[r["ep_a"]] for r in rs])
    ib = np.array([ix[r["ep_b"]] for r in rs])
    cnt = Counter(list(ia) + list(ib))
    # We draw the per-epoch errors once per replicate, so pairs sharing an epoch are correlated as in the data.
    e = rng.standard_normal((n_draw, len(eps)))
    zs = (e[:, ib] - e[:, ia]) / np.sqrt(2.0)
    med = np.median(zs, 1)
    sc = 1.4826 * np.median(np.abs(zs - med[:, None]), 1)
    mx = np.abs(zs).max(1)
    obs_mx = float(np.abs(z).max())
    return {"n_epochs": len(eps), "max_share_of_rows_through_one_epoch": max(cnt.values()) / len(rs),
            "null95_robust_scale": [float(np.percentile(sc, 2.5)), float(np.percentile(sc, 97.5))],
            "null95_median": [float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5))],
            # Share of draws of the iid null (known to be wrong for real places) with max|z| at least the observed one: a
            # descriptive ranking aid, not a tail probability for the place.
            "share_of_iid_null_draws_with_max_abs_z_ge_observed": float(np.mean(mx >= obs_mx))}


# Rebuild the pairs and measurements of the development field and write the descriptive per-place summary.
def main() -> None:
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    man = json.loads(MANIFEST.read_text())
    ra0, dec0 = man["ra"], man["dec"]
    epochs, wl = {}, {}
    for r in man["exposures"]:
        if "error" in r:
            continue
        path = str(ROOT / r["path"])
        try:
            ep = quality.load(path, r["obs_id"], ra0, dec0)
        except Exception:
            continue
        epochs[ep.obs_id] = ep
        wl[ep.obs_id] = D.WavelengthMap(path)
    usable = {k: e for k, e in epochs.items() if e.usable}
    visits = visit_ids(list(usable.values()))
    det = {k: D.detect_sources(e.image, e.bad) for k, e in usable.items()}
    ordered = sorted(usable.values(), key=lambda e: e.mjd)
    pairs = [(a, b) for a, b in itertools.combinations(ordered, 2) if compatibility(a, b).comparable and compatibility(a, b).kind == "comparison"]
    rows, invalid = [], []
    for a, b in pairs:
        srcs = union_with_origin(a, b, det[a.obs_id], det[b.obs_id])
        meas = D.measure_pair(a, b, srcs, wl[a.obs_id], wl[b.obs_id])
        for s, r in zip(srcs, meas):          # measure_pair returns one row per source, in order
            if r["reason"] is not None:
                # We keep invalid rows (with their reason) only to explain why pair sets differ between places.
                invalid.append({"ra": r["ra"], "dec": r["dec"], "reason": r["reason"], "pair": f"{a.obs_id}|{b.obs_id}"})
            elif np.isfinite(r["significance"]):
                r.update(origin=s["origin"], pair=f"{a.obs_id}|{b.obs_id}", ep_a=a.obs_id, ep_b=b.obs_id,
                         visit_a=visits[a.obs_id], visit_b=visits[b.obs_id])
                rows.append(r)
    for w in wl.values():
        w.close()

    # We build the graph of ALL comparable epoch pairs and ask whether each connected group is a clique: a single
    # weighted mean per group (and an exposure-level chi-square about it) needs comparability to be transitive. We also
    # build the graph of the measured comparison pairs only (comparable pairs of kind "null_test" are not measured).
    adj, adj_c, kinds = defaultdict(set), defaultdict(set), Counter()
    for a, b in itertools.combinations(ordered, 2):
        c = compatibility(a, b)
        if c.comparable:
            kinds[(str(c.kind), visits[a.obs_id] == visits[b.obs_id])] += 1
            adj[a.obs_id].add(b.obs_id); adj[b.obs_id].add(a.obs_id)
            if c.kind == "comparison":
                adj_c[a.obs_id].add(b.obs_id); adj_c[b.obs_id].add(a.obs_id)
    comps = _components(adj)
    graph = {"epochs_in_a_comparable_pair": len(adj), "components": len(comps),
             "component_sizes": sorted(len(c) for c in comps),
             "components_that_are_cliques": sum(all(len(adj[u] & c) == len(c) - 1 for u in c) for c in comps),
             "max_dof_one_mean_per_component": len(adj) - len(comps),
             "all_comparable": _graph_summary(adj), "comparison_only": _graph_summary(adj_c),
             "comparable_pairs_by_kind_and_same_visit": {f"{k}|same_visit={v}": n for (k, v), n in sorted(kinds.items())},
             "n_visits": len(set(visits[e.obs_id] for e in ordered))}

    # We cluster every valid measurement into places exactly as run_blind_discovery does for its candidates.
    lab = D.cluster_sky([r["ra"] for r in rows], [r["dec"] for r in rows], MERGE_ARCSEC)
    by_place = defaultdict(list)
    for r, l in zip(rows, lab):
        by_place[int(l)].append(r)
    # One entry per place, filled in the loop below with its pair set, z statistics and null ranges.
    places = []
    null_rng = np.random.default_rng(5)       # fixed seed: null ranges are reproducible
    wide_rng = np.random.default_rng(6)
    for l, rs in sorted(by_place.items(), key=lambda t: -len(t[1])):
        z = np.array([r["significance"] for r in rs])
        snr_a = np.array([r["flux_a"] / r["err_a"] for r in rs if r["err_a"] > 0])
        pset = sorted({r["pair"] for r in rs})
        places.append({"place": l, "n_pairs": len(pset), "n_rows": len(rs), "snr_median_epoch_a": float(np.median(snr_a)) if snr_a.size else None,
                       "z_median": float(np.median(z)), "z_robust_scale": F.robust_scale(z), "max_abs_z": float(np.abs(z).max()),
                       "n_abs_z_ge_5": int((np.abs(z) >= DETECTION_SIGMA).sum()),
                       "origin_counts": dict(Counter(r["origin"] for r in rs)),
                       "z_median_by_origin": {o: float(np.median([r["significance"] for r in rs if r["origin"] == o])) for o in {r["origin"] for r in rs}},
                       "pair_set_sha": __import__("hashlib").sha1("|".join(pset).encode()).hexdigest()[:12], "_pset": pset,
                       **_null_ranges(rs, z, null_rng)})
        p = places[-1]
        eps_p = sorted({r["ep_a"] for r in rs} | {r["ep_b"] for r in rs})
        # We count the clique chi-square degrees of freedom for this place: its epochs minus the cliques of a greedy
        # partition of the measured comparison graph restricted to them (isolated epochs count as cliques of one).
        sub = {e: adj_c[e] & set(eps_p) for e in eps_p}
        p["dof_clique_chi2_comparison_graph"] = len(eps_p) - sum(greedy_clique_partition(sub, c) for c in _components(sub))
        # The exact minimum cover, and the cover of the graph of the place's OWN valid pairs (field-centre
        # comparability is not comparability at the place: some pairs are wavelength-mismatched at the source).
        own = defaultdict(set)
        for r in rs:
            own[r["ep_a"]].add(r["ep_b"]); own[r["ep_b"]].add(r["ep_a"])
        p["dof_clique_chi2_exact_greedy"] = {"comparison_graph": clique_dof(adj_c, eps_p), "own_valid_pairs": clique_dof(own, eps_p)}
        if len(rs) >= 30:
            p.update(_wider_nulls(rs, wide_rng, visits))
            snr = p["snr_median_epoch_a"]
            p["section3_model_expected"] = {"robust_scale": float(np.sqrt(1 + (FLOOR_S3 * snr) ** 2)),
                                            "median_shift": float(BIAS_S3 * snr / np.sqrt(2.0))}
    # Pair-set structure: identical sets, and the largest overlap (Jaccard) with any other place.
    sets = [set(p["_pset"]) for p in places]
    # We ask whether pair sets diverge with distance (the LVF maps position to wavelength, so comparability of an epoch
    # pair can differ across the field): Jaccard overlap against angular separation for every pair of places.
    cen = {p["place"]: (float(np.median([r["ra"] for r in by_place[p["place"]]])), float(np.median([r["dec"] for r in by_place[p["place"]]])))
           for p in places}
    sep_j = []
    for i, j in itertools.combinations(range(len(places)), 2):
        (ra1, de1), (ra2, de2) = cen[places[i]["place"]], cen[places[j]["place"]]
        sep = 3600.0 * float(np.hypot((ra1 - ra2) * np.cos(np.radians(0.5 * (de1 + de2))), de1 - de2))
        sep_j.append((sep, len(sets[i] & sets[j]) / len(sets[i] | sets[j]), min(len(sets[i]), len(sets[j]))))
    sj = np.array(sep_j)
    big = sj[:, 2] >= 10
    pairset_vs_distance = {"n_place_pairs": len(sj), "spearman_sep_vs_jaccard_all": float(__import__("scipy").stats.spearmanr(sj[:, 0], sj[:, 1])[0]),
                           "n_place_pairs_both_ge_10_pairs": int(big.sum()),
                           "spearman_sep_vs_jaccard_both_ge_10_pairs": float(__import__("scipy").stats.spearmanr(sj[big, 0], sj[big, 1])[0]) if big.sum() > 2 else None,
                           "max_sep_arcsec": float(sj[:, 0].max()),
                           "median_jaccard_by_sep_tercile": [float(np.median(sj[(sj[:, 0] >= lo) & (sj[:, 0] <= hi), 1]))
                                                             for lo, hi in zip(np.percentile(sj[:, 0], [0, 100 / 3, 200 / 3]), np.percentile(sj[:, 0], [100 / 3, 200 / 3, 100]))],
                           "sep_tercile_edges_arcsec": [float(x) for x in np.percentile(sj[:, 0], [0, 100 / 3, 200 / 3, 100])]}
    # Why do pair sets differ? We assign every invalid row to the nearest place centre within the merge
    # radius and, for places with >= 60 valid pairs, count the status in the OTHER place of each pair valid in only one.
    status = {p["place"]: {q: "valid" for q in p["_pset"]} for p in places}
    for r in invalid:
        dist = {l: 3600.0 * float(np.hypot((r["ra"] - c[0]) * np.cos(np.radians(r["dec"])), r["dec"] - c[1])) for l, c in cen.items()}
        l = min(dist, key=dist.get)
        if dist[l] <= MERGE_ARCSEC:
            status[l].setdefault(r["pair"], r["reason"])
    all_pairs = [f"{a.obs_id}|{b.obs_id}" for a, b in pairs]
    b60 = [p["place"] for p in places if p["n_pairs"] >= 60]
    loss = Counter()
    for i, j in itertools.combinations(b60, 2):
        for q in all_pairs:
            si, sj = status[i].get(q, "not_detected"), status[j].get(q, "not_detected")
            if (si == "valid") != (sj == "valid"):
                loss[sj if si == "valid" else si] += 1
    b30 = [k for k, p in enumerate(places) if p["n_pairs"] >= 30]
    cont = [len(sets[i] & sets[j]) / min(len(sets[i]), len(sets[j])) for i, j in itertools.combinations(b30, 2)]
    pairset_vs_distance["R3_row_status_counts"] = dict(Counter(["valid"] * len(rows) + [r["reason"] for r in invalid]))
    pairset_vs_distance["R3_loss_reasons_places_ge_60_pairs"] = {"n_places": len(b60), **dict(loss)}
    pairset_vs_distance["R3_containment_places_ge_30_pairs"] = {"n_place_pairs": len(cont), "median": float(np.median(cont)),
                                                                "min": float(min(cont)), "max": float(max(cont))}
    for p in places:
        p["row_status_counts"] = dict(Counter(status[p["place"]].values()))
    for i, p in enumerate(places):
        others = [len(sets[i] & sets[j]) / len(sets[i] | sets[j]) for j in range(len(places)) if j != i]
        p["n_places_with_identical_pair_set"] = sum(1 for j in range(len(places)) if j != i and sets[j] == sets[i])
        p["max_jaccard_with_other_place"] = float(max(others)) if others else None
        del p["_pset"]
    per_pair = Counter(r["pair"] for r in rows)
    brightest = max((p for p in places if p["n_rows"] >= 30), key=lambda p: p["snr_median_epoch_a"])
    matched = _matched_on_real_graph(by_place[brightest["place"]], np.random.default_rng(7))
    matched["place"] = brightest["place"]
    # We pool rows by detection origin over the whole field: the detect-then-measure check.
    origin = {o: {"n": int(sum(r["origin"] == o for r in rows)),
                  "z_median": float(np.median([r["significance"] for r in rows if r["origin"] == o])) if any(r["origin"] == o for r in rows) else None,
                  "share_z_negative": float(np.mean([r["significance"] < 0 for r in rows if r["origin"] == o])) if any(r["origin"] == o for r in rows) else None}
              for o in ("a_only", "b_only", "both")}
    out = {"label": "DESCRIPTIVE; development field WD 0947+857 (used to build the pipeline); not a benchmark, not validation",
           "settings": {"merge_arcsec": MERGE_ARCSEC, "pair_kind": "comparison only", "detection": "discovery.detect_sources defaults"},
           "counts": {"usable_epochs": len(usable), "comparison_pairs": len(pairs), "valid_rows": len(rows), "places_all": len(places),
                      "places_with_ge_10_pairs": sum(p["n_pairs"] >= 10 for p in places),
                      "places_with_identical_pair_set_to_another": sum(p["n_places_with_identical_pair_set"] > 0 for p in places)},
           "places_per_pair": {"min": int(min(per_pair.values())), "median": float(np.median(list(per_pair.values()))), "max": int(max(per_pair.values())),
                               "histogram": dict(sorted(Counter(per_pair.values()).items()))},
           "detection_origin": origin, "comparability_graph": graph, "pair_set_vs_distance": pairset_vs_distance, "places": places,
           "matched_controls_real_pair_graph": matched,
           "R3_section3_shared_exposure_recount": recount_shared_calibration_exposures(json.loads((ROOT / "submission" / "benchmark" / "calibration_coverage_v3.json").read_text())),
           "runtime_s": time.perf_counter() - t0}
    atomic_write(OUT, (json.dumps(out, indent=1, allow_nan=False) + "\n").encode())
    print(json.dumps({k: out[k] for k in ("counts", "places_per_pair", "detection_origin", "comparability_graph", "pair_set_vs_distance",
                                          "matched_controls_real_pair_graph")}, indent=1))


if __name__ == "__main__":
    main()

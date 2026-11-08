"""ADV-04: does a spatial index beat the simple baseline for pair search on the sphere? (measurement code, not production)

Pipeline stage: CHALLENGE (measurement code, not production).
Inputs : Synthetic and real source positions on the sphere.
Outputs: Timing and agreement of spatial-index pair searches against simple baselines.

Nothing here is imported by the pipeline and no default is changed. The module has three parts:

1. independent references (haversine and Vincenty written from the formulas on ra/dec in degrees, no unit-vector helper of
   hipparchus.linking) for the pair rule of linking.candidate_pairs: all (i < j) with angle(i, j) <= radius[i];
2. two extra index methods that linking.py does not have (a 3-D uniform grid "hash3d" and a declination-band sweep "decsweep"),
   plus build/query splits of the kd-tree and HEALPix methods, so that build cost and query cost can be timed apart;
3. a benchmark driver (python -m hipparchus.spatial_index_bench).

Methods NOT measured: MOC (mocpy is not installed and there is no network; a MOC is a coverage set for region membership, a pair
search over it would be the HEALPix method below) and spatial hashing on (ra, dec) cells (poles and wrap make it a worse
hash3d; hash3d is the hashing variant measured).

Seeds: every random draw uses numpy.random.default_rng(SEED_BASE + 1000 * dist_id + n) with SEED_BASE = 20261128; the
distributions are "uniform_field" (a 1 x 1 degree patch at RA 200, Dec -8: the size of one linking field), "clustered_field"
(the same patch, 40 % of the points in 20 gaussian clumps of sigma 20 arcsec, 10 % of those exact duplicates) and "uniform_sky"
(the whole sphere). Proper-motion epochs: positions are moved linearly, sigma_ra = pmra / cos(dec) per year (the same rule as
catalogs.propagate), from Gaia epoch 2016.0 to the epoch stated by the caller; the index only ever sees the moved positions.

Run (one core): python -m hipparchus.spatial_index_bench --out spatial_index_bench.csv   (from backend/, offline, no network).
"""

from __future__ import annotations

import argparse
import itertools
import math
import os
import resource
import statistics
import subprocess
import sys
import time
import tracemalloc

import numpy as np
from scipy.spatial import cKDTree

from . import linking as LK

SEED_BASE = 20261128
ARCSEC_PER_RAD = 180.0 / math.pi * 3600.0
METHODS_LINKING = LK.INDEX_METHODS                    # kdtree, healpix, allpairs
METHODS_EXTRA = ("hash3d", "decsweep")
ALL_METHODS = METHODS_LINKING + METHODS_EXTRA
REL = 1e-9                                            # the relative margin candidate_pairs itself uses


# ---------------------------------------------------------------------------
# Independent references (ra/dec in degrees; nothing from linking.py)
# ---------------------------------------------------------------------------

def sep_haversine_arcsec(ra1, dec1, ra2, dec2):
    """Angular separation by the haversine formula."""
    r1, d1, r2, d2 = (np.radians(np.asarray(v, float)) for v in (ra1, dec1, ra2, dec2))
    a = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((r2 - r1) / 2) ** 2
    return 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0))) * ARCSEC_PER_RAD


def sep_vincenty_arcsec(ra1, dec1, ra2, dec2):
    """Angular separation by the Vincenty (great-circle, atan2) formula; stable at 0 and at 180 degrees."""
    l1, p1, l2, p2 = (np.radians(np.asarray(v, float)) for v in (ra1, dec1, ra2, dec2))
    dl = l2 - l1
    num = np.hypot(np.cos(p2) * np.sin(dl), np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl))
    den = np.sin(p1) * np.sin(p2) + np.cos(p1) * np.cos(p2) * np.cos(dl)
    return np.arctan2(num, den) * ARCSEC_PER_RAD


def reference_pairs(ra, dec, radius_arcsec, formula="vincenty", scale=1.0):
    """Brute-force (i, j), i < j, with sep(i, j) <= scale * radius[i], sorted by (i, j). O(n^2) in numpy."""
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    radius = np.broadcast_to(np.asarray(radius_arcsec, float), ra.shape)
    sep = {"vincenty": sep_vincenty_arcsec, "haversine": sep_haversine_arcsec}[formula]
    ii, jj = [], []
    for i in range(len(ra) - 1):
        d = sep(ra[i], dec[i], ra[i + 1:], dec[i + 1:])
        hit = np.nonzero(d <= scale * radius[i])[0] + i + 1
        ii.append(np.full(hit.size, i))
        jj.append(hit)
    if not ii:
        return np.empty(0, int), np.empty(0, int)
    return np.concatenate(ii), np.concatenate(jj)


# Set of (i, j) index pairs, for comparing the pairs found by two methods.
def pair_set(i, j):
    return set(zip(np.asarray(i).tolist(), np.asarray(j).tolist()))


def bracket(ra, dec, radius_arcsec, tol=1e-7):
    """(inner, outer) reference pair sets at radius * (1 -/+ tol). A correct method returns inner <= S <= outer, and exactly
    inner when inner == outer (no pair within the numerical noise of a boundary)."""
    inner = pair_set(*reference_pairs(ra, dec, radius_arcsec, scale=1.0 - tol))
    outer = pair_set(*reference_pairs(ra, dec, radius_arcsec, scale=1.0 + tol))
    return inner, outer


def to_unit(ra, dec):
    """Unit vectors (own copy of the textbook formula, so the extra methods do not borrow from linking.py)."""
    a, d = np.radians(np.asarray(ra, float)), np.radians(np.asarray(dec, float))
    return np.stack([np.cos(d) * np.cos(a), np.cos(d) * np.sin(a), np.sin(d)], axis=-1)


def _sep_unit_arcsec(u, v):
    """Angle of unit vectors by atan2(|u x v|, u . v) (stable at every angle)."""
    return np.arctan2(np.linalg.norm(np.cross(u, v), axis=-1), np.einsum("...i,...i->...", u, v)) * ARCSEC_PER_RAD


# Straight-line (chord) distance on the unit sphere for an angle in arcseconds.
def _chord(theta_arcsec):
    return 2.0 * np.sin(np.minimum(np.asarray(theta_arcsec, float) / ARCSEC_PER_RAD, math.pi) / 2.0)


def _finish(u, radius, i, j):
    """The exact test every method ends with, then the canonical (i, j) order."""
    keep = _sep_unit_arcsec(u[i], u[j]) <= radius[i] * (1 + REL)
    i, j = i[keep], j[keep]
    o = np.lexsort((j, i))
    return i[o], j[o]


# ---------------------------------------------------------------------------
# Extra methods and build / query splits
# ---------------------------------------------------------------------------

def hash3d_build(u, radius):
    """3-D uniform grid over the unit cube with cell size = largest chord: one dict from cell key to member indices."""
    # We never let the cell fall below 1e-5 (2 arcsec): a larger cell is only a larger superset, and it keeps the packed key in int64.
    cell = max(float(_chord(radius.max())) * (1 + 1e-6), 1e-5)
    c = np.floor((u + 1.0) / cell).astype(np.int64)
    m = int(c.max()) + 3
    key = (c[:, 0] + 1) * m * m + (c[:, 1] + 1) * m + (c[:, 2] + 1)
    order = np.argsort(key, kind="stable")
    ks = key[order]
    uniq, first = np.unique(ks, return_index=True)
    last = np.append(first[1:], ks.size)
    return {"m": m, "cell": cell, "c": c, "key": key, "table": {int(k): order[a:b] for k, a, b in zip(uniq, first, last)}}


# Find all pairs within the radius with the 3-D hash grid, looking at the 27 neighbour cells of each occupied cell.
def hash3d_query(u, radius, st):
    m, c, table = st["m"], st["c"], st["table"]
    ii, jj = [], []
    # We group the points by their own cell, then take the union of the 27 neighbour cells once per occupied cell.
    for key, members in table.items():
        cx = c[members[0]]
        cand = [table[k2] for k2 in
                (((cx[0] + 1 + a) * m * m + (cx[1] + 1 + b) * m + (cx[2] + 1 + d))
                 for a, b, d in itertools.product((-1, 0, 1), repeat=3)) if k2 in table]
        cand = np.concatenate(cand)
        i = np.repeat(members, cand.size)
        j = np.tile(cand, members.size)
        k = j > i
        ii.append(i[k]), jj.append(j[k])
    if not ii:
        return np.empty(0, int), np.empty(0, int)
    return _finish(u, radius, np.concatenate(ii), np.concatenate(jj))


def decsweep_build(ra, dec):
    """Sort by declination: the only structure kept."""
    order = np.argsort(dec, kind="stable")
    return {"order": order, "dec_sorted": np.asarray(dec, float)[order]}


def decsweep_query(u, dec, radius, st):
    """For each point a binary-searched declination window of half-width radius; RA wrap and the poles need no case because
    the window is in declination only and the exact test is on the sphere."""
    order, ds = st["order"], st["dec_sorted"]
    w = radius / 3600.0 * (1 + 1e-6)
    lo = np.searchsorted(ds, dec - w, side="left")
    hi = np.searchsorted(ds, dec + w, side="right")
    ii, jj = [], []
    for k in range(len(dec)):
        cand = order[lo[k]:hi[k]]
        cand = cand[cand > k]
        ii.append(np.full(cand.size, k))
        jj.append(cand)
    if not ii:
        return np.empty(0, int), np.empty(0, int)
    return _finish(u, radius, np.concatenate(ii), np.concatenate(jj))


# Build a k-d tree over the unit vectors.
def kdtree_build(u):
    return cKDTree(u)


# Find all pairs within the radius with the k-d tree and filter them to the exact radius.
def kdtree_query(u, radius, tree):
    chord = _chord(radius) * (1 + 1e-9) + 1e-15
    pr = tree.query_pairs(float(chord.max()), output_type="ndarray")
    return _finish(u, radius, pr[:, 0], pr[:, 1])


def healpix_build(u, radius):
    """HEALPix (nested) bucket table; same steps as linking._pairs_healpix up to the bucket dictionary."""
    import astropy.units as un
    from astropy_healpix import HEALPix
    ra, dec = LK.unit_to_radec(u)
    med = float(np.median(radius))
    nside = 1
    while nside < 2 ** 20 and HEALPix(nside=nside * 2).pixel_resolution.to(un.arcsec).value >= med:
        nside *= 2
    hp = HEALPix(nside=nside, order="nested")
    pix = np.asarray(hp.lonlat_to_healpix(ra * un.deg, dec * un.deg))
    clon, clat = hp.healpix_to_lonlat(pix)
    pad = float(LK.angle_arcsec(u, LK.radec_to_unit(clon.to(un.deg).value, clat.to(un.deg).value)).max())
    order = np.argsort(pix, kind="stable")
    sp = pix[order]
    uniq, first = np.unique(sp, return_index=True)
    last = np.append(first[1:], sp.size)
    return {"hp": hp, "ra": ra, "dec": dec, "pad": pad, "nside": nside,
            "bucket": {int(p): order[a:b] for p, a, b in zip(uniq, first, last)}}


# Find all pairs within the radius with HEALPix cone searches around each point.
def healpix_query(u, radius, st):
    import astropy.units as un
    hp, ra, dec, pad, bucket = st["hp"], st["ra"], st["dec"], st["pad"], st["bucket"]
    ii, jj = [], []
    for k in range(len(u)):
        cone = hp.cone_search_lonlat(ra[k] * un.deg, dec[k] * un.deg, (radius[k] + pad) * (1 + 1e-9) * un.arcsec)
        cand = [bucket[int(p)] for p in cone if int(p) in bucket]
        if not cand:
            continue
        c = np.concatenate(cand)
        c = c[c > k]
        ii.append(np.full(c.size, k)), jj.append(c)
    if not ii:
        return np.empty(0, int), np.empty(0, int)
    return _finish(u, radius, np.concatenate(ii), np.concatenate(jj))


def pairs_by_method(method, ra, dec, radius_arcsec):
    """(i, j) in canonical order for any of ALL_METHODS from ra/dec in degrees (linking methods go through candidate_pairs)."""
    radius = np.broadcast_to(np.asarray(radius_arcsec, float), np.shape(ra)).copy()
    u = to_unit(ra, dec).reshape(-1, 3)
    if len(u) == 0:
        return np.empty(0, int), np.empty(0, int)
    if method in METHODS_LINKING:
        return LK.candidate_pairs(u, radius, method)
    if method == "hash3d":
        return hash3d_query(u, radius, hash3d_build(u, radius))
    if method == "decsweep":
        return decsweep_query(u, np.asarray(dec, float), radius, decsweep_build(u, dec))
    raise ValueError(method)


# ---------------------------------------------------------------------------
# Proper motion (own linear rule, same as catalogs.propagate; the pole is handled by the usual reflection)
# ---------------------------------------------------------------------------

def move_by_proper_motion(ra, dec, pmra_masyr, pmdec_masyr, from_epoch, to_epoch):
    """Linear proper motion; pmra already includes cos(dec). A move past a pole is reflected (dec -> 180 - dec, ra + 180)."""
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    dt = to_epoch - from_epoch
    dec2 = dec + np.asarray(pmdec_masyr, float) * dt / 3.6e6
    cosd = np.maximum(np.cos(np.radians(dec)), 1e-12)
    ra2 = ra + np.asarray(pmra_masyr, float) * dt / 3.6e6 / cosd
    over = dec2 > 90.0
    under = dec2 < -90.0
    dec2 = np.where(over, 180.0 - dec2, np.where(under, -180.0 - dec2, dec2))
    ra2 = np.where(over | under, ra2 + 180.0, ra2)
    return ra2 % 360.0, dec2


# ---------------------------------------------------------------------------
# Data generators
# ---------------------------------------------------------------------------

DIST_ID = {"uniform_field": 1, "clustered_field": 2, "uniform_sky": 3}


# Generate a test set of sky positions for one named distribution, reproducible from the seed.
def make_points(dist, n, seed=None):
    rng = np.random.default_rng(SEED_BASE + 1000 * DIST_ID[dist] + n if seed is None else seed)
    if dist == "uniform_sky":
        return rng.uniform(0, 360, n), np.degrees(np.arcsin(rng.uniform(-1, 1, n)))
    ra0, dec0, hw = 200.0, -8.0, 0.5
    if dist == "uniform_field":
        return (ra0 + rng.uniform(-hw, hw, n) / math.cos(math.radians(dec0)), dec0 + rng.uniform(-hw, hw, n))
    nc = int(0.4 * n)
    ra = ra0 + rng.uniform(-hw, hw, n) / math.cos(math.radians(dec0))
    dec = dec0 + rng.uniform(-hw, hw, n)
    centres = rng.integers(0, max(n, 1), 20)
    pick = rng.integers(0, 20, nc)
    ra[:nc] = ra[centres[pick]] + rng.normal(0, 20 / 3600 / math.cos(math.radians(dec0)), nc)
    dec[:nc] = dec[centres[pick]] + rng.normal(0, 20 / 3600, nc)
    nd = nc // 10
    ra[:nd], dec[:nd] = ra[nd:2 * nd], dec[nd:2 * nd]
    return ra, dec


# ---------------------------------------------------------------------------
# Benchmark driver
# ---------------------------------------------------------------------------

# Run a function several times and return its last result with the run times.
def _time(fn, repeats):
    out, ts = None, []
    for _ in range(repeats):
        t0 = time.perf_counter()
        out = fn()
        ts.append(time.perf_counter() - t0)
    return out, ts


# Median, minimum and maximum of a list of times.
def _summ(ts):
    return statistics.median(ts), min(ts), max(ts)


# Current and peak resident memory of this process in kilobytes.
def _rss_kb():
    with open("/proc/self/status") as f:
        d = {ln.split(":")[0]: ln.split(":")[1].split()[0] for ln in f if ln.startswith(("VmRSS", "VmHWM"))}
    return int(d["VmRSS"]), int(d["VmHWM"])


def rss_child(method, dist, n, radius):
    """Run one (method, config) in a fresh process and print the growth of the process high-water mark over the baseline taken
    after the data were generated (kB, from /proc/self/status VmHWM)."""
    ra, dec = make_points(dist, n)
    u = to_unit(ra, dec).reshape(-1, 3)
    rad = np.full(n, radius)
    pairs_by_method(method, ra[:8], dec[:8], rad[:8])          # imports (astropy, scipy) before the baseline
    base, hwm0 = _rss_kb()
    resource.setrlimit(resource.RLIMIT_AS, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
    i, j = pairs_by_method(method, ra, dec, rad)
    _, hwm1 = _rss_kb()
    print(f"RSS {max(hwm1 - max(base, hwm0), 0)} {len(i)}")


def bench(ns, radii, dists, repeats, methods, rss=True, log=print, allpairs_max_n=30000, slow_repeats=None):
    """Yield CSV rows (dicts). timing = time.perf_counter around the whole call, repeated; tracemalloc peak = Python + numpy
    allocations (not scipy/C++ tree internals); rss_delta_kb = fresh-process VmHWM growth (everything), one radius (30 arcsec) only."""
    rows = []
    for dist, n, radius in itertools.product(dists, ns, radii):
        ra, dec = make_points(dist, n)
        rad = np.full(n, float(radius))
        u = to_unit(ra, dec).reshape(-1, 3)
        ref = None
        for method in methods:
            load_start = round(os.getloadavg()[0], 2)
            if method == "allpairs" and n > allpairs_max_n:
                continue
            fn = lambda: pairs_by_method(method, ra, dec, rad)           
            # Declared cut: a method whose first run exceeds 20 s is repeated only slow_repeats times (default: all repeats).
            out, ts = _time(fn, 1)
            reps = repeats if (slow_repeats is None or ts[0] <= 20.0) else slow_repeats
            if reps > 1:
                ts += _time(fn, reps - 1)[1]
            if ref is None:
                ref = out
            ident = bool(np.array_equal(out[0], ref[0]) and np.array_equal(out[1], ref[1]))
            tracemalloc.start()
            fn()
            tm_peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            med, lo, hi = _summ(ts)
            row = {"dist": dist, "n": n, "radius_arcsec": radius, "method": method, "n_pairs": len(out[0]),
                   "load1_at_start": load_start, "load1_at_end": round(os.getloadavg()[0], 2), "median_s": med, "min_s": lo, "max_s": hi, "repeats": len(ts), "tracemalloc_peak_mb": tm_peak / 1e6,
                   "identical_to_first_method": ident, "rss_delta_mb": ""}
            if rss and radius == 30:
                p = subprocess.run([sys.executable, "-m", "hipparchus.spatial_index_bench", "--rss-child", method, dist,
                                    str(n), str(radius)], capture_output=True, text=True, env=os.environ)
                for ln in p.stdout.splitlines():
                    if ln.startswith("RSS "):
                        row["rss_delta_mb"] = int(ln.split()[1]) / 1024.0
            rows.append(row)
            log(row)
    return rows


def bench_build_query(ns, radii, dists, repeats, log=print):
    """Index build time versus query time for the four indexed methods (own splits; the sum is checked against
    linking.candidate_pairs / pairs_by_method for the pair set)."""
    rows = []
    for dist, n, radius in itertools.product(dists, ns, radii):
        ra, dec = make_points(dist, n)
        rad = np.full(n, float(radius))
        u = to_unit(ra, dec).reshape(-1, 3)
        ref = pairs_by_method("kdtree", ra, dec, rad)
        spec = {
            "kdtree": (lambda: kdtree_build(u), lambda st: kdtree_query(u, rad, st)),
            "healpix": (lambda: healpix_build(u, rad), lambda st: healpix_query(u, rad, st)),
            "hash3d": (lambda: hash3d_build(u, rad), lambda st: hash3d_query(u, rad, st)),
            "decsweep": (lambda: decsweep_build(u, dec), lambda st: decsweep_query(u, dec, rad, st)),
        }
        for method, (b, q) in spec.items():
            load_start = round(os.getloadavg()[0], 2)
            st, tb = _time(b, repeats)
            out, tq = _time(lambda: q(st), repeats)
            same = bool(np.array_equal(out[0], ref[0]) and np.array_equal(out[1], ref[1]))
            row = {"dist": dist, "n": n, "radius_arcsec": radius, "method": method, "n_pairs": len(out[0]),
                   "load1_at_start": load_start, "load1_at_end": round(os.getloadavg()[0], 2), "build_median_s": statistics.median(tb), "build_max_s": max(tb), "query_median_s": statistics.median(tq),
                   "query_max_s": max(tq), "same_pairs_as_kdtree": same}
            rows.append(row)
            log(row)
    return rows


# Write the benchmark rows to a CSV file.
def write_csv(rows, path):
    import csv
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


# Command-line entry point: run the benchmark grid, or one memory-measuring child run.
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rss-child", nargs=4, metavar=("METHOD", "DIST", "N", "RADIUS"))
    ap.add_argument("--ns", default="100,300,1000,3000,10000,30000")
    ap.add_argument("--radii", default="3,30,180")
    ap.add_argument("--dists", default="uniform_field,clustered_field,uniform_sky")
    ap.add_argument("--methods", default=",".join(ALL_METHODS))
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--no-rss", action="store_true")
    ap.add_argument("--slow-repeats", type=int, default=None)
    ap.add_argument("--split", action="store_true", help="build/query split table instead of the end-to-end table")
    ap.add_argument("--allpairs-max-n", type=int, default=30000)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    if a.rss_child:
        m, d, n, r = a.rss_child
        rss_child(m, d, int(n), float(r))
        return 0
    ns = [int(x) for x in a.ns.split(",")]
    radii = [float(x) for x in a.radii.split(",")]
    radii = [int(r) if r == int(r) else r for r in radii]
    dists = a.dists.split(",")
    log = lambda r: print(r, file=sys.stderr, flush=True)                
    if a.split:
        rows = bench_build_query(ns, radii, dists, a.repeats, log)
    else:
        rows = bench(ns, radii, dists, a.repeats, a.methods.split(","), rss=not a.no_rss, log=log,
                     allpairs_max_n=a.allpairs_max_n, slow_repeats=a.slow_repeats)
    if a.out:
        write_csv(rows, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

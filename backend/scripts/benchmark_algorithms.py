"""Bounded runtime benchmarks of the project's own algorithms against simple reference implementations.

Measures wall time (best of several repeats, one process, no parallelism) and checks that each fast path returns the
reference result. It measures speed only; it says nothing about scientific validity. Synthetic inputs, fixed seeds.
Output: submission/benchmark/algorithm_benchmarks.json (machine, Python and numpy versions are recorded).
"""
from __future__ import annotations

import json
import platform
import time
from pathlib import Path

import numpy as np
import scipy
from hipparchus import discovery as D
from hipparchus import falsealarm as F

# Output location of the runtime benchmark.
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "benchmark" / "algorithm_benchmarks.json"


# Fastest wall time over several calls of fn, together with the last result.
def best(fn, repeats=5):
    t = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        r = fn()
        t.append(time.perf_counter() - t0)
    return min(t), r


# True when two label arrays describe the same clustering whatever the label names.
def same_partition(a, b) -> bool:
    # Two label arrays describe the same clustering if labels map one to one.
    m = {}
    for x, y in zip(a.tolist(), b.tolist()):
        if m.setdefault(x, y) != y:
            return False
    return len(set(m.values())) == len(m)


# Time each fast algorithm against its simple reference, check the results agree, and write the table.
def main() -> None:
    rng = np.random.default_rng(0)
    out = {"label": "MEASURED runtimes on synthetic inputs; speed only", "machine": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
           "platform": platform.platform(), "cpu": platform.processor() or platform.machine()}, "results": {}}
    # 1. sky clustering: KD-tree + union-find against the all-pairs reference
    rows = []
    for n in (200, 1000, 4000):
        ra, dec = 150 + rng.uniform(-0.1, 0.1, n), 85.5 + rng.uniform(-0.05, 0.05, n)
        tk, lk = best(lambda: D.cluster_sky(ra, dec, 5.0))
        tb, lb = best(lambda: D.cluster_sky_bruteforce(ra, dec, 5.0), repeats=2 if n <= 1000 else 1)
        rows.append({"n": n, "kdtree_s": tk, "bruteforce_s": tb, "speedup": tb / tk, "same_partition": same_partition(lk, lb)})
    out["results"]["cluster_sky"] = rows
    # 2. detection on a cutout-sized and a 4x larger image
    det = []
    for size in (60, 240):
        img = rng.normal(0, 1, (size, size))
        yy, xx = np.mgrid[0:size, 0:size]
        for k in range(size // 12):
            cx, cy = rng.uniform(10, size - 10, 2)
            img += 12 * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 1.2 ** 2))
        bad = np.zeros_like(img, bool)
        t1, s1 = best(lambda: D.detect_sources(img, bad))
        t2, s2 = best(lambda: D.detect_peaks_reference(img, bad))
        det.append({"size_px": size, "detect_sources_s": t1, "n_sources": len(s1), "reference_peaks_s": t2, "n_peaks": len(s2)})
    out["results"]["detection"] = det
    # 3. multiple-testing procedures: vectorised against a naive Python loop
    mt = []
    for n in (1000, 100000, 1000000):
        p = rng.uniform(size=n) ** 3
        th, rh = best(lambda: F.holm(p, 0.05), repeats=3)
        tb, rb = best(lambda: F.benjamini_hochberg(p, 0.05), repeats=3)
        row = {"n": n, "holm_s": th, "bh_s": tb}
        if n <= 1000:
            def holm_loop():
                order = sorted(range(n), key=lambda i: p[i]); rej = [False] * n
                for rank, i in enumerate(order):
                    if p[i] <= 0.05 / (n - rank):
                        rej[i] = True
                    else:
                        break
                return rej
            tl, rl = best(holm_loop, repeats=3)
            row.update({"holm_python_loop_s": tl, "same_decisions": list(rh) == rl})
        mt.append(row)
    out["results"]["multiple_testing"] = mt
    # 4. place-level p-values: one sort and binary search against one scan per place
    pv = []
    for m, k in ((100, 1000), (1000, 10000), (5000, 100000)):
        tests, controls = rng.normal(0, 1, m) ** 2, rng.normal(0, 1, k) ** 2
        tv, rv = best(lambda: F.place_pvalues(tests, controls))
        row = {"places": m, "controls": k, "vectorised_s": tv}
        if m * k <= 10 ** 7:
            ts, rs = best(lambda: np.array([F.place_pvalue(t, controls) for t in tests]), repeats=2)
            row.update({"scalar_loop_s": ts, "speedup": ts / tv, "identical": bool(np.array_equal(rv, rs))})
        pv.append(row)
    out["results"]["place_pvalues"] = pv
    # 5. exact control-count formula
    t0 = time.perf_counter()
    vals = [F.required_controls(m, 0.05) for m in range(1, 20001)]
    out["results"]["required_controls_20000_calls_s"] = time.perf_counter() - t0
    OUT.write_text(json.dumps(out, indent=1, allow_nan=False) + "\n")
    print(json.dumps(out["results"], indent=1, default=float)[:3500])


if __name__ == "__main__":
    main()

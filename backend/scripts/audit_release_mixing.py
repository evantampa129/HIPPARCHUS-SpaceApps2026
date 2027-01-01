"""Audit how DR1 and QR3 products mix in the retained benchmark (descriptive).

The compatibility rules in compare.py check detector, wavelength and quality
but not the data release or the processing version. This script measures what
that means on the frozen benchmark, without changing it:

* which (release, pipeline version) each epoch comes from;
* whether one exposure appears in both releases (a duplicate would turn a
  reprocessing difference into an apparent change, or count one exposure twice);
* how the comparison significance of the known-stable stars is distributed for
  DR1-DR1, QR3-QR3 and DR1-QR3 pairs.

The stable stars include held-out objects, so the numbers are descriptive and
are not used to change any rule. Offline, from data/cache/benchmark/results.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

# Cached results, benchmark manifest and output path, plus the pattern that reads the pipeline version from a product URL.
ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "data" / "cache" / "benchmark" / "results"
OUT = ROOT / "submission" / "benchmark" / "release_mixing.json"
MANIFEST = ROOT / "submission" / "benchmark" / "manifest.json"
STABLE_CATEGORY = "stable_control"
VERSION_RE = re.compile(r"/(l2b[\w-]*?-v\d+-\d{4}-\d{3})/")


# Standard deviation estimated from the median absolute deviation, so a few outliers do not inflate it.
def robust_sd(z):
    z = np.asarray(z, float)
    return float(1.4826 * np.median(np.abs(z - np.median(z)))) if len(z) else float("nan")


# Count epochs by release and pipeline version, find exposures present in both releases, and summarise stable-star significance per release pair.
def main() -> None:
    man = {o["id"]: o for o in json.loads(MANIFEST.read_text())["objects"]}
    epochs_by_release = Counter()
    versions = Counter()
    obs_releases = defaultdict(set)
    sig = defaultdict(list)
    per_obj = {}
    for f in sorted(RESULTS.glob("*.json")):
        oid = f.stem
        r = json.loads(f.read_text())
        rel = {}
        for e in r["epochs"]:
            o = e["provenance"]["obs"]
            rel[e["obs_id"]] = o["release"]
            epochs_by_release[o["release"]] += 1
            m = VERSION_RE.search(o["access_url"])
            versions[(o["release"], m.group(1).rsplit("-", 2)[0] if m else "unparsed")] += 1
            obs_releases[(oid, e["obs_id"])].add(o["release"])
        cls_count = Counter()
        for c in r["comparisons"]:
            ra, rb = rel.get(c["a"]), rel.get(c["b"])
            cls = "-".join(sorted(x.replace("spherex_", "").upper() for x in (ra, rb)))
            cls_count[cls] += 1
            if man.get(oid, {}).get("category") == STABLE_CATEGORY:
                if c.get("significance") is not None and np.isfinite(c["significance"]):
                    sig[cls].append(c["significance"])
        per_obj[oid] = dict(cls_count)
    dup = [k for k, v in obs_releases.items() if len(v) > 1]
    stats = {k: {"n_pairs": len(v), "median": float(np.median(v)), "robust_sd": robust_sd(v),
                 "sd": float(np.std(v)), "abs_ge_5": int(np.sum(np.abs(v) >= 5))} for k, v in sorted(sig.items())}
    out = {
        "schema_version": 1,
        "label": "REAL data, descriptive (stable stars include held-out objects)",
        "epochs_by_release": dict(epochs_by_release),
        "pipeline_versions": {f"{a}:{b}": n for (a, b), n in sorted(versions.items())},
        "exposures_in_both_releases": len(dup),
        "exposures_in_both_releases_examples": [list(d) for d in dup[:5]],
        "comparisons_by_release_class": per_obj,
        "stable_star_significance_by_release_class": stats,
        "stable_label_source": "submission/benchmark/manifest.json",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("epochs_by_release", "pipeline_versions", "exposures_in_both_releases",
                                          "stable_star_significance_by_release_class")}, indent=1))


def stratified(seed: int = 20261123, n_perm: int = 20000) -> dict:
    """Per-star split and a permutation test within stars.

    Cross-release pairs are also the long-baseline pairs, so a pooled
    difference could come from the star mix or from time. We therefore
    compare |z| within each star and permute the release label inside stars.
    """
    man = {o["id"]: o for o in json.loads(MANIFEST.read_text())["objects"]}
    rows = []
    for f in sorted(RESULTS.glob("*.json")):
        if man.get(f.stem, {}).get("category") != STABLE_CATEGORY:
            continue
        r = json.loads(f.read_text())
        rel = {e["obs_id"]: e["provenance"]["obs"]["release"] for e in r["epochs"]}
        for c in r["comparisons"]:
            s = c.get("significance")
            if s is None or not np.isfinite(s):
                continue
            rows.append((f.stem, rel[c["a"]] != rel[c["b"]], abs(s), c["dt_days"]))
    stars = sorted({r[0] for r in rows})
    per_star = {}
    for s in stars:
        sub = [r for r in rows if r[0] == s]
        x = [r[2] for r in sub if r[1]]
        y = [r[2] for r in sub if not r[1]]
        per_star[s] = {"n_cross": len(x), "n_same": len(y),
                       "median_abs_z_cross": float(np.median(x)) if x else None,
                       "median_abs_z_same": float(np.median(y)) if y else None,
                       "median_dt_cross": float(np.median([r[3] for r in sub if r[1]])) if x else None,
                       "median_dt_same": float(np.median([r[3] for r in sub if not r[1]])) if y else None}

    # Within-star permutation test of the release label on the selected pair indices.
    def perm_test(sel: list[int]) -> dict:
        # We permute the release label among the selected pairs of each star.
        lab = [rows[i][1] if i in sel else False for i in range(len(rows))]
        keep = set(sel)
        obs = stat_on(lab, keep)
        rng = np.random.default_rng(seed)
        groups = defaultdict(list)
        for i in sel:
            groups[rows[i][0]].append(i)
        ge1 = ge2 = 0
        for _ in range(n_perm):
            perm = list(lab)
            for idx in groups.values():
                vals = [lab[i] for i in idx]
                rng.shuffle(vals)
                for i, v in zip(idx, vals):
                    perm[i] = v
            t = stat_on(perm, keep)
            ge1 += t >= obs
            ge2 += abs(t) >= abs(obs)
        return {"n_pairs": len(sel), "mean_within_star_diff_median_abs_z": obs,
                "p_one_sided": (ge1 + 1) / (n_perm + 1), "p_two_sided": (ge2 + 1) / (n_perm + 1)}

    # Mean over stars of the median |z| difference between cross-release and same-release pairs.
    def stat_on(lab, keep):
        d = []
        for s in stars:
            idx = [i for i, r in enumerate(rows) if r[0] == s and i in keep]
            x = [rows[i][2] for i in idx if lab[i]]
            y = [rows[i][2] for i in idx if not lab[i]]
            if x and y:
                d.append(np.median(x) - np.median(y))
        return float(np.mean(d)) if d else float("nan")

    everything = list(range(len(rows)))
    # Cross-release pairs are almost all long-baseline pairs, because each star's QR3
    # epochs are one late visit. We show that overlap, and repeat the test on the
    # baselines where both kinds of pair exist.
    dt = np.array([r[3] for r in rows])
    cross = np.array([r[1] for r in rows])
    mid = [i for i in everything if 30 <= dt[i] <= 250]
    return {"per_star": per_star, "all_pairs": perm_test(everything), "baseline_30_to_250_days": perm_test(mid),
            "baseline_overlap": {"cross_release_dt_gt_250d": int((cross & (dt > 250)).sum()),
                                 "same_release_dt_gt_250d": int((~cross & (dt > 250)).sum()),
                                 "cross_release_dt_lt_30d": int((cross & (dt < 30)).sum()),
                                 "same_release_dt_lt_30d": int((~cross & (dt < 30)).sum())},
            "n_perm": n_perm, "seed": seed,
            "caveat": ("Post hoc, on data that include held-out stars. Release is confounded with epoch and time "
                       "baseline (QR3 is one late visit per star), so a difference here could be release, epoch or "
                       "baseline. Pairs share exposures, which overstates the effective sample size. The one-sided "
                       "direction was chosen after seeing the data; read the two-sided p. Hypothesis only.")}


if __name__ == "__main__":
    main()
    res = json.loads(OUT.read_text())
    res["within_star_test"] = stratified(n_perm=2000)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["within_star_test"], indent=1))

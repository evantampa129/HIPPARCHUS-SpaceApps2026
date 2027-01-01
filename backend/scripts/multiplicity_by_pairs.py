"""Multiple comparisons: how the central-floor false-change rate depends on the number of pairs per star.

EXISTING calibration data only (no download, no new measurement): the measured flux tables of the 4 all-sky calibration fields and the 2 deep-field
positions, restricted to the stars that Gaia DR3 lists as not variable (the `stable_columns` of the committed validation evidence). Nothing frozen is
changed: the any-pair rule |S_f| >= 5 with the 2.3% central floor is applied exactly as in method_v2_calibrate._stat_flags.

  1. As measured: stars grouped by their number of pairs (6, 10, 66).
  2. Sub-sampling: from the 12-epoch deep-field tables, random subsets of k epochs (k = 3..12; 200 subsets per field and k, fixed seed), so the same
     stars are compared with C(k,2) pairs. Subsets are not independent of each other, so the intervals are only indicative.
  3. The same stars with a Benjamini-Hochberg correction (q = 0.05) over each star's own pairs (secondary verdict of the round-2 pre-registration).

    cd backend && python scripts/multiplicity_by_pairs.py
"""
from __future__ import annotations

import json
import math
import sys
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
OUT = ROOT / "submission" / "evidence" / "multiplicity_by_pairs.json"
Q = 0.05
Q5 = math.erfc(5.0 / math.sqrt(2))   # two-sided tail probability of 5 sigma (5.7e-7): the level of the single-pair rule
SEED = 20261214


# Wilson confidence interval for a fraction k out of n.
def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [math.nan, math.nan]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


# Two-sided p-value of a significance given in sigma.
def p_two_sided(s: float) -> float:
    return math.erfc(abs(s) / math.sqrt(2))


# Benjamini-Hochberg test: is at least one p-value rejected at false discovery rate q.
def bh_any(ps: list[float], q: float = Q) -> bool:
    m = len(ps)
    srt = sorted(ps)
    return any(p <= q * (i + 1) / m for i, p in enumerate(srt))


def star_flags(flux, err, pairs, col, floor):
    """(n_valid_pairs, any-pair central-floor flag, BH-corrected flag) for one star."""
    from hipparchus import calibration_floor as cf
    from hipparchus.compare import DETECTION_SIGMA
    sfs = []
    for i, j in pairs:
        fa, fb, ea, eb = flux[i, col], flux[j, col], err[i, col], err[j, col]
        if not all(np.isfinite([fa, fb, ea, eb])) or fa <= 0:
            continue
        s = cf.significance_with_floor(fb / fa, float(np.hypot(ea, eb)), fa, floor)
        if s is not None:
            sfs.append(float(s))
    if not sfs:
        return 0, False, False, False
    ps = [p_two_sided(s) for s in sfs]
    return len(sfs), any(abs(s) >= DETECTION_SIGMA for s in sfs), bh_any(ps), bh_any(ps, Q5)


# Count false alarms by number of pairs for each source set and print the table.
def main() -> None:
    from hipparchus import calibration_floor as cf, ensemble_v2 as ev
    floor = cf.load()["floor"]
    sources = [("all-sky", ROOT / "submission" / "evidence" / "method_v2_validation.json", ROOT / "submission" / "method_v2" / "tables"),
               ("deep", ROOT / "submission" / "evidence" / "deep_field_validation.json", ROOT / "submission" / "experiments" / "deep_field" / "tables")]
    rng = np.random.default_rng(SEED)
    as_measured: dict[int, dict] = {}
    sub: dict[int, dict] = {}
    for label, ev_path, tdir in sources:
        spec = json.loads(ev_path.read_text())
        for f in spec["fields"]:
            if "stable_columns" not in f:
                continue
            t = np.load(tdir / f"field_{f['field']}.npz")
            flux, err, mjd = t["flux"], t["err"], t["mjd"]
            cols = f["stable_columns"]
            pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
            for c in cols:
                n, a, b, b5 = star_flags(flux, err, pairs, c, floor)
                if n:
                    d = as_measured.setdefault(len(pairs), {"stars": 0, "any_pair": 0, "bh": 0, "bh5": 0, "sets": set()})
                    d["stars"] += 1; d["any_pair"] += int(a); d["bh"] += int(b); d["bh5"] += int(b5); d["sets"].add(label)
            if label == "deep":
                ne = len(mjd)
                for k in range(3, ne + 1):
                    subsets = [tuple(sorted(rng.choice(ne, k, replace=False))) for _ in range(200)] if k < ne else [tuple(range(ne))]
                    for s in subsets:
                        idx = list(s)
                        pr = [(i, j) for i, j in ((idx[x], idx[y]) for x, y in combinations(range(k), 2)) if abs(mjd[j] - mjd[i]) >= ev.SAME_VISIT_DAYS]
                        pr = [(i, j) if mjd[i] <= mjd[j] else (j, i) for i, j in pr]
                        for c in cols:
                            n, a, b, b5 = star_flags(flux, err, pr, c, floor)
                            if n:
                                d = sub.setdefault(k, {"pairs": len(pr), "star_draws": 0, "any_pair": 0, "bh": 0, "bh5": 0})
                                d["star_draws"] += 1; d["any_pair"] += int(a); d["bh"] += int(b); d["bh5"] += int(b5)
    res = {
        "title": "False-change rate of the central-floor any-pair rule against the number of pairs per star (calibration data, NOT blind; existing tables only)",
        "label": "EXPERIMENTAL",
        "rule": f"any pair with |S_f| >= 5 (DETECTION_SIGMA, unchanged) with the central floor {floor}; stars: Gaia DR3 not-variable stars of the calibration tables",
        "bh": f"secondary: Benjamini-Hochberg over each star's own pairs, q = {Q}, p from the two-sided normal tail of S_f (Benjamini and Hochberg 1995)",
        "as_measured": {str(k): {"pairs_per_star": k, "stars": v["stars"], "any_pair_flagged": v["any_pair"], "any_pair_rate": wilson(v["any_pair"], v["stars"]),
                                 "bh_flagged": v["bh"], "bh_rate": wilson(v["bh"], v["stars"]), "bh_5sigma_level_flagged": v["bh5"], "bh_5sigma_level_rate": wilson(v["bh5"], v["stars"]), "from": sorted(v["sets"])} for k, v in sorted(as_measured.items())},
        "bh_5sigma_level": f"variant: the same Benjamini-Hochberg step with q = {Q5:.2e}, the two-sided tail probability of 5 sigma, so that a one-pair star is flagged exactly when the single-pair rule flags it",
        "subsampled_deep_fields": {str(k): {"epochs": k, **v, "any_pair_rate": round(v["any_pair"] / v["star_draws"], 4), "bh_rate": round(v["bh"] / v["star_draws"], 4), "bh_5sigma_level_rate": round(v["bh5"] / v["star_draws"], 4)}
                                   for k, v in sorted(sub.items())},
        "subsample_note": "200 random k-epoch subsets per deep field and k, seed %d; the same stars recur in every subset, so the draws are not independent and "
                          "the rates are indicative, not an interval." % SEED,
        "caveat": "the 12-epoch deep-field tables carry a Gaia-neighbour confusion (about half the stars have a neighbour within 2 pixels), so part of the rise "
                  "with the number of pairs may be confusion and not multiplicity alone; the two cannot be separated with these data.",
    }
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({"as_measured": res["as_measured"], "subsampled": res["subsampled_deep_fields"]}, indent=1))


if __name__ == "__main__":
    main()

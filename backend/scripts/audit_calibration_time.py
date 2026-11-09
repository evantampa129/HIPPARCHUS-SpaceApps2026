"""Time overlap of the calibration fit and holdout sets, and whether a time-disjoint evaluation is feasible.

The survey (survey_calibration_coverage.py) makes the fit and holdout stars disjoint in stars, exposures,
pointing sequences and sky position. It does not look at time, and the observing week in the exposure id
(2025W30_2B_0280_2: year, week) shows the two sets share most weeks. A model fitted on the fit stars and
scored on the holdout stars then shows generalisation to unseen stars at the same epochs, not to unseen
epochs: any per-week calibration, zodiacal or thermal state is common to both.

This script only counts. It reads exposure ids from submission/benchmark/calibration_coverage_v3.json, so
nothing about photometry or residuals is looked at. It reports the overlap and the best time-disjoint cut
(fit stars' exposures up to a week, holdout stars' exposures after it, and the reverse), chosen only by the
number of exposures. Whether such a cut is worth using is decided from the counts below, before any fit.

Output: submission/benchmark/calibration_time_overlap.json.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

# Coverage survey in, time-overlap counts out.
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "submission" / "benchmark" / "calibration_coverage_v3.json"
OUT = ROOT / "submission" / "benchmark" / "calibration_time_overlap.json"
MIN_EXPOSURES_PER_STAR = 10  # the survey's own minimum for a usable star, applied to each time block


# Read (year, week) from the start of an exposure id.
def week_of(obs_id: str) -> tuple[int, int]:
    m = re.match(r"(\d{4})W(\d{1,2})_", obs_id)
    if not m:
        raise ValueError(f"no observing week in {obs_id!r}")
    return int(m.group(1)), int(m.group(2))


def overlap(fit_ids: dict, hold_ids: dict) -> dict:
    """Week overlap between two {star: [exposure ids]} sets."""
    fw = Counter(week_of(e) for ids in fit_ids.values() for e in ids)
    hw = Counter(week_of(e) for ids in hold_ids.values() for e in ids)
    shared = set(fw) & set(hw)
    return {"weeks_fit": len(fw), "weeks_holdout": len(hw), "weeks_shared": len(shared), "weeks_union": len(set(fw) | set(hw)),
            "jaccard": len(shared) / len(set(fw) | set(hw)),
            "fraction_of_fit_exposures_in_shared_weeks": sum(fw[w] for w in shared) / sum(fw.values()),
            "fraction_of_holdout_exposures_in_shared_weeks": sum(hw[w] for w in shared) / sum(hw.values())}


def best_cut(fit_ids: dict, hold_ids: dict) -> dict:
    """The week that maximises min(fit exposures on one side, holdout exposures on the other), both orders."""
    weeks = sorted({week_of(e) for d in (fit_ids, hold_ids) for ids in d.values() for e in ids})
    out = {}
    for name, (early, late) in {"fit_early_holdout_late": (fit_ids, hold_ids), "holdout_early_fit_late": (hold_ids, fit_ids)}.items():
        best = None
        for cut in weeks[:-1]:
            e = {s: [x for x in ids if week_of(x) <= cut] for s, ids in early.items()}
            l = {s: [x for x in ids if week_of(x) > cut] for s, ids in late.items()}
            ne, nl = sum(map(len, e.values())), sum(map(len, l.values()))
            row = {"cut_after_week": f"{cut[0]}W{cut[1]:02d}", "early_set_exposures": ne, "late_set_exposures": nl,
                   "early_stars_with_enough": sum(len(v) >= MIN_EXPOSURES_PER_STAR for v in e.values()),
                   "late_stars_with_enough": sum(len(v) >= MIN_EXPOSURES_PER_STAR for v in l.values())}
            if best is None or min(ne, nl) > min(best["early_set_exposures"], best["late_set_exposures"]):
                best = row
        out[name] = best
    return out


# Count the week overlap of the fit and holdout sets and the best time-disjoint cuts, then write the report.
def main() -> None:
    d = json.loads(SRC.read_text())
    ps, C = d["proposed_split"], d["candidates"]
    # Map star names to their sorted D1 exposure ids.
    ids = lambda names: {n: sorted(C[n]["coverage"]["d1_exposure_ids"]) for n in names}
    fit, hold = ids(ps["fit"]), ids(ps["holdout"])
    ov, cuts = overlap(fit, hold), best_cut(fit, hold)
    out = {
        "schema_version": 1,
        "label": "counts of exposure ids only; no photometry; EXPERIMENTAL",
        "source": "submission/benchmark/calibration_coverage_v3.json",
        "n_fit_stars": len(fit), "n_holdout_stars": len(hold),
        "d1_exposures": {"fit": sum(map(len, fit.values())), "holdout": sum(map(len, hold.values()))},
        "week_overlap": ov,
        "best_time_disjoint_cut": cuts,
        "reading": ("The split is disjoint in stars, exposures, pointing sequences and position, and not in time: "
                    f"{ov['weeks_shared']} of {ov['weeks_union']} observing weeks hold exposures of both sets. A score on the "
                    "holdout therefore supports generalisation to unseen stars at the same epochs. It does not support "
                    "generalisation to unseen epochs. The time-disjoint cuts give counts of exposures only; whether a "
                    "pair rule at one wavelength can still be met inside each block is not known from exposure ids."),
        "not_a_replacement": "The 20/19 split is unchanged; a time-disjoint evaluation would be a second experiment, defined before any fit.",
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("d1_exposures", "week_overlap", "best_time_disjoint_cut")}, indent=1))


if __name__ == "__main__":
    main()

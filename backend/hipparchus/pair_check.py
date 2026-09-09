"""Pair check on stored epochs, the refused-pair catalogue and the naive-differencing baseline.

Pipeline stage: VERIFY (the same pair rule as compare.compatibility, applied to evidence records).
Inputs : evidence JSON files (per-epoch wavelength, channel width, time and issues) and the
         per-epoch fluxes stored in validation.json.
Outputs: check_pair() verdicts, one row per refused pair with its reasons, and a count of what
         plain image differencing would have reported without the checks.

compare.compatibility() works on full Epoch objects with pixels. Most people who want to know
whether two SPHEREx exposures can be compared only have the catalogue facts, so check_pair()
takes plain dictionaries with the fields our evidence files already store. It uses the same
constants as compare.py, and a test checks that it reproduces every published pair count.

Nothing here touches pixels or changes a published number; it only reads the evidence files.
"""

from __future__ import annotations

import itertools
import math
from collections import Counter

from hipparchus.compare import DETECTION_SIGMA, MAX_DLAMBDA_FRACTION, SAME_VISIT_DAYS

# Readable sentence for each refusal code that the evidence files contain.
REASON_TEXT = {
    "wavelength_mismatch": "The two exposures sample the star at different wavelengths (more than half a channel apart).",
    "flagged_pixels": "Pixels on the target carry SPHEREx quality flags (for example saturation or bloom).",
    "bad_variance": "The variance at the target is missing or not positive.",
    "nan_pixels": "Pixels on the target have no value.",
    "different_detector": "The two exposures come from different detectors, which see different wavelength ranges.",
}


def _reject_codes(epoch: dict) -> list[str]:
    return [i["code"] for i in epoch.get("issues", []) if i.get("severity") == "reject"]


def check_pair(a: dict, b: dict) -> dict:
    """Decide whether two exposures may be compared, using only catalogue facts.

    Each argument needs wavelength_um, bandwidth_um and mjd; issues (as stored in our evidence
    files) and detector are optional. The answer has the same three kinds as compare.compatibility:
    "comparison", "null_test" (same visit, so it measures our noise) or "refused" with reasons.
    """
    for e in (a, b):
        missing = [k for k in ("wavelength_um", "bandwidth_um", "mjd") if k not in e]
        if missing:
            raise ValueError(f"epoch is missing {', '.join(missing)}")
        if not (e["bandwidth_um"] > 0):
            raise ValueError("bandwidth_um must be positive")
    codes = sorted(set(_reject_codes(a) + _reject_codes(b)))
    if a.get("detector") is not None and b.get("detector") is not None and a["detector"] != b["detector"]:
        codes.append("different_detector")
    dlam = abs(a["wavelength_um"] - b["wavelength_um"])
    limit = MAX_DLAMBDA_FRACTION * min(a["bandwidth_um"], b["bandwidth_um"])
    if dlam > limit:
        codes.append("wavelength_mismatch")
    if codes:
        kind = "refused"
    elif abs(b["mjd"] - a["mjd"]) < SAME_VISIT_DAYS:
        kind = "null_test"
    else:
        kind = "comparison"
    return {
        "comparable": kind != "refused",
        "kind": kind,
        "codes": codes,
        "reasons": [REASON_TEXT.get(c, c) for c in codes],
        "dlambda_um": dlam,
        "dlambda_limit_um": limit,
        "dt_days": abs(b["mjd"] - a["mjd"]),
    }


def pair_counts(evidence: dict) -> dict:
    """Counts over every epoch pair of one evidence file, in the form the pipeline publishes."""
    kinds, reasons = Counter(), Counter()
    for a, b in itertools.combinations(evidence["epochs"], 2):
        v = check_pair(a, b)
        kinds[v["kind"]] += 1
        reasons.update(v["codes"])
    return {"pairs": sum(kinds.values()), "comparisons": kinds["comparison"],
            "null_tests": kinds["null_test"], "refused": kinds["refused"], "refused_by_reason": dict(reasons)}


def refused_rows(evidence: dict) -> list[dict]:
    """One row per refused pair, with the facts needed to see why."""
    target = evidence.get("target", {})
    rows = []
    for a, b in itertools.combinations(evidence["epochs"], 2):
        v = check_pair(a, b)
        if v["comparable"]:
            continue
        rows.append({
            "target": target.get("id", ""), "detector": evidence.get("detector", ""),
            "obs_id_a": a["obs_id"], "obs_id_b": b["obs_id"],
            "mjd_a": a["mjd"], "mjd_b": b["mjd"],
            "wavelength_a_um": a["wavelength_um"], "wavelength_b_um": b["wavelength_um"],
            "dlambda_um": v["dlambda_um"], "dlambda_limit_um": v["dlambda_limit_um"],
            "reason_codes": ";".join(v["codes"]),
        })
    return rows


def naive_baseline(evidence: dict, spectrum: list[dict], sigma: float = DETECTION_SIGMA) -> dict:
    """What plain differencing reports on the clean epochs, compared with what the pair rule allows.

    spectrum holds the measured flux of each usable epoch (validation.json). We difference every
    pair of those fluxes with no wavelength rule and count the pairs that would be called a change
    at `sigma`. Pairs taken within the same visit (minutes apart) cannot show real variability of
    this size, so a large difference there is the star's spectrum, not a change in time.
    """
    by_id = {e["obs_id"]: e for e in evidence["epochs"]}
    out = Counter()
    largest_same_visit = 0.0
    for fa, fb in itertools.combinations(spectrum, 2):
        a, b = by_id[fa["obs_id"]], by_id[fb["obs_id"]]
        z = abs(fa["flux"] - fb["flux"]) / math.hypot(fa["flux_err"], fb["flux_err"])
        v = check_pair(a, b)
        hit = z >= sigma
        out["clean_pairs"] += 1
        out["naive_changes"] += hit
        out[f"{v['kind']}_pairs"] += 1
        out[f"naive_changes_in_{v['kind']}_pairs"] += hit
        same_visit = v["dt_days"] < SAME_VISIT_DAYS
        out["same_visit_pairs"] += same_visit
        out["naive_changes_within_same_visit"] += hit and same_visit
        if same_visit and v["kind"] == "refused":
            largest_same_visit = max(largest_same_visit, z)
    res = {k: int(out[k]) for k in ("clean_pairs", "naive_changes", "comparison_pairs", "null_test_pairs",
                                     "refused_pairs", "naive_changes_in_comparison_pairs",
                                     "naive_changes_in_null_test_pairs", "naive_changes_in_refused_pairs",
                                     "same_visit_pairs", "naive_changes_within_same_visit")}
    res["largest_same_visit_refused_sigma"] = round(largest_same_visit, 1)
    res["sigma"] = sigma
    return res

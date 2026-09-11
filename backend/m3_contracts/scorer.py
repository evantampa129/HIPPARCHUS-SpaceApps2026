"""Contract validators for the independent scorer's input/output records and the invariants they must satisfy.

Source: pre-pilot/STATISTICS.md, PROTOCOL.md sections 5-7, OFFLINE_ADAPTER.md (truth access after freeze).
VALIDATES records only. No scoring, no interval computation and no linking logic live here; the reference
Clopper-Pearson check used for numeric anchors is in the TESTS, not in this package.
"""
from . import common
from .constants import JOB_STATUSES

SCORER_FORBIDDEN_NAMES = common.ENGINE_PRIMITIVES | common.ENGINE_ENTRY_POINTS
NON_OK = tuple(s for s in JOB_STATUSES if s != "OK")


def validate_input(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("scorer.input", doc)]
    if errors:
        return errors
    if not doc["freeze"]["raw_results_frozen_at"] < doc["freeze"]["truth_opened_at"]:
        errors.append("SC-19 truth must be opened strictly after the raw results are frozen")
    seen = set()
    for row in doc["ledger"]:
        key = (row["block_id"], row["family"], row["arm"])
        if key in seen:
            errors.append(f"SC-22 duplicate ledger row {key}")
        seen.add(key)
        if row["status"] == "OK":
            if row["false_tracklets"] is None or row["input_sha256"] is None:
                errors.append(f"SC-03 OK row {key} needs a count and an input hash")
        elif row["false_tracklets"] is not None:
            errors.append(f"SC-03 non-OK row {key} must not carry a count (failure is not zero)")
    return errors


def _field_endpoint_errors(e, where):
    errs = []
    sc = e["status_counts"]
    cells = e["cells"]
    if cells["scheduled"] != sum(sc.values()):
        errs.append(f"SC-15 {where}: scheduled != sum of status counts")
    if cells["complete"] != sc["OK"] or cells["skipped"] != sc["SKIPPED"]:
        errs.append(f"SC-15 {where}: complete/skipped cells differ from status counts")
    if cells["attempted"] != cells["scheduled"] - sc["SKIPPED"]:
        errs.append(f"SC-15 {where}: attempted != scheduled - skipped")
    if cells["timeout"] != sc["TIMEOUT"] or cells["budget_exceeded"] != sc["BUDGET_EXCEEDED"]:
        errs.append(f"SC-15 {where}: timeout/budget cells differ from status counts")
    if cells["error"] != sum(sc[s] for s in ("INPUT_REJECTED", "MEMORY_CAP", "OUTPUT_CAP", "ENGINE_ERROR")):
        errs.append(f"SC-15 {where}: error cell != INPUT_REJECTED+MEMORY_CAP+OUTPUT_CAP+ENGINE_ERROR")
    n, big_n, k = cells["complete"], cells["scheduled"], e["false_fields"]
    den = e["complete_fraction"]["denominator"]
    if e["complete_fraction"]["numerator"] != k or den != n:
        errs.append(f"SC-06 {where}: complete-only fraction must be false_fields/complete")
    if not 0 <= k <= n:
        errs.append(f"SC-06 {where}: false_fields must lie in [0, complete]")
    b = e["censoring_bounds"]
    if (b["denominator"], b["numerator_lower"], b["numerator_upper"]) != (big_n, k, k + big_n - n):
        errs.append(f"SC-05 {where}: bounds must be k/N .. (k+N-n)/N with integer numerators")
    if e["false_tracklets"] < k:
        errs.append(f"SC-02 {where}: false tracklets cannot be fewer than false fields")
    if n == 0:
        if e["value_status"] != "UNDEFINED_ZERO_DENOMINATOR" or e["interval"] is not None:
            errs.append(f"SC-04 {where}: zero denominator must be reported as undefined, without an interval")
    else:
        if e["value_status"] != "DEFINED":
            errs.append(f"SC-04 {where}: positive denominator must be DEFINED")
        iv = e["interval"]
        if e["stratum"] == "ALL_STRATA_POOLED":
            if iv is not None or not e["descriptive_only"]:
                errs.append(f"SC-08 {where}: pooled heterogeneous strata are descriptive only (no interval)")
        elif iv is None:
            errs.append(f"SC-07 {where}: a defined within-stratum fraction needs its declared interval")
        else:
            if not 0 <= iv["lower"] <= k / n <= iv["upper"] <= 1:
                errs.append(f"SC-07 {where}: interval must contain k/n inside [0, 1]")
            if k == 0 and iv["lower"] != 0:
                errs.append(f"SC-20 {where}: 0/n must keep a lower limit of exactly 0 (report with interval)")
            if k == n and iv["upper"] != 1:
                errs.append(f"SC-07 {where}: n/n must keep an upper limit of exactly 1")
    return errs


def paired_outcomes(fields):
    """Recompute n00/n01/n10/n11 over matched complete pairs and the censoring bounds from per-field outcomes."""
    n00 = n01 = n10 = n11 = lower = upper = complete = 0
    for f in fields:
        x, y = f["left_false_field"], f["right_false_field"]
        if x is not None and y is not None:
            complete += 1
            n00 += int(not x and not y)
            n01 += int(not x and y)
            n10 += int(x and not y)
            n11 += int(x and y)
        lower += int(y if y is not None else False) - int(x if x is not None else True)
        upper += int(y if y is not None else True) - int(x if x is not None else False)
    return {"complete_pairs": complete, "n00": n00, "n01": n01, "n10": n10, "n11": n11,
            "difference_count_bounds": [lower, upper]}


def _paired_errors(p, where):
    errs = []
    got = paired_outcomes(p["fields"])
    if p["scheduled"] != len(p["fields"]):
        errs.append(f"SC-11 {where}: scheduled != number of listed field blocks")
    if len({f["block_id"] for f in p["fields"]}) != len(p["fields"]):
        errs.append(f"SC-11 {where}: duplicate field block in a paired contrast")
    for key, value in got.items():
        if p[key] != value:
            errs.append(f"SC-12 {where}: declared {key}={p[key]!r} but the field outcomes give {value!r}")
    if p["unit"] != "independently_generated_field_block":
        errs.append(f"SC-11 {where}: paired unit must be the field block")
    return errs


def _recall_errors(r, where):
    errs = []
    if r["denominator"]["value"] <= 0 or r["numerator"] > r["denominator"]["value"]:
        errs.append(f"SC-23 {where}: need 0 <= numerator <= denominator and denominator > 0")
    if r["conditional"] and r["denominator"]["definition"] != "eligible_inputs_by_actual_distinct_epochs_and_visits":
        errs.append(f"SC-23 {where}: conditional recall must be conditioned on eligible distinct epochs/visits")
    if r["detection_presence"]["numerator"] > r["detection_presence"]["denominator"]:
        errs.append(f"SC-16 {where}: detection presence numerator exceeds its denominator")
    if r["pooled_with"]:
        errs.append(f"SC-14 {where}: synthetic recall must not be pooled with {r['pooled_with']}")
    return errs


def _fdf_errors(f, where):
    errs = []
    if f["numerator"] != f["contaminated_majority_one_mover"] + f["junk"]:
        errs.append(f"SC-17 {where}: numerator must equal contaminated + junk")
    if f["denominator"] == 0:
        if f["value_status"] != "UNDEFINED_ZERO_DENOMINATOR":
            errs.append(f"SC-17 {where}: no final tracklets means the ratio is undefined")
    elif f["numerator"] > f["denominator"]:
        errs.append(f"SC-17 {where}: numerator exceeds denominator")
    return errs


def validate_output(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("scorer.output", doc)]
    if errors:
        return errors
    for i, e in enumerate(doc["field_endpoints"]):
        errors += _field_endpoint_errors(e, f"field_endpoints[{i}]")
    for i, p in enumerate(doc["paired_contrasts"]):
        errors += _paired_errors(p, f"paired_contrasts[{i}]")
    for i, r in enumerate(doc["recall_estimands"]):
        errors += _recall_errors(r, f"recall_estimands[{i}]")
    for i, f in enumerate(doc["false_discovery"]):
        errors += _fdf_errors(f, f"false_discovery[{i}]")
    fit = doc["candidate_fit_rate"]
    if fit["available"] and not fit["fit_level_telemetry_complete"]:
        errors.append("SC-10 candidate-fit rate needs complete fit-level telemetry")
    if not fit["available"] and not fit["reason"]:
        errors.append("SC-10 an unavailable candidate-fit rate needs a reason")
    return errors

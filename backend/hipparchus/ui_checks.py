"""The registry of every check the interface presents, and what each did in the three stored preset runs.

Pipeline stage: EXPLAIN (what a check is, where it is shown, and whether it ran).
Inputs : the stored evidence of the presets (submission/evidence/<preset>.json).
Outputs: `table(root)` = for each check and each preset, {"ran": n, "tripped": k} or {"not_possible": "<reason>"}.
Rule   : a check that ran zero times in a preset must carry a reason that starts with "not possible because", and that reason text
         must be the text the interface shows (it is looked up in the front-end source by the test). A check is never
         reported as passed when it did not run.
"ran" means the check was evaluated on that many items (epochs, pairs or comparisons); "tripped" means how many of them it flagged
or refused. A gate that is evaluated on every item counts every item as ran, so a gate that never tripped still shows its count.
"""
from __future__ import annotations

import json
from pathlib import Path

PRESETS = {"RW Aurigae": "rw_aur_spherex-d1", "Barnard's Star": "barnard_spherex-d6", "WISE 0855-0714": "wise0855_spherex-d6"}


# Count the issues with a given code over all epochs of an evidence file.
def _codes(ev, code):
    return sum(1 for e in ev["epochs"] for i in (e.get("issues") or []) if i.get("code", i.get("kind")) == code)


# Check that counts how many epochs have a given issue code.
def _epoch_gate(code):
    return lambda ev: (len(ev["epochs"]), _codes(ev, code))


# Refused-pair counts of an evidence file, or an empty dict.
def _refusals(ev):
    return ev.get("refused_pairs") or {}


def _pairs_seen(ev):
    """Every pair of two epochs of the detector goes through the pair gates; a refused pair can carry more than one reason, so the reasons are not summed."""
    n = len(ev["epochs"])
    return n * (n - 1) // 2


# Check that counts how many pairs were refused for a given reason.
def _pair_gate(reason):
    return lambda ev: (_pairs_seen(ev), _refusals(ev).get(reason, 0))


# Check over the comparison rows that carry a field, optionally counting those that trip a test.
def _over_comparisons(field, trip=None):
    # Count the rows that carry the field and how many of them trip the test.
    def fn(ev):
        rows = [c for c in ev["comparisons"] if c.get(field) is not None]
        return len(rows), (sum(1 for c in rows if trip(c)) if trip else None)     # None: this check reports a value, it does not flag
    return fn


# id, label, scope, function (evidence -> (ran, tripped)), the reason shown when it did not run, and a phrase of the interface that shows that reason
CHECKS = [
    ("epoch_off_edge", "Target inside the cutout", "epoch", _epoch_gate("off_edge"), None, None),
    ("epoch_flagged_pixels", "Pixels on the target not flagged by the pipeline", "epoch", _epoch_gate("flagged_pixels"), None, None),
    ("epoch_calibration_warning", "No calibration warning on the target", "epoch", _epoch_gate("calibration_warning"), None, None),
    ("epoch_nan_pixels", "No missing (NaN) values on the target", "epoch", _epoch_gate("nan_pixels"), None, None),
    ("epoch_bad_variance", "Variance present and positive", "epoch", _epoch_gate("bad_variance"), None, None),
    ("epoch_bad_wavelength", "Wavelength known at the target", "epoch", _epoch_gate("bad_wavelength"), None, None),
    ("epoch_wavelength_fallback", "Primary wavelength solution used", "epoch", _epoch_gate("wavelength_fallback"), None, None),
    ("pair_wavelength_rule", "Half-channel wavelength rule for a pair", "pair", _pair_gate("wavelength_mismatch"), None, None),
    ("pair_flagged_refusal", "A pair is refused when a flagged pixel sits on the target", "pair", _pair_gate("flagged_pixels"), None, None),
    ("pair_nan_refusal", "A pair is refused when values are missing", "pair", _pair_gate("nan_pixels"), None, None),
    ("pair_variance_refusal", "A pair is refused when the variance is unusable", "pair", _pair_gate("bad_variance"), None, None),
    ("significance_5_sigma", "Change called at 5 sigma or more", "comparison",
     lambda ev: (len(ev["comparisons"]), sum(1 for c in ev["comparisons"] if c.get("changed"))),
     "not possible because no pair of exposures passed the checks, so there is no comparison to test", "No valid comparison."),
    ("control_star", "Control star on the same frame", "comparison",
     _over_comparisons("control_star"),
     "not possible because no control star was measured on the frames of this target",
     "No control star, calibration not checked"),
    ("centroid_shift", "Centroid shift between the two epochs", "comparison", _over_comparisons("centroid_shift_arcsec"),
     "not possible because there is no comparison to measure a shift on", "No valid comparison."),
    ("same_visit_null_test", "Same-visit null test", "run",
     lambda ev: (len(ev.get("null_tests") or []), None),
     "not possible because exposures of one visit see the star at different wavelengths, so they fail the half-channel wavelength rule and cannot be compared",
     "Null test not possible for this target, because"),
]


# Load the stored evidence file of a preset.
def load(root: Path, preset_file: str) -> dict:
    return json.loads((Path(root) / "submission" / "evidence" / f"{preset_file}.json").read_text())


# Build the table of checks, with how many ran and how many tripped for each preset.
def table(root: Path) -> dict:
    out: dict = {}
    for cid, label, scope, fn, reason, _ui in CHECKS:
        row = {"label": label, "scope": scope}
        for name, f in PRESETS.items():
            ran, tripped = fn(load(root, f))
            row[name] = {"ran": ran, "tripped": tripped} if ran > 0 else {"ran": 0, "not_possible": reason}
        out[cid] = row
    return out

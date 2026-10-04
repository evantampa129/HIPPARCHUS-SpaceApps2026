"""Method v2 is frozen at ensemble-v2.1: the code hash, the constants and the stored counts are pinned.
A change here needs a new version name, a new validation and the owner's decision (docs/METHOD_V2.md)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from hipparchus import ensemble_v2 as ev

ROOT = Path(__file__).resolve().parents[2]
EVID = json.loads((ROOT / "submission" / "evidence" / "method_v2_validation.json").read_text())


def test_the_code_hash_is_the_validated_one():
    h = hashlib.sha256((ROOT / "backend" / "hipparchus" / "ensemble_v2.py").read_bytes()).hexdigest()
    assert h == EVID["frozen_code"]["ensemble_v2_sha256"]


def test_the_constants_are_frozen():
    assert ev.METHOD_VERSION == "ensemble-v2.1" == EVID["method"]
    c = EVID["frozen_code"]["constants"]
    live = {"DETECTION_SIGMA": 5.0, "MIN_STARS": ev.MIN_STARS, "MIN_MATCHED": ev.MIN_MATCHED, "RANK_ALPHA": ev.RANK_ALPHA, "Q_FDR": ev.Q_FDR, "CLIP": ev.CLIP,
            "SYSREM_MIN_STARS": ev.SYSREM_MIN_STARS, "SYSREM_MIN_EPOCHS": ev.SYSREM_MIN_EPOCHS}
    assert live == c
    assert (ev.MIN_POINTS_STAR, ev.MATCH_DLN, ev.MIN_EPOCHS, ev.N_BINS, ev.MIN_PER_BIN, ev.MAX_MATCHED) == (3, 1.0, 4, 4, 6, 15)


def test_the_committed_tables_reproduce_the_stored_v2_counts():
    changed = quiet = refused = 0
    for k, f in enumerate(EVID["fields"]):
        t = np.load(ROOT / "submission" / "method_v2" / "tables" / f"field_{k}.npz")
        lf, sg = ev.log_table(t["flux"], t["err"])
        pairs = ev.pairs_from_times(t["mjd"], list(range(len(t["mjd"]))))
        rows = ev.false_change_rate(lf, sg, t["mjd"], pairs)["rows"]
        v = [rows[i]["verdict"] for i in f["stable_columns"]]
        assert (v.count("changed"), v.count("quiet"), v.count("refused")) == (f["v2_changed"], f["v2_quiet"], f["v2_refused"])
        changed, quiet, refused = changed + v.count("changed"), quiet + v.count("quiet"), refused + v.count("refused")
    fc = EVID["false_change"]
    assert (changed, refused, changed + quiet) == (fc["v2_changed"], fc["v2_refused"], fc["v2_evaluated"])


def test_the_development_record_cites_the_three_methods_and_every_step():
    text = (ROOT / "docs" / "METHOD_V2.md").read_text()
    for needle in ("Honeycutt, R. K. 1992", "PASP 104, 435", "Sokolovsky", "MNRAS 464, 274", "Tamuz", "MNRAS 356, 1466",
                   "validation_run1_ensemble-v2.0.json", "calibration_fields_attempt1_no_field_passed.json", "MIN_POINTS_STAR", "Gaia-stable"):
        assert needle in text
    for name in ("validation_run1_ensemble-v2.0.json", "calibration_fields_attempt1_no_field_passed.json"):
        assert (ROOT / "submission" / "method_v2" / name).exists()


def test_the_record_states_the_honest_reading():
    text = (ROOT / "docs" / "METHOD_V2.md").read_text()
    assert "does not beat the central floor" in text and "48 of 91" in text and "x1.5" in text

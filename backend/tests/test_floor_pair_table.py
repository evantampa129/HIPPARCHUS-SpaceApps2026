# Tests for the table of floor pairs: its counts, and that the stored file is what the script builds.
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


# Import the table script and build the table in memory.
def _built():
    sys.path.insert(0, str(ROOT / "backend" / "scripts"))
    import make_floor_pair_table as m
    return m.build()


def test_counts_are_honest_and_ordered():
    b = _built()
    n = b["n_at_or_above_rule"]
    assert b["n_pairs"] == 8 and n["stat"] == 8 and n["stat"] >= n["central"] >= n["conservative"]
    assert (n["central"], n["conservative"]) == (7, 2)
    assert b["rule_sigma"] == 5.0


def test_the_stored_file_is_what_the_script_builds():
    stored = json.loads((ROOT / "submission/evidence/floor_pair_table.json").read_text())
    assert stored == _built()

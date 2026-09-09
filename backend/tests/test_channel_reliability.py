"""Per-channel reliability: the stored summary agrees with the published epoch counts and the figure exists."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import make_channel_reliability as mcr

EVID = ROOT / "submission" / "evidence"


def test_counts_agree_with_the_published_evidence():
    stored = json.loads((EVID / "channel_reliability.json").read_text())["targets"]
    for tid, _name, det in mcr.TARGETS:
        ev = json.loads((EVID / f"{tid}_{det}.json").read_text())
        t = stored[tid]
        assert t["epochs"] == ev["n_epochs"] and t["usable"] == ev["n_usable"]
        assert sum(r["epochs"] for r in t["channels"]) == ev["n_epochs"]
        assert all(r["in_accepted_pair"] <= r["usable"] <= r["epochs"] for r in t["channels"])
        # The recomputed table is the stored one: the script is deterministic.
        assert mcr.channels(ev)["channels"] == t["channels"]


def test_figure_is_present():
    assert (ROOT / "report" / "figures" / "channel_reliability.png").stat().st_size > 10_000

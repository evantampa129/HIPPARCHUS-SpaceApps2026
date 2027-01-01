"""Per-channel reliability of the stored epochs: how many survive the quality checks, and how many reach an accepted pair.

Stage: Verify (a summary of the stored evidence; no pixels are read).
Inputs : submission/evidence/{rw_aur_spherex-d1,barnard_spherex-d6,wise0855_spherex-d6}.json
Outputs: submission/evidence/channel_reliability.json and report/figures/channel_reliability.png

A "channel" here is a wavelength bin of one channel width (the median bandwidth_um of the epochs of
that target) across the detector's range. These are not the official SPHEREx band edges, which we do
not use. For each bin we count the epochs, the epochs without a rejecting flag ("usable"), and the
usable epochs that belong to at least one accepted comparison.

    backend/.venv/bin/python backend/scripts/make_channel_reliability.py
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Repository root, the stored evidence and the figure this script writes.
ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "submission" / "evidence"
FIG = ROOT / "report" / "figures" / "channel_reliability.png"
# Target id, display name and detector of the three stored runs.
TARGETS = [("rw_aur", "RW Aurigae", "spherex-d1"), ("barnard", "Barnard's Star", "spherex-d6"),
           ("wise0855", "WISE 0855-0714", "spherex-d6")]


def channels(ev: dict) -> dict:
    """Bin one target's epochs by wavelength and count them."""
    eps = ev["epochs"]
    width = statistics.median(e["bandwidth_um"] for e in eps)
    obs = eps[0]["provenance"]["obs"]
    lo, hi = obs["em_min_um"], obs["em_max_um"]
    n = max(1, round((hi - lo) / width))
    edges = np.linspace(lo, hi, n + 1)
    paired = {x for c in ev["comparisons"] for x in (c["a"], c["b"])}
    rows = [{"lo_um": float(edges[i]), "hi_um": float(edges[i + 1]), "epochs": 0, "usable": 0, "in_accepted_pair": 0}
            for i in range(n)]
    for e in eps:
        # We clip the last edge into the final bin so an epoch at the detector limit is still counted.
        i = min(max(int(np.searchsorted(edges, e["wavelength_um"], side="right")) - 1, 0), n - 1)
        rows[i]["epochs"] += 1
        rows[i]["usable"] += int(e["usable"])
        rows[i]["in_accepted_pair"] += int(e["obs_id"] in paired)
    return {"channel_width_um": width, "n_channels": n, "channels": rows}


# Summarise all three targets, draw one panel each and write the JSON next to the evidence.
def main():
    out = {"label": "MEASURED summary of stored evidence (engineering, not a calibration)",
           "caveat": ("Three targets on two detectors (D1, D6) only. Flags depend on the target's brightness and field, so a channel's "
                      "reliability here is not a property of the channel alone. Channels are bins of one channel width, not the "
                      "official band edges."), "targets": {}}
    fig, axs = plt.subplots(1, 3, figsize=(9.0, 2.7), sharey=True, constrained_layout=True)
    for ax, (tid, name, det) in zip(axs, TARGETS):
        ev = json.loads((EVID / f"{tid}_{det}.json").read_text())
        ch = channels(ev)
        out["targets"][tid] = {"name": name, "detector": det.upper(), **ch,
                               "epochs": sum(r["epochs"] for r in ch["channels"]),
                               "usable": sum(r["usable"] for r in ch["channels"]),
                               "in_accepted_pair": sum(r["in_accepted_pair"] for r in ch["channels"])}
        mid = np.array([(r["lo_um"] + r["hi_um"]) / 2 for r in ch["channels"]])
        w = ch["channel_width_um"] * 0.9
        ax.bar(mid, [r["epochs"] for r in ch["channels"]], w, color="0.85", label="all epochs")
        ax.bar(mid, [r["usable"] for r in ch["channels"]], w * 0.66, color="C0", label="no rejecting flag")
        ax.bar(mid, [r["in_accepted_pair"] for r in ch["channels"]], w * 0.33, color="k", label="in an accepted pair")
        ax.set_title(f"{name} ({det[-2:].upper()})", fontsize=8)
        ax.set_xlabel("wavelength channel (µm)")
    axs[0].set_ylabel("epochs per channel")
    axs[0].legend(fontsize=6.5, frameon=False)
    fig.suptitle("Epochs that survive the quality checks, per wavelength channel (stored evidence)", fontsize=8.5)
    fig.savefig(FIG, dpi=200)
    (EVID / "channel_reliability.json").write_text(json.dumps(out, indent=1) + "\n")
    for tid, t in out["targets"].items():
        print(tid, t["n_channels"], "channels", t["epochs"], "epochs", t["usable"], "usable", t["in_accepted_pair"], "in pairs")


if __name__ == "__main__":
    main()

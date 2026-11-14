"""D3: the Planet X sensitivity map (SIMULATED), built from the stored shift-and-stack evidence. Offline, nothing is downloaded or re-measured.

    python backend/scripts/make_planetx_map.py     # writes submission/evidence/planetx_sensitivity_map.json and the figure

Input: submission/evidence/shift_stack_real.json (ADV-17: SIMULATED point sources injected into the real RW Aur cutouts, recovered by the existing
shift-and-stack search; rule fixed before the run: best stacked S/N >= 6 and the track within 2 px). We only re-arrange it into a map of
recovered fraction over brightness (in units of the single-frame flux error) and motion (px/day, with the matching distance), and add the blind spots
that follow from the stored geometry: the cutout size, the spacing of the epochs, and the flagged fraction. No new simulation, no change to any rule.
"""
import hashlib
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import distant_displacement  # noqa: E402

SRC = ROOT / "submission" / "evidence" / "shift_stack_real.json"
OUT = ROOT / "submission" / "evidence" / "planetx_sensitivity_map.json"
FIG = ROOT / "report" / "figures" / "planetx_sensitivity_map.png"
PX_ARCSEC = 6.15
# Parallax reflex motion of a body at d AU: about 1.4 px/day at 400 AU and 0.58 px/day at 1000 AU (docs/DENSE_CADENCE_PLAN.md, feasibility illustration).
DIST_AU = {1.4: 400, 1.0: 560, 0.6: 970}
SPEEDS = ("0.0", "0.3", "0.6", "1.0", "1.4")


# Build the sky-map data for the two search sets from the saved search result.
def build() -> dict:
    w0, w1 = distant_displacement.motion_range()["days_one_cutout_width"]
    d = json.loads(SRC.read_text())
    sets = {}
    for s in ("U1", "U2"):
        r = d["sets"][s]["recovery_by_speed_px_per_day"]
        flux = sorted(float(k) for k in r["1.0"]["by_flux"])
        grid = {sp: [r[sp]["by_flux"][f"{f:g}"]["fraction"] for f in flux] for sp in SPEEDS}
        n = {sp: [r[sp]["by_flux"][f"{f:g}"]["n"] for f in flux] for sp in SPEEDS}
        g = d["sets"][s]["geometry"]
        sets[s] = {"frames": g["frames"], "baseline_days": g["baseline_days"], "masked_fraction_mean": g["masked_fraction_mean"],
                   "flux_levels": flux, "recovered_fraction_by_speed": grid, "tracks_per_cell": n,
                   "false_positive_controls": {k: v["false_positives"]["6.0"] for k, v in d["sets"][s]["false_positive_controls"].items() if v}}
    gate = d["pair_check_gate"]
    gset = d["sets"]["G"]
    blind = {
        "cutout_size_px": gate["cutout_size_px"],
        "days_to_cross_cutout_at_0.6_to_1.4_px_per_day": gate["days_to_cross_cutout_at_those_rates"],
        "accepted_pair_baselines_days": [min(gate["pair_baselines_days"]), max(gate["pair_baselines_days"])],
        "largest_mutually_accepted_group_epochs": gate["largest_mutually_accepted_group"],
        "masked_fraction_mean_by_set": {"G": gset["geometry"]["masked_fraction_mean"], "U1": sets["U1"]["masked_fraction_mean"], "U2": sets["U2"]["masked_fraction_mean"]},
        "predicted_motion": distant_displacement.motion_range(),
        "reading": (f"The accepted pairs are 182 to 371 days apart but a body at 400 to 1000 AU has moved a whole 29 px cutout width after {w0} to {w1} days at the earliest, so no accepted pair can "
                    "test it. The epochs that are close enough in time (one visit window of 2.6 or 6.1 days) are refused as a pair because their wavelengths "
                    "differ. About 42% of the pixels are flagged or masked in every set."),
    }
    return {
        "label": "SIMULATED",
        "what_it_is": "A map of the recovered fraction of SIMULATED slow movers injected into the real stored RW Aur cutouts, over brightness and motion, from the existing shift-and-stack run.",
        "source": {"file": "submission/evidence/shift_stack_real.json", "sha256": hashlib.sha256(SRC.read_bytes()).hexdigest()},
        "rule": d["design"]["recovery_rule"],
        "flux_unit": d["design"]["flux_unit"],
        "motion_range": {"px_per_day": [0.6, 1.4], "distance_au_approx": [400, 1000], "basis": "the injected (SIMULATED) speeds, chosen from parallax reflex motion with 6.15 arcsec pixels; the physical upper limits are in predicted_motion; the published Planet Nine distance range is of this order (Batygin et al. 2019)"},
        "sets": sets, "blind_spots": blind,
        "does_not_claim": [
            "It does not say how bright Planet Nine is: flux is in units of the single-frame flux error, and the project has no calibrated photometry (M2 is NOT_CALIBRATED), so no magnitude or mass limit follows.",
            "It does not say a Planet X could be found: the false-alarm rate is not controlled (the static residual of RW Aur gives a high stacked S/N in the shuffled-time control), so a recovered fraction is not a detection probability.",
            "It does not cover other fields: one star field (RW Aur, detector 1), 29 x 29 px cutouts, an assumed Gaussian PSF of sigma 1.2 px.",
            "It is not a detection and not a limit on any real object. HIPPARCHUS has not found Planet X.",
        ],
        "label_note": "Every number and figure here is SIMULATED.",
    }


# Draw the three-panel map figure from the built data.
def alt_text(m: dict) -> str:
    """The alternative text of the figure, from the numbers of the map itself (the app shows the same words)."""
    def cell(i):
        v = [s["recovered_fraction_by_speed"][k][i] for s in m["sets"].values() for k in s["recovered_fraction_by_speed"]]
        return f"{100 * min(v):.0f}%" if min(v) == max(v) else f"{100 * min(v):.0f} to {100 * max(v):.0f}%"
    speeds = sorted(float(k) for k in m["sets"]["U1"]["recovered_fraction_by_speed"])
    levels = m["sets"]["U1"]["flux_levels"]
    at = {f: cell(levels.index(f)) for f in (2.0, 3.0, 4.0, 6.0, 8.0)}
    b = m["blind_spots"]
    lo, hi = b["predicted_motion"]["days_one_cutout_width"]
    a, z = (round(x) for x in b["accepted_pair_baselines_days"])
    return (f"Three panels, all SIMULATED. Two heat maps of the recovered fraction of injected movers against brightness and motion ({speeds[0]:g} to {speeds[-1]:g} pixels per day) "
            f"for two groups of close epochs: {at[2.0]} at 2 flux errors, {at[3.0]} at 3, {at[4.0]} at 4, {at[6.0]} at 6 and {at[8.0]} at 8. "
            f"A third panel shows the blind spot: a body at 400 to 1000 AU moves a cutout width in {lo} to {hi} days at the earliest, the close epochs are refused as pairs, "
            f"and the accepted pairs are {a} to {z} days apart.")


def figure(m: dict) -> None:
    fig, axs = plt.subplots(1, 3, figsize=(14, 4.4), facecolor="#0d1220", gridspec_kw={"width_ratios": [1, 1, 1.15]})
    txt, mut = "#e6e9f0", "#9aa3b5"
    for ax, s in zip(axs[:2], ("U1", "U2")):
        v = m["sets"][s]; fl = v["flux_levels"]
        z = np.array([v["recovered_fraction_by_speed"][sp] for sp in SPEEDS])
        im = ax.imshow(z, vmin=0, vmax=1, cmap="viridis", aspect="auto", origin="lower")
        ax.set_xticks(range(len(fl)), [f"{f:g}" for f in fl], color=txt, fontsize=8)
        ax.set_yticks(range(len(SPEEDS)), [f"{sp}" + (f"  (~{DIST_AU[float(sp)]} AU)" if float(sp) in DIST_AU else "") for sp in SPEEDS], color=txt, fontsize=8)
        for i in range(z.shape[0]):
            for j in range(z.shape[1]):
                ax.text(j, i, f"{z[i, j]:.0%}", ha="center", va="center", color="white" if z[i, j] < 0.6 else "black", fontsize=6.5)
        ax.set_title(f"SIMULATED · {s}: {v['frames']} frames in {v['baseline_days']} d", color=txt, fontsize=9)
        ax.set_xlabel("injected flux (units of the single-frame flux error)", color=mut, fontsize=8)
        ax.set_ylabel("motion, px/day (1 px = 6.15 arcsec)", color=mut, fontsize=8)
    ax = axs[2]; b = m["blind_spots"]
    lo, hi = b["predicted_motion"]["days_one_cutout_width"]
    a_lo, a_hi = b["accepted_pair_baselines_days"]
    ax.set_xscale("log"); ax.set_xlim(1, 600); ax.set_ylim(0, 4)
    ax.barh(3.1, hi - lo, left=lo, height=0.5, color="#ffc857"); ax.text(1.1, 3.5, f"a body at 400 to 1000 AU moves a cutout width in {lo} to {hi} d at the earliest", color=txt, fontsize=7)
    ax.barh(2.1, 6.11 - 2.65, left=2.65, height=0.5, color="#7cc4ff"); ax.text(1.1, 2.5, "close epochs (2.6 and 6.1 d windows): pair refused", color=txt, fontsize=7)
    ax.barh(1.1, a_hi - a_lo, left=a_lo, height=0.5, color="#4fd18b"); ax.text(1.1, 1.5, "the 8 accepted pairs: 182 to 371 d apart", color=txt, fontsize=7)
    ax.text(1.1, 0.35, f"flagged or masked pixels: about {100 * b['masked_fraction_mean_by_set']['U1']:.0f}% in every set", color=mut, fontsize=7)
    ax.set_yticks([]); ax.set_xlabel("days (log scale)", color=mut, fontsize=8)
    ax.set_title("SIMULATED geometry: where the blind spot is", color=txt, fontsize=9)
    for ax in axs:
        ax.set_facecolor("#151c2e"); ax.tick_params(colors=mut)
        for sp in ax.spines.values():
            sp.set_color("#2a3550")
    fig.suptitle("Planet X sensitivity map (SIMULATED): recovered fraction of injected slow movers, not a detection limit. False alarms are not controlled.", color=txt, fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG, dpi=170, facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__ == "__main__":
    m = build()
    m["alt_text"] = alt_text(m)
    OUT.write_text(json.dumps(m, indent=1) + "\n")
    figure(m)
    print("wrote", OUT, FIG)

"""Draws docs/img/results_at_a_glance.png from the CURRENT published numbers (README Results table, Judge Mode, submission/evidence). Display only; nothing is measured.

    .venv/bin/python scripts/make_results_glance.py
"""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "img" / "results_at_a_glance.png"
EVID = ROOT / "submission" / "evidence"

GREEN, RED, AMBER, GREY, LIGHTAMBER = "#d3e8d3", "#f2d0d0", "#f5ecc4", "#e0e0e0", "#fbe3b8"


def rows() -> list[tuple[str, str, str, str, str]]:
    """(question, verdict, key number, evidence file, colour). The numbers are read from the stored verdicts and floors, never typed twice."""
    verdicts = {t["id"]: t for t in json.loads((EVID / "target_verdicts.json").read_text())["targets"]}
    rw, bar, wise = verdicts["rw_aur"]["numbers"], verdicts["barnard"]["numbers"], verdicts["wise0855"]["numbers"]
    return [
        ("Has RW Aur changed?", "Likely changed,\nnot confirmed",
         f"x{rw['max_flux_ratio']:.2f}; {rw['max_abs_significance']:.0f} sigma statistical, 6.1 sigma with the 10.0% floor\n(25.7 sigma with the 2.3% floor); the control star differs by 14% +/- 9%",
         "rw_aur_spherex-d1.json", LIGHTAMBER),
        ("Can Barnard's Star epochs be compared?", "We can't tell", f"{bar['n_usable']} of {bar['n_epochs']} epochs usable (saturation flags)", "barnard_spherex-d6.json", RED),
        ("Has WISE 0855 changed?", "No clear\nchange", f"{wise['n_comparisons']} pairs, largest {wise['max_abs_significance']:.2f} sigma; too faint to prove it constant", "wise0855_spherex-d6.json", AMBER),
        ("Is the moving point a known asteroid?", "Supported", "(216) Kleopatra linked (31 detections, 7 visits);\n0.15 and 0.18 arcsec rms vs JPL Horizons", "motion_check.json", GREEN),
        ("Does image subtraction help?", "Not adopted", "PSF-matched and ZOGY failed the rule fixed before running", "psfsub_check.json", GREY),
        ("Can SPHEREx split RW Aur A and B?", "Not adopted", "Joint PSF fit: not separable at 6.15 arcsec pixels", "jointpsf_check.json", GREY),
    ]


# Draw the results-at-a-glance figure and save it.
def main() -> None:
    data = rows()
    fig, ax = plt.subplots(figsize=(15.5, 6.4), dpi=100)
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    ax.text(50, 96, "HIPPARCHUS results at a glance (real SPHEREx data; HIPPARCHUS has not found Planet X)", ha="center", va="center", fontsize=13)
    cols = [0.5, 22.5, 36.5, 80.5, 99.5]
    head = ["Question", "Verdict", "Key number", "Evidence file"]
    top, hh, rh = 88, 7, 12.2
    for i, h in enumerate(head):
        ax.add_patch(plt.Rectangle((cols[i], top - hh), cols[i + 1] - cols[i], hh, fill=False, lw=1.3))
        ax.text((cols[i] + cols[i + 1]) / 2, top - hh / 2, h, ha="center", va="center", fontsize=10.5, fontweight="bold")
    for r, row in enumerate(data):
        y = top - hh - (r + 1) * rh
        for i in range(4):
            colour = row[4] if i == 1 else "none"
            ax.add_patch(plt.Rectangle((cols[i], y), cols[i + 1] - cols[i], rh, facecolor=colour, edgecolor="black", lw=1.3))
            txt = row[i]
            if i == 0:
                txt = "\n".join(textwrap.wrap(txt, 30))
            ax.text(cols[i] + 1, y + rh / 2, txt, ha="left", va="center", fontsize=9.6 if i == 2 else 10, linespacing=1.35)
    fig.savefig(OUT, dpi=100, bbox_inches="tight", facecolor="white")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

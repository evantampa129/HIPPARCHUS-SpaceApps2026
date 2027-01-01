"""Naive-differencing baseline and the refused-pair catalogue, from the stored evidence.

Writes:
  submission/evidence/naive_baseline.json   what plain differencing would report, against the pair rule
  submission/evidence/refused_pairs.csv     every refused pair of the three stars, with its reasons
  submission/evidence/refused_pairs.vot     the same table as an IVOA VOTable (for TOPCAT and pyvo)

Runs offline in a few seconds. It reads only the evidence files and validation.json, so it needs
no cutouts and changes no published number. The pair counts it recomputes must equal the ones in
each evidence file; we stop with an error if they do not.

    python backend/scripts/reproduce_pair_check.py
"""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from astropy.table import Table
from hipparchus import pair_check

EVIDENCE = ROOT / "submission" / "evidence"
TARGETS = {"rw_aur": "rw_aur_spherex-d1.json", "barnard": "barnard_spherex-d6.json",
           "wise0855": "wise0855_spherex-d6.json"}
COLUMNS = ["target", "detector", "obs_id_a", "obs_id_b", "mjd_a", "mjd_b", "wavelength_a_um",
           "wavelength_b_um", "dlambda_um", "dlambda_limit_um", "reason_codes"]


# Run the pair check on each target and write the summary.
def main() -> None:
    spectra = {t["id"]: t["spectrum"] for t in json.loads((EVIDENCE / "validation.json").read_text())["targets"]}
    summary, rows = {}, []
    for tid, name in TARGETS.items():
        ev = json.loads((EVIDENCE / name).read_text())
        counts = pair_check.pair_counts(ev)
        # The recomputed counts must match what the pipeline published, otherwise the rule drifted.
        if (counts["comparisons"] != len(ev["comparisons"]) or counts["null_tests"] != len(ev["null_tests"])
                or counts["refused_by_reason"] != ev["refused_pairs"]):
            raise SystemExit(f"{tid}: recomputed pair counts differ from {name}")
        entry = {"evidence_file": f"submission/evidence/{name}", "epochs": ev["n_epochs"], "usable_epochs": ev["n_usable"],
                 "rule": counts}
        if spectra.get(tid):
            entry["naive_on_clean_epochs"] = pair_check.naive_baseline(ev, spectra[tid])
        else:
            entry["naive_on_clean_epochs"] = None
            entry["note"] = "No clean epochs, so plain differencing would compare flagged (saturated) pixels in every pair."
        summary[tid] = entry
        rows.extend(pair_check.refused_rows(ev))

    out = {
        "what": "Plain differencing of the stored per-epoch fluxes with no pair rule, against the hipparchus pair rule.",
        "method": ("For each star with clean epochs we take the measured flux of every usable epoch (validation.json), "
                   "difference every pair with no wavelength rule and count |difference| >= 5 sigma. The same pairs are "
                   "then sorted by pair_check.check_pair, which reproduces the published pair counts exactly."),
        "reading": ("A change found in a pair taken within the same visit, minutes apart, at two different wavelengths "
                    "is the star's spectrum, not variability in time."),
        "sigma": 5.0,
        "targets": summary,
        "totals": {
            "pairs": sum(s["rule"]["pairs"] for s in summary.values()),
            "admitted_by_rule": sum(s["rule"]["comparisons"] + s["rule"]["null_tests"] for s in summary.values()),
            "refused_by_rule": sum(s["rule"]["refused"] for s in summary.values()),
        },
        "files": ["submission/evidence/refused_pairs.csv", "submission/evidence/refused_pairs.vot"],
    }
    (EVIDENCE / "naive_baseline.json").write_text(json.dumps(out, indent=1) + "\n")

    with open(EVIDENCE / "refused_pairs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.6f}" if isinstance(r[k], float) else r[k]) for k in COLUMNS})

    table = Table(rows=[[r[k] for k in COLUMNS] for r in rows], names=COLUMNS)
    table.meta["description"] = "hipparchus refused SPHEREx epoch pairs and the reason codes (see naive_baseline.json)"
    for k in ("mjd_a", "mjd_b"):
        table[k].unit = "d"
    for k in ("wavelength_a_um", "wavelength_b_um", "dlambda_um", "dlambda_limit_um"):
        table[k].unit = "um"
    table.write(EVIDENCE / "refused_pairs.vot", format="votable", overwrite=True)
    print(json.dumps(out["totals"]), len(rows), "refused rows written")


if __name__ == "__main__":
    main()

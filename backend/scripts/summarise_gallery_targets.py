"""Summarise the F1 gallery-target runs (owner 2026-12-15) into submission/experiments/gallery_targets/summary.json.

The runs themselves (GET /analyze, limit=24, the UNCHANGED pipeline, live archive) are kept in local/f1/ and their cutouts in data/cache_f1 (both untracked).
Nothing is picked by hand: the verdict class is a function of the pipeline result only.
    python backend/scripts/summarise_gallery_targets.py local/f1 --write
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
NAMES = {"ab_aur": "AB Aurigae", "t_tau": "T Tauri", "hl_tau": "HL Tauri", "v1057_cyg": "V1057 Cygni", "ab_dor": "AB Doradus", "polaris": "Polaris", "vega": "Vega"}
KINDS = {"ab_aur": "young Herbig Ae star, variable", "t_tau": "prototype T Tauri star, variable", "hl_tau": "young star with a disc, variable", "v1057_cyg": "FU Orionis-type star, variable",
         "ab_dor": "bright young active star", "polaris": "bright Cepheid variable", "vega": "bright photometric standard star"}

# Plain-language verdict class of one gallery target.
def verdict_class(r):
    comps = r.get("comparisons") or []
    if r["n_usable"] == 0 or not comps:
        return "We can't tell"
    ch = [c for c in comps if c.get("changed")]
    return "Changed" if ch else "No clear change"

# Summarise every gallery target from the ledger, printing it or writing it to file.
def main(src, write):
    led = json.loads((Path(src) / "ledger.json").read_text())
    rows = []
    for tid, l in led.items():
        r = json.loads((Path(src) / f"{tid}.json").read_text())
        comps = r.get("comparisons") or []
        ratios = [c["flux_ratio"] for c in comps if c.get("flux_ratio")]
        rows.append({"id": tid, "name": NAMES[tid], "kind": KINDS[tid], "ra": l["ra"], "dec": l["dec"], "detector": l["detector"], "epoch_limit": 24,
                     "epochs": r["n_epochs"], "usable_epochs": r["n_usable"], "comparable_pairs": len(comps), "pairs_flagged_changed": sum(1 for c in comps if c.get("changed")),
                     "largest_ratio": round(max(ratios), 3) if ratios else None, "refused_pairs_by_reason": r["refused_pairs"],
                     "cutouts": l["files"], "bytes": l["bytes"], "verdict_class": verdict_class(r), "generated_at": r.get("generated_at")})
    out = {"note": "Pipeline output only; no verdict was chosen. Gaia DR4 labels were NOT checked (no DR4 query was made), so no star here is claimed as a DR4-labelled stable star.",
           "pipeline": "unchanged; GET /analyze with limit=24 on the detector with the most exposures; cutouts retrieved live from IRSA",
           "total_cutouts": sum(x["cutouts"] for x in rows), "total_bytes": sum(x["bytes"] for x in rows), "cap_bytes": 10**9, "targets": rows}
    text = json.dumps(out, indent=1) + "\n"
    if write: (ROOT / "submission/experiments/gallery_targets/summary.json").write_text(text)
    else: print(text)

if __name__ == "__main__":
    main(sys.argv[1], "--write" in sys.argv)

"""Phase 1 of docs/EXPERIMENTS_DATA.md: SIA listings only (no cutouts). Positions are fixed in this file before the listing is read."""
from __future__ import annotations
import json, sys, time
from datetime import UTC, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import run_benchmark as rb
import run_blind_test as bt
import method_v2_calibrate as mc
from hipparchus import archive

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "experiments" / "coverage_check.json"
CACHE = archive.DATA_DIR / "cache" / "method_v2_deep"
# Deep-field and all-sky listing positions as (name, RA, Dec) in degrees, fixed before any listing is read.
DEEP = [("NEP-1", 270.0, 66.6), ("NEP-2", 264.0, 66.0), ("NEP-3", 276.0, 67.2),
        ("SEP-1", 90.0, -71.4), ("SEP-2", 84.0, -70.8), ("SEP-3", 96.0, -72.0)]
ALLSKY = [("sky-1", 150.0, 35.0), ("sky-2", 200.0, 40.0), ("sky-3", 330.0, 30.0),
          ("sky-4", 40.0, -35.0), ("sky-5", 120.0, -30.0), ("sky-6", 235.0, 28.0)]


# Query the archive listing at each position and write the exposure counts per detector.
def main():
    if OUT.exists():
        sys.exit("coverage_check.json exists")
    CACHE.mkdir(parents=True, exist_ok=True)
    avoid = bt.measured_positions()
    budget = rb.Budget(40 * 60)
    rows = []
    for kind, lst in (("deep", DEEP), ("all-sky", ALLSKY)):
        for name, ra, dec in lst:
            near = [round(bt.sep_deg(ra, dec, a, c), 2) for a, c in avoid if bt.sep_deg(ra, dec, a, c) <= 1.0]
            q = rb.sia_query(ra, dec, budget, online=True, cache=CACHE)
            per: dict[str, int] = {}
            for o in q["observations"]:
                per[o["detector"]] = per.get(o["detector"], 0) + 1
            rows.append({"name": name, "kind": kind, "ra": ra, "dec": dec, "abs_b_deg": round(abs(mc.galactic_b(ra, dec)), 1),
                         "within_1deg_of_repository_position": bool(near), "n_exposures_total": len(q["observations"]),
                         "per_detector": per, "n_exposures_largest_detector": max(per.values()) if per else 0,
                         "sources": [{"release": s["release"], "sha256": s["sha256"]} for s in q["sources"]]})
            print(rows[-1]["name"], rows[-1]["n_exposures_total"], per, flush=True)
    import statistics as st
    # Median of one column over the rows of one kind.
    med = lambda k, key: st.median([r[key] for r in rows if r["kind"] == k])
    res = {"title": "Phase 1 coverage check (SIA listings only, no cutouts; calibration data, not blind)", "run_utc": datetime.now(UTC).isoformat(timespec="seconds"),
           "route": "IRSA SIA (same listing the pipeline uses), releases " + ", ".join(archive.COLLECTIONS), "rows": rows,
           "median_exposures_largest_detector": {"deep": med("deep", "n_exposures_largest_detector"), "all-sky": med("all-sky", "n_exposures_largest_detector")},
           "median_exposures_total": {"deep": med("deep", "n_exposures_total"), "all-sky": med("all-sky", "n_exposures_total")}}
    # Compare the deep and all-sky medians against the go/no-go rule.
    d, a = res["median_exposures_largest_detector"]["deep"], res["median_exposures_largest_detector"]["all-sky"]
    res["ratio_deep_over_all_sky"] = round(d / a, 2) if a else None
    res["deviation_from_plan"] = ("The SIA listing gives only the wavelength range of the whole detector; the wavelength at the target pixel is read from the cutout. "
                                  "The same-wavelength group therefore cannot be computed from listings. The go/no-go ratio is evaluated on the number of exposures on the best detector, "
                                  "the quantity the group size scales with in the baseline (groups of 4-5 from 64-86 exposures); phase 3 measures the real group size.")
    res["go"] = bool(a and d >= 3 * a)
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("median_exposures_largest_detector", "median_exposures_total", "ratio_deep_over_all_sky", "go")}))

if __name__ == "__main__":
    main()

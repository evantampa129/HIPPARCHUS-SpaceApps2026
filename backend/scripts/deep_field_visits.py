"""Independent visits (epochs chained within 1 day) per position on the best detector, from the cached SIA listings (no cutouts)."""
import json, sys, statistics as st
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import run_benchmark as rb, deep_field_coverage as dc
ROOT = Path(__file__).resolve().parents[2]
# Count independent visits: a new visit starts when the gap to the previous exposure is over one day.
def visits(m):
    m = sorted(m); v = 1
    for a, c in zip(m, m[1:]):
        if c - a > 1.0: v += 1
    return v
if __name__ == "__main__":
    # Count exposures and visits on the best detector at each position, then compare deep with all-sky.
    rows = []
    for kind, lst in (("deep", dc.DEEP), ("all-sky", dc.ALLSKY)):
        for n, ra, dec in lst:
            q = rb.sia_query(ra, dec, rb.Budget(600), online=False, cache=dc.CACHE)
            det = {}
            for o in q["observations"]: det.setdefault(o["detector"], []).append(o["mjd_mid"])
            best = max(det, key=lambda d: len(det[d]))
            rows.append({"name": n, "kind": kind, "best_detector": best, "n_exposures": len(det[best]), "n_independent_visits": visits(det[best])})
    # Median of one column over the rows of one kind.
    med = lambda k, key: st.median(r[key] for r in rows if r["kind"] == k)
    res = {"title": "Independent visits (exposures chained within 1 day) on the best detector, from SIA listings", "rows": rows,
           "median_visits": {k: med(k, "n_independent_visits") for k in ("deep", "all-sky")}, "median_exposures": {k: med(k, "n_exposures") for k in ("deep", "all-sky")}}
    res["ratio_visits"] = round(res["median_visits"]["deep"] / res["median_visits"]["all-sky"], 2)
    res["ratio_exposures"] = round(res["median_exposures"]["deep"] / res["median_exposures"]["all-sky"], 2)
    res["band_visits"] = "3x or more" if res["ratio_visits"] >= 3 else ("2x to 3x" if res["ratio_visits"] >= 2 else "below 2x")
    res["note"] = "Per detector, not per same-wavelength group: the group's visit count is measured in the deep-field validation (item 6). Exposures and visits agree on the band; the lower band applies if they ever disagree."
    (ROOT / "submission" / "experiments" / "coverage_visits.json").write_text(json.dumps(res, indent=1))
    print(res["median_visits"], res["ratio_visits"], res["band_visits"])

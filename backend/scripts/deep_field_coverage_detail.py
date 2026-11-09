"""Phase 1 detail (docs/EXPERIMENTS_DATA.md, Amendment 1): per release, per detector, time span and clustering, from SIA listings only (no cutouts).
Same 12 positions as deep_field_coverage.py, read from its cached raw answers, plus two context positions."""
from __future__ import annotations
import json, sys, statistics as st
from datetime import UTC, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import run_benchmark as rb
import deep_field_coverage as dc  # noqa: E402  (module guards main)
from hipparchus import archive

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "experiments" / "coverage_check_detail.json"
# Two extra positions listed for context only.
CONTEXT = [("RW Aur (context)", 76.957, 30.40), ("owner quick-check position (context)", 270.0, 66.56)]


# Share of exposures that have another exposure within one day.
def clustered_fraction(mjds):
    m = sorted(mjds)
    if len(m) < 2: return 0.0
    n = 0
    for i, x in enumerate(m):
        lo = m[i - 1] if i else None
        hi = m[i + 1] if i + 1 < len(m) else None
        if (lo is not None and x - lo <= 1.0) or (hi is not None and hi - x <= 1.0): n += 1
    return n / len(m)


# Read the listing at each position and summarise releases, detectors, time span and clustering.
def main():
    budget = rb.Budget(20 * 60)
    rows = []
    for kind, lst in (("deep", dc.DEEP), ("all-sky", dc.ALLSKY), ("context", CONTEXT)):
        for name, ra, dec in lst:
            q = rb.sia_query(ra, dec, budget, online=True, cache=dc.CACHE)
            obs = q["observations"]
            rel = {}
            for o in obs: rel[o["release"]] = rel.get(o["release"], 0) + 1
            det = {}
            for o in obs: det.setdefault(o["detector"], {}).setdefault(o["release"], []).append(o["mjd_mid"])
            best = max(det, key=lambda d: sum(len(v) for v in det[d].values()))
            bm = [m for v in det[best].values() for m in v]
            rows.append({"name": name, "kind": kind, "ra": ra, "dec": dec, "n_total": len(obs), "per_release": rel,
                         "per_detector_per_release": {d: {r: len(v) for r, v in x.items()} for d, x in sorted(det.items())},
                         "best_detector": best, "n_best_detector": len(bm),
                         "mjd_span_days": round(max(bm) - min(bm), 1), "fraction_within_1_day_of_another": round(clustered_fraction(bm), 3),
                         "fraction_within_1_day_all_exposures": round(clustered_fraction([o["mjd_mid"] for o in obs]), 3)})
            print(name, rows[-1]["n_total"], rel, rows[-1]["n_best_detector"], rows[-1]["mjd_span_days"], rows[-1]["fraction_within_1_day_of_another"], flush=True)
    # Median of one column over the rows of one kind.
    med = lambda k, key: st.median([r[key] for r in rows if r["kind"] == k])
    res = {"title": "Coverage detail from SIA listings (no cutouts; calibration data, not blind)", "run_utc": datetime.now(UTC).isoformat(timespec="seconds"), "rows": rows,
           "medians": {k: {"n_best_detector": med(k, "n_best_detector"), "n_total": med(k, "n_total"), "fraction_within_1_day_best_detector": med(k, "fraction_within_1_day_of_another"),
                           "mjd_span_days": med(k, "mjd_span_days")} for k in ("deep", "all-sky")}}
    # Deep-to-all-sky ratio, the context positions, and the rule band that ratio falls in.
    d, a = res["medians"]["deep"]["n_best_detector"], res["medians"]["all-sky"]["n_best_detector"]
    res["ratio_exposures_best_detector"] = round(d / a, 2)
    ctx = {r["name"]: r["n_total"] for r in rows if r["kind"] == "context"}
    res["owner_context_check"] = {"counts_total_dr1_plus_qr3": ctx, "ratio": round(ctx["owner quick-check position (context)"] / ctx["RW Aur (context)"], 2),
                                  "owner_estimate": "about 535 vs 265 (about 2x)"}
    res["rule_band_by_proxy"] = "3x or more" if d >= 3 * a else ("2x to 3x" if d >= 2 * a else "below 2x")
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("medians", "ratio_exposures_best_detector", "owner_context_check", "rule_band_by_proxy")}, indent=1))

if __name__ == "__main__":
    main()

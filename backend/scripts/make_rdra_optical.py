"""R Draconis optical check: ASAS-SN g-band daily medians on the dates SPHEREx observed the star (new evidence file).

    python backend/scripts/make_rdra_optical.py path/to/rdra_asassn.csv

The input is the ASAS-SN Sky Patrol V3 light curve of star 17295172 (g band) with a 'clean' flag (quality zero, detected) and the
SPHEREx exposure ids seen on each night. Only clean rows are used; each night is reduced to its median. The file says in words that
SPHEREx gives no measurement for this star (every stored epoch is saturated or flagged), so the optical curve is context, never a confirmation.
"""
import csv, json, statistics, sys, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "evidence" / "rdra_optical.json"


# Reduce the clean photometry rows to one value per night.
def build(rows: list[dict]) -> dict:
    nights: dict[str, list[float]] = collections.defaultdict(list)
    for r in rows:
        if r.get("clean") == "1":
            nights[r["utc"]].append(float(r["mag"]))
    days = [{"date": d, "g": round(statistics.median(v), 3), "n": len(v)} for d, v in sorted(nights.items())]
    first, last = days[0], days[-1]
    faintest = max(days, key=lambda x: x["g"])
    return {
        "target": "r_dra",
        "name": "R Draconis",
        "source": "ASAS-SN Sky Patrol V3 (Kochanek et al. 2017; Shappee et al. 2014), g band, star 17295172, quality-zero detections only, daily medians",
        "n_clean_measurements": sum(len(v) for v in nights.values()),
        "n_clean_dates": len(days),
        "days": days,
        "first": first, "last": last, "faintest": faintest,
        "faded_mag": round(faintest["g"] - first["g"], 2),
        "brightened_after_faintest_mag": round(faintest["g"] - last["g"], 2),
        "net_fainter_mag": round(last["g"] - first["g"], 2),
        "spherex": "SPHEREx gives no brightness measurement of R Draconis: every stored epoch is saturated or flagged, so the app abstains.",
        "caveat": "ASAS-SN is optical (g); SPHEREx is 0.75 to 5 micron and R Dra is a long-period variable, so the optical numbers cannot be turned into an infrared amplitude. This does not confirm or contradict a SPHEREx result, because there is none.",
    }


if __name__ == "__main__":
    out = build(list(csv.DictReader(open(sys.argv[1]))))
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(out["n_clean_dates"], out["faded_mag"], out["brightened_after_faintest_mag"], out["net_fainter_mag"])

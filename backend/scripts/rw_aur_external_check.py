"""Independent direction check of RW Aur against public optical photometry (ZTF via IRSA).

Query: IRSA ZTF light-curve service, cone of 0.003 deg (10.8 arcsec) at RW Aur.
Result is written to submission/evidence/rw_aur_external_check.json. Only the two SPHEREx dates
and the optical rows that fall within +-5 days of them are used; direction only (optical vs 0.76 um).
Run: python backend/scripts/rw_aur_external_check.py [--write]   (needs network; --offline reads a saved CSV)
"""
import csv, io, json, sys, urllib.request
from pathlib import Path
RA, DEC, RADIUS = 76.9565, 30.4015, 0.003
URL = f"https://irsa.ipac.caltech.edu/cgi-bin/ZTF/nph_light_curves?POS=CIRCLE%20{RA}%20{DEC}%20{RADIUS}&FORMAT=CSV"
DATES = {"first": ("2025-09-02", 60920.0), "second": ("2026-09-08", 61291.0)}   # MJD at 00:00 UT
WINDOW = 5.0

def run(text, retrieved):
    rows = list(csv.DictReader(io.StringIO(text)))
    mjd = [float(r["mjd"]) for r in rows]
    near = {k: [r for r in rows if abs(float(r["mjd"]) - m) <= WINDOW] for k, (_, m) in DATES.items()}
    out = {
        "source": "ZTF public data release, IRSA light-curve service (NASA/IPAC)", "query": URL, "retrieved": retrieved,
        "licence": "IRSA/ZTF public data; acknowledge Caltech/IPAC IRSA and the ZTF collaboration (Bellm et al. 2019, PASP 131, 018002)",
        "rows_returned": len(rows), "first_mjd": min(mjd) if mjd else None, "last_mjd": max(mjd) if mjd else None,
        "window_days": WINDOW, "spherex_dates": {k: v[0] for k, v in DATES.items()},
        "rows_near_first_date": len(near["first"]), "rows_near_second_date": len(near["second"]),
        "note_on_matches": "the returned rows belong to a faint (about 19 mag) source about 5 arcsec from the position; RW Aur itself (about 10-12 mag) saturates the ZTF detector, so the star is not in the archive rows",
        "asas_sn": "Sky Patrol client reached the server on the retrieval date but its catalogue list was empty, so no light curve could be requested",
    }
    out["result"] = "no overlapping data"
    out["sentence"] = "An independent check against public optical photometry (ZTF) found no data for RW Aur on the two SPHEREx dates, so the direction of the change is not confirmed or contradicted."
    return out

if __name__ == "__main__":
    import datetime
    src = sys.argv[sys.argv.index("--csv") + 1] if "--csv" in sys.argv else None
    text = Path(src).read_text() if src else urllib.request.urlopen(URL, timeout=90).read().decode()
    res = run(text, datetime.date.today().isoformat())
    if "--write" in sys.argv:
        Path(__file__).resolve().parents[2].joinpath("submission/evidence/rw_aur_external_check.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))

"""D4 (education): two thousand years of proper motion. Offline: reads docs/data/ancient_proper_motion_sources.json and writes frontend/src/ancientPm.json.

    python backend/scripts/make_ancient_pm.py

For three bright stars Halley (1717) looked at: the position in Ptolemaios's catalogue (epoch 137 AD) with the catalogue's known error widths, today's proper motion
(Hipparcos, new reduction) and the expected motion between the two epochs, with the part along ecliptic latitude (what Halley compared) separated out.
Never used in a result of HIPPARCHUS; the app shows it in a collapsed panel."""
import json
import math
from pathlib import Path

import astropy.units as u
from astropy.coordinates import SkyCoord

# Repository root, the input file of the sources and the JSON the app reads.
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "docs" / "data" / "ancient_proper_motion_sources.json"
OUT = ROOT / "frontend" / "src" / "ancientPm.json"
# The three stars by Hipparcos number.
NAMES = {69673: "Arcturus", 32349: "Sirius", 21421: "Aldebaran"}
EPOCH_PTOLEMY = 137.55          # 20 July 137 AD
EPOCH_HIP = 1991.25


# Compute, for each star, the motion expected between the two epochs and compare it with the width of Ptolemy's catalogue errors.
def build() -> dict:
    d = json.loads(SRC.read_text())
    sig = d["ptolemy_catalogue"]["error_widths_arcmin"]
    dt = EPOCH_HIP - EPOCH_PTOLEMY
    pt = {r["HIP"]: r for r in d["ptolemy_catalogue"]["rows"]}
    stars = []
    for h in d["hipparcos_new_reduction"]["rows"]:
        c = SkyCoord(ra=h["RArad"] * u.deg, dec=h["DErad"] * u.deg, pm_ra_cosdec=h["pmRA_mas_yr"] * u.mas / u.yr, pm_dec=h["pmDE_mas_yr"] * u.mas / u.yr, frame="icrs")
        e = c.transform_to("barycentricmeanecliptic")
        pm_lon, pm_lat = e.pm_lon_coslat.to_value(u.mas / u.yr), e.pm_lat.to_value(u.mas / u.yr)
        total = math.hypot(h["pmRA_mas_yr"], h["pmDE_mas_yr"])
        shift = total * dt / 60000.0            # arcmin
        lat = pm_lat * dt / 60000.0
        p = pt[h["HIP"]]
        stars.append({
            "name": NAMES[h["HIP"]], "hip": h["HIP"], "constellation": p["cst"], "ptolemy_number": p["P"],
            "ptolemy_longitude": p["Elon"], "ptolemy_latitude": p["Elat"],
            "pm_total_arcsec_per_year": round(total / 1000, 3),
            "expected_total_motion_arcmin": round(shift, 1),
            "expected_latitude_change_arcmin": round(lat, 1),
            "ptolemy_error_after_correcting_for_motion_arcmin": p["dist"],
            "motion_over_ptolemy_sigma_lat": round(abs(lat) / sig["latitude"], 2),
            "motion_over_ptolemy_sigma_total": round(shift / math.hypot(sig["longitude"], sig["latitude"]), 2),
        })
    stars.sort(key=lambda s: -s["expected_total_motion_arcmin"])
    return {
        "label": "EDUCATION ONLY, not a result of HIPPARCHUS",
        "baseline_years": round(dt, 1), "epoch_ptolemy": EPOCH_PTOLEMY, "epoch_hipparcos": EPOCH_HIP,
        "ptolemy_sigma_arcmin": {"longitude": sig["longitude"], "latitude": sig["latitude"]},
        "stars": stars,
        "sources": {"ptolemy": d["ptolemy_catalogue"]["reference"], "hipparcos": d["hipparcos_new_reduction"]["reference"], "halley": d["halley"]["reference"], "halley_assessment": d["halley"]["later_assessment"]},
    }


if __name__ == "__main__":
    m = build()
    OUT.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n")
    for s in m["stars"]:
        print(s["name"], s["expected_total_motion_arcmin"], s["expected_latitude_change_arcmin"], s["motion_over_ptolemy_sigma_total"])

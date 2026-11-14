"""EXPERIMENTAL / feasibility, listings and ephemerides only: can single SPHEREx exposures detect
Makemake, Eris, Haumea or Sedna?

    cd backend
    python scripts/distant_bodies_feasibility.py            # reads the cache; fetches only what is missing
    python scripts/distant_bodies_feasibility.py --offline  # never touches the network (cache only)

What it does (and does not do):
  * JPL Horizons observer tables, centre 500@-163182 (SPHEREx; the same observer code the repository uses for
    Kleopatra/Tamriko/Eros in scripts/compare_irsa_tools.py), 1-day step, for the whole mission so far.
  * IRSA SIA listings (cone, radius 1 deg) at the body position every 30 days, for DR1 and QR3. Raw VOTables are cached under
    data/cache/distant_bodies/sia. For every listed exposure the body position at the exposure mid-time is interpolated from the
    Horizons table and tested against the s_region polygon of that exposure.
  * Brightness: published values only (see BRIGHTNESS below, each with its source and the sentence/table it came from).
  * NO cutouts and NO images are downloaded. Only SIA listings and Horizons tables.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import numpy as np
from astropy.io.votable import parse_single_table

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

from hipparchus import archive  # noqa: E402
from hipparchus.cache_io import atomic_write  # noqa: E402
from run_benchmark import Budget, polite_get  # noqa: E402

CACHE = ROOT / "data" / "cache" / "distant_bodies"
OUT_JSON = ROOT / "submission" / "evidence" / "distant_bodies_feasibility.json"
HORIZONS_URL = "https://ssd.jpl.nasa.gov/api/horizons.api"
SPHEREX_CENTER = "500@-163182"
# Mission so far: from the SPHEREx survey start (the first DR1 listing exposure is MJD 60800.7) up to the latest listing.
MJD_START, MJD_STOP = 60796.0, 61387.0   # survey start .. latest listing
# Spacing in days of the archive cone searches along each body's path.
STEP_D = 30.0
CONE_DEG = 1.0
POLITE_PAUSE_S = 1.0

# Target designations as JPL Horizons expects them.
BODIES = {
    "Makemake": "136472",
    "Eris": "136199",
    "Haumea": "136108",
    "Sedna": "90377",
}

# ----------------------------------------------------------------------------------------------------------------
# Published inputs. Every number below was read from the cited text while writing this script; where a
# number could not be found it is None and the JSON says "not found".
# ----------------------------------------------------------------------------------------------------------------
SOLAR_AB = {  # apparent AB magnitude of the Sun at 1 AU, Willmer 2018, Table 3 "Magnitudes of the Sun", column "App (AB)"
    "Johnson_V": {"lambda_um": 0.5511, "sun_ab": -26.77},
    "Cousins_I": {"lambda_um": 0.8034, "sun_ab": -27.06},
    "2MASS_J": {"lambda_um": 1.2393, "sun_ab": -27.03},
    "2MASS_H": {"lambda_um": 1.6495, "sun_ab": -26.91},
    "2MASS_Ks": {"lambda_um": 2.1638, "sun_ab": -26.49},
    "WISE_1": {"lambda_um": 3.3897, "sun_ab": -25.66},
    "WISE_2": {"lambda_um": 4.6406, "sun_ab": -25.00},
}
SOLAR_SOURCE = {"citation": "Willmer, C. N. A. 2018, 'The Absolute Magnitude of the Sun in Several Filters'",
                "url": "https://arxiv.org/abs/1804.07788",
                "where": "Table 3 'Magnitudes of the Sun', column 'App (AB)' (apparent AB magnitude of the Sun); rows Johnson_V, Cousins_I, "
                         "2MASS_J/H/Ks, WISE_1, WISE_2. Johnson_V Vega-to-AB offset is -0.013 mag (same table)."}
V_VEGA_TO_AB = -0.01  # Willmer 2018 Table 3, Johnson_V: Abs Vega 4.81, Abs AB 4.80

SPHEREX_DEPTH = {
    "quantity": "5-sigma point-source sensitivity of ONE visit (one spectral image) per spectral channel, pre-launch simulator prediction",
    "ab_0.75_to_3.8_um": [18.5, 19.0],
    "ab_3.8_to_5_um": [16.6, 18.0],
    "citation": "Crill, B. P. et al. 2025, 'The SPHEREx Sky Simulator: Science Data Modeling for the First All-Sky Near-Infrared Spectral Survey', "
                "arXiv:2505.24856",
    "url": "https://arxiv.org/abs/2505.24856",
    "where": "Abstract: 'a pre-launch prediction for the 5 sigma point source sensitivity of SPHEREx, which we estimate to be m_AB 18.5-19 from 0.75 to "
             "3.8 um and m_AB 16.6-18 from 3.8 to 5 um, with the sensitivity limited by the zodiacal light background'. Section VII (Results and "
             "Sensitivity Predictions), text under Fig. 17: 'The sensitivities shown in Fig. 17 are estimates for a single visit observation of a "
             "source in each spectral channel ... (with the pre-launch integration time 112.5 s)'; the all-sky survey is 'exactly a factor 2 deeper "
             "due to the four visits per spectral channel'.",
    "caveat": "A pre-launch simulation, not an on-orbit measurement; it depends on the zodiacal background (ecliptic latitude). The abstract does not "
              "say which curve of Fig. 17 the range comes from; the lower end of each range is used as the conservative case.",
    "not_used": "Bock et al. 2026, ApJ 999, 139 (arXiv:2511.02985), abstract: 5-sigma depth 19.5-19.9 AB (0.75-3.8 um) and 17.8-18.8 AB (3.8-5 um) AFTER mapping "
                "the full sky four times; that is the 4-visit all-sky depth, not a single exposure, so it is not used here.",
}

# Physical-size inputs used only as a cross-check of the Horizons V magnitude.
SIZE_INPUTS = {
    "Makemake": {"diameter_km": 1430.0, "diameter_err_km": 9.0, "p_v": 0.77, "p_v_err": 0.03,
                 "citation": "Ortiz et al. 2012 as quoted in Alvarez-Candal et al. 2020, arXiv:2008.01472, Introduction: 'an equivalent "
                             "diameter of (1,430 +/- 9) km and a visible albedo of (0.77 +/- 0.03) (Ortiz et al., 2012)'",
                 "url": "https://arxiv.org/abs/2008.01472"},
    "Sedna": {"diameter_km": 995.0, "diameter_err_km": 80.0, "p_v": 0.32, "p_v_err": 0.06,
              "citation": "Pal, A. et al. 2012, arXiv:1204.0899, abstract: 'diameter of Sedna ... 995 +/- 80 km ... geometric albedos pV 0.32 +/- 0.06'",
              "url": "https://arxiv.org/abs/1204.0899"},
    "Haumea": {"diameter_km": (1704.0 * 1138.0) ** 0.5, "diameter_err_km": None, "p_v": 0.51, "p_v_err": 0.02,
               "citation": "Ortiz, J. L. et al. 2017, arXiv:2006.03113, abstract: 'instantaneous elliptical limb with axes 1,704 +/- 4 km x "
                           "1,138 +/- 26 km ... a geometric albedo of 0.51 +/- 0.02'. The diameter used here is the area-equivalent of that instantaneous "
                           "ellipse, sqrt(1704 x 1138) km, which is only the cross-section at one rotation phase (Haumea rotates in 3.9 h).",
               "url": "https://arxiv.org/abs/2006.03113"},
    "Eris": {"h_v": -1.12, "h_v_err": 0.03,
             "citation": "Santos-Sanz, P. et al. 2012, arXiv:1202.1481, Table 1 row '(2003 UB313) Eris': H_V = -1.12 +/- 0.03 (its diameter and "
                         "albedo were not retrieved: 'not found')",
             "url": "https://arxiv.org/abs/1202.1481"},
}

# Colour-free assumption: reflectance relative to V. NO published near-infrared albedo table was retrieved for these bodies (the JWST
# spectra are only in figures), so the reflectance at 0.8-4.6 um relative to V is an assumption; three cases are carried.
ALBEDO_RATIO_CASES = {"grey_x1": 1.0, "half_x0.5": 0.5, "double_x2": 2.0}
JWST_QUALITATIVE = ("Grundy et al. 2023 (arXiv:2309.05085) abstract: JWST/NIRSpec 1-5 um spectra show Eris and Makemake 'have high albedo surfaces that are "
                    "rich in methane ice'; Protopapa et al. 2025 (arXiv:2509.06772) Fig. 1c shows the reflectance spectrum only as a figure. The strong CH4 "
                    "bands at 1.1-1.4, 1.7, 2.2-2.4, 3.3 um etc. make the true reflectance in those channels LOWER than the continuum; numbers not found.")



# Format a modified Julian date as a calendar day string.
def mjd_to_iso(m: float) -> str:
    return (datetime(1858, 11, 17, tzinfo=UTC) + __import__("datetime").timedelta(days=m)).strftime("%Y-%m-%d")


def horizons_table(name: str, des: str, budget: Budget, online: bool) -> np.ndarray:
    """Rows of (mjd_utc, ra_deg, dec_deg), 1-day step."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"horizons_{name}.json"
    params = {"format": "json", "COMMAND": f"'{des};'", "EPHEM_TYPE": "OBSERVER", "CENTER": f"'{SPHEREX_CENTER}'",
              "START_TIME": f"'JD {MJD_START + 2400000.5}'", "STOP_TIME": f"'JD {MJD_STOP + 2400000.5}'",
              "STEP_SIZE": "'1 d'", "QUANTITIES": "'1,9,20'", "ANG_FORMAT": "DEG", "CSV_FORMAT": "YES",
              "TIME_TYPE": "UT", "OBJ_DATA": "NO"}
    if path.exists():
        raw = json.loads(path.read_text())
    elif not online:
        raise FileNotFoundError(path)
    else:
        url = str(httpx.Request("GET", HORIZONS_URL, params=params).url)
        content = polite_get(url, budget)
        raw = {"url": url, "sha256": hashlib.sha256(content).hexdigest(), "result": json.loads(content)["result"]}
        atomic_write(path, json.dumps(raw).encode())
    body = raw["result"].split("$$SOE", 1)[1].split("$$EOE", 1)[0]
    rows, meta = [], []
    for line in body.strip().splitlines():
        f = [x.strip() for x in line.split(",")]
        # columns for QUANTITIES 1,9,20: date, 2 flag columns (blank), RA, Dec, APmag, S-brt, delta, deldot
        def num(x):
            try:
                return float(x)
            except ValueError:
                return math.nan
        rows.append([num(f[3]), num(f[4]), num(f[5]), num(f[7])])
        # JD of date string
        d = datetime.strptime(f[0], "%Y-%b-%d %H:%M").replace(tzinfo=UTC)
        meta.append((d - datetime(1858, 11, 17, tzinfo=UTC)).total_seconds() / 86400.0)
    arr = np.array(rows)
    return np.column_stack([meta, arr]), raw  # type: ignore[return-value]


# Interpolate the body position at the given times, unwrapping right ascension across 0/360.
def interp_radec(tab: np.ndarray, mjd: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ra = np.rad2deg(np.unwrap(np.deg2rad(tab[:, 1])))
    return np.interp(mjd, tab[:, 0], ra) % 360.0, np.interp(mjd, tab[:, 0], tab[:, 2])


# Fetch (or read from the cache) the archive listing of exposures near a position for one collection.
def sia_listing(ra: float, dec: float, coll: str, budget: Budget, online: bool) -> tuple[bytes, dict]:
    params = {"COLLECTION": coll, "POS": f"CIRCLE {ra:.5f} {dec:.5f} {CONE_DEG}", "RESPONSEFORMAT": "VOTABLE"}
    url = str(httpx.Request("GET", archive.SIA_URL, params=params).url)
    d = CACHE / "sia"
    d.mkdir(parents=True, exist_ok=True)
    path = d / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".xml")
    if path.exists():
        content, status = path.read_bytes(), "cached"
    elif not online:
        raise FileNotFoundError(f"not cached (offline): {url}")
    else:
        time.sleep(POLITE_PAUSE_S)
        content, status = polite_get(url, budget), "live"
        if b'QUERY_STATUS" value="ERROR' in content:
            raise RuntimeError(f"SIA error answer for {url}: {content[:400]!r}")
        atomic_write(path, content)
    return content, {"release": coll, "url": url, "sha256": hashlib.sha256(content).hexdigest(), "status": status}


# Turn an archive VOTable into a list of science exposures with their times and footprints.
def parse_listing(content: bytes, coll: str) -> list[dict]:
    t = parse_single_table(io.BytesIO(content)).to_table(use_names_over_ids=True)
    out = []
    for r in t:
        if str(r["dataproduct_subtype"]) != "science":
            continue
        out.append({"obs_id": str(r["obs_id"]), "detector": str(r["energy_bandpassname"]), "release": coll,
                    "mjd_start": float(r["t_min"]), "mjd_end": float(r["t_max"]), "s_region": str(r["s_region"]),
                    "em_min_um": float(r["em_min"]) * 1e6, "em_max_um": float(r["em_max"]) * 1e6,
                    "exptime_s": float(r["t_exptime"])})
    return out


def polygon_contains(s_region: str, ra: float, dec: float) -> bool:
    """Point in the (small, convex) ICRS polygon of an exposure, tested in a tangent plane at the polygon centre."""
    toks = s_region.split()
    nums = [float(x) for x in toks[2:]]
    pts = np.array(nums).reshape(-1, 2)
    if np.allclose(pts[0], pts[-1]):
        pts = pts[:-1]
    ra0, dec0 = math.radians(pts[:, 0].mean()), math.radians(pts[:, 1].mean())

    def proj(r, d):
        r, d = np.radians(r), np.radians(d)
        c = np.sin(dec0) * np.sin(d) + np.cos(dec0) * np.cos(d) * np.cos(r - ra0)
        return (np.cos(d) * np.sin(r - ra0) / c, (np.cos(dec0) * np.sin(d) - np.sin(dec0) * np.cos(d) * np.cos(r - ra0)) / c)

    px, py = proj(pts[:, 0], pts[:, 1])
    x, y = proj(np.array([ra]), np.array([dec]))
    x, y = float(x[0]), float(y[0])
    inside = False
    n = len(px)
    for i in range(n):
        j = (i + 1) % n
        if (py[i] > y) != (py[j] > y) and x < (px[j] - px[i]) * (y - py[i]) / (py[j] - py[i]) + px[i]:
            inside = not inside
    return inside


# List the exposures whose footprint covers the body at their mid-time and summarise the position.
def count_body(name: str, des: str, budget: Budget, online: bool) -> dict:
    tab, raw = horizons_table(name, des, budget, online)
    centres = np.arange(MJD_START + STEP_D / 2, MJD_STOP, STEP_D)
    sources, exposures = [], {}
    max_drift = 0.0
    for c in centres:
        ra, dec = (float(v[0]) for v in interp_radec(tab, np.array([c])))
        for coll in archive.COLLECTIONS:
            content, src = sia_listing(ra, dec, coll, budget, online)
            sources.append({**src, "centre_mjd": float(c), "ra": ra, "dec": dec})
            for o in parse_listing(content, coll):
                exposures.setdefault((o["obs_id"], o["detector"]), o)  # DR1 first, as archive.py does
    # keep exposures whose mid-time is inside the 30-day window of a step whose cone found them (all of them are
    # candidates; windows tile the span, so a candidate is simply tested at its own time against its own footprint)
    covered = {"spherex_dr1": [], "spherex_qr3": []}
    n_listed = {"spherex_dr1": 0, "spherex_qr3": 0}
    for o in exposures.values():
        mid = 0.5 * (o["mjd_start"] + o["mjd_end"])
        if not (MJD_START <= mid <= MJD_STOP):
            continue
        n_listed[o["release"]] += 1
        ra, dec = (float(v[0]) for v in interp_radec(tab, np.array([mid])))
        # the cone was centred on the body position of the nearest 30-day step: confirm the drift stays inside the cone
        ci = centres[np.argmin(abs(centres - mid))]
        cra, cdec = (float(v[0]) for v in interp_radec(tab, np.array([ci])))
        drift = math.hypot((ra - cra) * math.cos(math.radians(dec)), dec - cdec)
        max_drift = max(max_drift, drift)
        if polygon_contains(o["s_region"], ra, dec):
            covered[o["release"]].append({"obs_id": o["obs_id"], "detector": o["detector"], "mjd_mid": mid,
                                          "exptime_s": o["exptime_s"], "em_min_um": o["em_min_um"], "em_max_um": o["em_max_um"]})
    summary = {}
    for coll, lst in covered.items():
        lst.sort(key=lambda r: r["mjd_mid"])
        summary[coll] = {
            "images_covering_body": len(lst),
            "distinct_exposures_obs_id": len({r["obs_id"] for r in lst}),
            "by_detector": {d: sum(1 for r in lst if r["detector"] == d) for d in sorted({r["detector"] for r in lst})},
            "wavelength_range_um_by_detector": {d: [round(min(r["em_min_um"] for r in lst if r["detector"] == d), 3),
                                                    round(max(r["em_max_um"] for r in lst if r["detector"] == d), 3)]
                                                for d in sorted({r["detector"] for r in lst})},
            "first_mjd": lst[0]["mjd_mid"] if lst else None, "last_mjd": lst[-1]["mjd_mid"] if lst else None,
            "first_utc_date": mjd_to_iso(lst[0]["mjd_mid"]) if lst else None,
            "last_utc_date": mjd_to_iso(lst[-1]["mjd_mid"]) if lst else None,
            "candidates_listed_in_cones": n_listed[coll],
        }
    # all-mission figures from the DR1/QR3 listing spans
    all_mids = [0.5 * (o["mjd_start"] + o["mjd_end"]) for o in exposures.values()]
    ra_all, dec_all = interp_radec(tab, tab[:, 0])
    first_row, last_row = tab[0], tab[-1]
    return {
        "horizons": {"command": f"{des};", "center": SPHEREX_CENTER, "step": "1 d", "url": raw["url"], "sha256": raw["sha256"],
                     "start_utc": mjd_to_iso(MJD_START), "stop_utc": mjd_to_iso(MJD_STOP)},
        "position_summary": {
            "ra_deg_range": [float(ra_all.min()), float(ra_all.max())],
            "dec_deg_range": [float(dec_all.min()), float(dec_all.max())],
            "ra_dec_first_row_deg": [float(first_row[1]), float(first_row[2])],
            "ra_dec_last_row_deg": [float(last_row[1]), float(last_row[2])],
            "apparent_V_mag_horizons_model_range": [float(np.nanmin(tab[:, 3])), float(np.nanmax(tab[:, 3]))],
            "delta_au_range": [float(np.nanmin(tab[:, 4])), float(np.nanmax(tab[:, 4]))],
            "max_sky_drift_from_cone_centre_deg": round(max_drift, 3),
        },
        "n_sia_queries": len(sources), "sia_sources_sample": sources[:2],
        "sia_sources_sha256": hashlib.sha256(json.dumps([s["sha256"] for s in sources]).encode()).hexdigest(),
        "exposure_counts": summary,
        "listing_span_utc": [mjd_to_iso(min(all_mids)), mjd_to_iso(max(all_mids))] if all_mids else None,
        "covering_images": covered,
    }


def geometry(name: str, des: str, budget: Budget, online: bool) -> dict:
    """Heliocentric/observer distances and the JPL H magnitude at one epoch in the middle of the span (for the cross-check)."""
    import re
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"horizons_geom_{name}.json"
    epoch = "2026-01-15"
    if path.exists():
        raw = json.loads(path.read_text())
    elif not online:
        raise FileNotFoundError(path)
    else:
        params = {"format": "json", "COMMAND": f"'{des};'", "EPHEM_TYPE": "OBSERVER", "CENTER": f"'{SPHEREX_CENTER}'",
                  "START_TIME": f"'{epoch}'", "STOP_TIME": "'2026-01-16'", "STEP_SIZE": "'1 d'", "QUANTITIES": "'9,19,20'",
                  "CSV_FORMAT": "YES", "OBJ_DATA": "YES"}
        url = str(httpx.Request("GET", HORIZONS_URL, params=params).url)
        content = polite_get(url, budget)
        raw = {"url": url, "sha256": hashlib.sha256(content).hexdigest(), "result": json.loads(content)["result"]}
        atomic_write(path, json.dumps(raw).encode())
    res = raw["result"]
    h = float(re.search(r"\bH=\s*([-+]?\d*\.?\d+)", res).group(1))
    row = [x.strip() for x in res.split("$$SOE", 1)[1].split("$$EOE", 1)[0].strip().splitlines()[0].split(",")]
    # date, 2 flags, APmag, S-brt, r, rdot, delta, deldot
    return {"epoch": epoch, "H_jpl": h, "apmag_v": float(row[3]), "r_au": float(row[5]), "delta_au": float(row[7]),
            "url": raw["url"], "sha256": raw["sha256"]}


def v_from_size(diam_km: float, p_v: float, r_au: float, delta_au: float) -> float:
    """V = V_sun - 2.5 log10( p R^2 / (r^2 Delta^2) ), R and Delta in AU (full phase function ignored: alpha < 1.2 deg)."""
    au_km = 149597870.7
    R = 0.5 * diam_km / au_km
    return -26.76 + 0.0 - 2.5 * math.log10(p_v * R * R / (r_au ** 2 * delta_au ** 2))


# Signal to noise at a given AB magnitude from the 5 sigma limiting magnitude.
def sn_at(m_ab: float, lim_ab: float) -> float:
    return 5.0 * 10 ** (0.4 * (lim_ab - m_ab))


# Compare brightness with the published depth for each body and give a feasibility verdict.
def assess(res: dict, geom: dict) -> dict:
    sun_v = SOLAR_AB["Johnson_V"]["sun_ab"]
    bodies = {}
    for name, r in res.items():
        g = geom[name]
        ps = r["position_summary"]
        vmin, vmax = ps["apparent_V_mag_horizons_model_range"]
        v_med = 0.5 * (vmin + vmax)
        # cross-check of the V magnitude from the published size/albedo (or published H_V)
        si = SIZE_INPUTS[name]
        if "h_v" in si:
            v_pub = si["h_v"] + 5 * math.log10(g["r_au"] * g["delta_au"])
            v_pub_how = f"V = H_V + 5 log10(r Delta) = {si['h_v']} + 5 log10({g['r_au']:.2f} x {g['delta_au']:.2f}) (phase term ignored, < 0.1 mag)"
        else:
            v_pub = v_from_size(si["diameter_km"], si["p_v"], g["r_au"], g["delta_au"])
            v_pub_how = (f"V = V_sun - 2.5 log10[p R^2 /(r^2 Delta^2)], V_sun = -26.76 (Willmer 2018, Johnson_V Vega), p={si['p_v']}, "
                         f"D={si['diameter_km']:.0f} km, r={g['r_au']:.2f} AU, Delta={g['delta_au']:.2f} AU")
        v_ab = v_med + V_VEGA_TO_AB
        bands = {}
        for bn, b in SOLAR_AB.items():
            if bn == "Johnson_V":
                continue
            lam = b["lambda_um"]
            lim_lo, lim_hi = SPHEREX_DEPTH["ab_0.75_to_3.8_um"] if lam < 3.8 else SPHEREX_DEPTH["ab_3.8_to_5_um"]
            m_grey = v_ab + (b["sun_ab"] - sun_v)
            cases = {}
            for cn, ratio in ALBEDO_RATIO_CASES.items():
                m = m_grey - 2.5 * math.log10(ratio)
                cases[cn] = {"m_ab": round(m, 2), "snr_conservative_depth": round(sn_at(m, lim_lo), 1),
                             "snr_optimistic_depth": round(sn_at(m, lim_hi), 1)}
            f_ujy = 3631e6 * 10 ** (-0.4 * m_grey)
            bands[bn] = {"lambda_um": lam, "sun_ab": b["sun_ab"], "grey_ab_mag": round(m_grey, 2), "grey_flux_ujy": round(f_ujy, 2),
                         "depth_5sigma_ab": [lim_lo, lim_hi], "cases": cases,
                         "arithmetic": f"m_AB = V_AB + (Sun_AB[{bn}] - Sun_AB[V]) = {v_ab:.2f} + ({b['sun_ab']} - ({sun_v})) = {m_grey:.2f}; "
                                       f"F = 3631 Jy x 10^(-0.4 x {m_grey:.2f}) = {f_ujy:.2f} uJy; S/N = 5 x 10^(0.4 (m_lim - m))"}
        # verdict on the 0.80 um (Cousins I) point, where methane absorption is weakest and the depth is best
        c = bands["Cousins_I"]["cases"]
        if c["half_x0.5"]["snr_conservative_depth"] >= 5:
            verdict, why = "yes", "S/N >= 5 at 0.80 um even with half the assumed reflectance and the conservative depth"
        elif c["double_x2"]["snr_optimistic_depth"] >= 5 and c["grey_x1"]["snr_conservative_depth"] >= 3:
            verdict, why = "marginal", "S/N is about 3-6 at 0.80 um in the nominal case and depends on the unknown reflectance and the true depth"
        else:
            verdict, why = "no", "S/N < 5 at 0.80 um even with twice the assumed reflectance and the optimistic depth"
        bodies[name] = {
            "horizons_id": BODIES[name],
            "position_summary": ps,
            "geometry_mid_span": g,
            "exposure_counts_per_release": r["exposure_counts"],
            "listing_span_utc": r["listing_span_utc"],
            "n_sia_queries": r["n_sia_queries"],
            "brightness": {
                "v_mag_median_horizons_model": round(v_med, 2), "v_mag_range_horizons_model": [round(vmin, 2), round(vmax, 2)],
                "v_source": "JPL Horizons observer table (APmag column, H,G model from the JPL small-body orbit solution; header H = "
                            f"{g['H_jpl']}), retrieved 2026-12-13, see horizons.url/sha256 in the cache",
                "v_cross_check_from_published_values": {"V": round(v_pub, 2), "how": v_pub_how, "source": si["citation"], "url": si["url"],
                                                          "difference_to_horizons_mag": round(v_pub - v_med, 2)},
                "v_ab_used": round(v_ab, 2),
                "bands": bands,
            },
            "verdict": verdict, "verdict_reason": why,
            "best_case_snr_0p80um_nominal": c["grey_x1"]["snr_conservative_depth"],
        }
    return bodies


# Fetch or read every table, run the counts and the assessment, and write the evidence JSON.
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="never touch the network; fail if something is not cached")
    a = ap.parse_args()
    online = not a.offline
    budget = Budget(90 * 60)
    CACHE.mkdir(parents=True, exist_ok=True)
    res = {n: count_body(n, d, budget, online) for n, d in BODIES.items()}
    for n, r in res.items():  # the per-image lists stay in the cache, not in the evidence file
        atomic_write(CACHE / f"covering_images_{n}.json", json.dumps(r.pop("covering_images")).encode())
    geom = {n: geometry(n, d, budget, online) for n, d in BODIES.items()}
    bodies = assess(res, geom)
    yes = [n for n, b in bodies.items() if b["verdict"] == "yes"]
    out = {
        "title": "Distant solar-system bodies (Makemake, Eris, Haumea, Sedna) in single SPHEREx exposures: a feasibility study",
        "label": "EXPERIMENTAL / feasibility, listings and ephemerides only",
        "no_cutouts_downloaded": True,
        "no_cutouts_note": "No SPHEREx cutout, image or FITS file was downloaded or opened. Only IRSA SIA listings (VOTable, positions/footprints/times) "
                           "and JPL Horizons ephemeris tables were requested.",
        "question": "Can single SPHEREx exposures detect Makemake, Eris, Haumea and Sedna (Planet X relevance)?",
        "method": {
            "ephemeris": f"JPL Horizons OBSERVER table, CENTER {SPHEREX_CENTER} (SPHEREx; the same observer code used for Kleopatra/Tamriko/Eros in "
                         "backend/scripts/compare_irsa_tools.py), 1-day step, astrometric RA/Dec.",
            "span_utc": [mjd_to_iso(MJD_START), mjd_to_iso(MJD_STOP)], "span_mjd": [MJD_START, MJD_STOP],
            "span_note": "Mission-so-far: survey start 2025-05-01 (Crill et al. 2025) to 2026-12-13. The DR1 listings used by the repository start at "
                         "MJD 60800.7 and the QR3 listings end near MJD 61306; exposures outside the DR1/QR3 listings are simply not in the counts.",
            "listing": f"IRSA SIA v2 cone queries (radius {CONE_DEG} deg) at the Horizons position every {STEP_D:.0f} days, collections "
                       f"{list(archive.COLLECTIONS)}. Each listed exposure is kept if its mid-time lies in the span and the Horizons position at that "
                       "mid-time (linear interpolation of the 1-day table) lies inside the exposure's s_region polygon (ray casting in a tangent plane). "
                       "DR1 wins when an exposure is in both collections. One 'image' = one detector of one exposure (obs_id, detector).",
            "limits": ["Footprint test only: the polygon edge is taken at face value (no margin for vignetting, bad columns or the 6.15 arcsec "
                       "pixel/PSF at the edge); the body may still fall on a masked pixel.",
                       "The listing says an exposure covers the position, not that the pixel is usable; no pixel was inspected.",
                       "Linear interpolation of a 1-day table between table points; the apparent motion is a few arcsec per hour at most, "
                       "far below the footprint size.",
                       "A cone of 1 deg around the 30-day-step position catches every exposure that can contain the body within +/-15 days "
                       "(max_sky_drift_from_cone_centre_deg is reported per body)."],
        },
        "bodies": bodies,
        "spherex_depth": SPHEREX_DEPTH,
        "solar_reference": SOLAR_SOURCE,
        "assumptions": [
            "Brightness anchor: V magnitude from the JPL Horizons H,G model (median over the span), cross-checked against published size/albedo or published H_V.",
            "Near-infrared reflectance relative to V is NOT known from a retrieved table: three cases are carried (equal to V, half, double). "
            + JWST_QUALITATIVE,
            "The S/N formula is S/N = 5 x 10^(0.4 (m_lim - m)); it treats the source as flat in f_nu within the channel and assumes the depth applies "
            "to a point source at the zodiacal background of the pre-launch simulation.",
            "Verdict is read at 0.80 um (Cousins I): the shortest-wavelength SPHEREx channels (detector D1, 0.75-1.1 um) have the best depth and the "
            "weakest methane absorption. At 1.1-5 um the strong CH4/C2H6 bands of Makemake and Eris lower the signal by amounts not retrieved.",
            "Haumea rotates in 3.9 h with a visible light-curve amplitude; its single-exposure brightness varies from exposure to exposure (amplitude "
            "not retrieved here).",
        ],
        "not_used": {
            "repository_noise_evidence": "submission/evidence/wise0855_spherex-d6.json has per-aperture flux and flux_err for a faint 4.7 um target "
                                         "(median S/N about 2.8 in 54 aperture sums, docs/NUMBERS.md). It is NOT used: it applies to detector D6 only and "
                                         "the AB magnitude of WISE 0855 at 4.7 um was not retrieved, so it cannot be turned into a depth in magnitudes.",
            "bock_2025_depth": SPHEREX_DEPTH["not_used"],
        },
        "verdicts": {n: b["verdict"] for n, b in bodies.items()},
        "at_least_one_plausibly_detectable": bool(yes) or any(b["verdict"] == "marginal" for b in bodies.values()),
        "plausibly_detectable_bodies": yes,
        "interpretation": "A detection of Makemake, Eris or Haumea would only be a validation on a known body, not a discovery. Their positions are "
                          "known from the Horizons ephemerides to far better than a SPHEREx pixel.",
        "unverified": [
            "On-orbit single-exposure depth (only a pre-launch simulation was found).",
            "Near-infrared reflectance of each body at the SPHEREx channel wavelengths (only figures in the JWST papers).",
            "The Makemake size and albedo were read second-hand from Alvarez-Candal et al. 2020 (quoting Ortiz et al. 2012).",
            "Eris diameter and geometric albedo (only H_V from Santos-Sanz et al. 2012 Table 1 was retrieved).",
        ],
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    OUT_JSON.write_text(json.dumps(out, indent=1))
    print(json.dumps({n: {"verdict": b["verdict"], "counts": {k: v["images_covering_body"] for k, v in b["exposure_counts_per_release"].items()},
                          "snr_0.80um": b["best_case_snr_0p80um_nominal"]} for n, b in bodies.items()}, indent=1))


if __name__ == "__main__":
    main()


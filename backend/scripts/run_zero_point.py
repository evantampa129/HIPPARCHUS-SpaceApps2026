"""The zero-point run of docs/PREREGISTRATION_ZERO_POINT.md (with its two amendments). EXPERIMENTAL.

    python backend/scripts/run_zero_point.py select      # catalogue queries only: chooses the sky regions by the written rule
    python backend/scripts/run_zero_point.py estimate    # listings only: how many bytes the download can need
    python backend/scripts/run_zero_point.py download    # cutouts, with SHA-256 of every file, inside the 1.5 GB budget
    python backend/scripts/run_zero_point.py measure     # offline: the measurement and the verdict per criterion

The run happens once. No limit is changed after a number was seen. The script refuses to run on a dirty tree, records the SHA-256 of the two
reference scripts it reuses (they stay unchanged) and of every file under backend/hipparchus. Reads nothing from the app and changes no published number.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import run_benchmark as rb  # noqa: E402
import zero_point_2mass as zp  # noqa: E402
import zero_point_gaia_xp as gx  # noqa: E402
from hipparchus import compare, cutouts, quality  # noqa: E402

CACHE = ROOT / "data" / "cache" / "zero_point"
LOCAL = ROOT / "local"
SELECTION = LOCAL / "zp_selection.json"
ESTIMATE = LOCAL / "zp_estimate.json"
DOWNLOAD_LOG = LOCAL / "zp_download_log.json"
OUT = ROOT / "submission" / "evidence" / "zero_point_run.json"
PREREG = ROOT / "submission" / "preregistrations" / "PREREGISTRATION_ZERO_POINT.txt"
PINNED = {"backend/scripts/zero_point_gaia_xp.py": "6c10643f3872c85bb0cad063f0fc19e8a1f8a5c129a08ad9ed27328fcc0c8b6e",
          "backend/scripts/zero_point_2mass.py": "a5977baaa14d435d8f64af2c09a2d44beea76fcad1d96e19947fc02c8a76b9cb"}

# The rule, as written in the pre-registration and its amendments.
BANDS = {"gaia": {"wmin": 0.75, "wmax": 0.90, "size_deg": 0.25, "ref_magnitude": "G"},
         "2mass": {"wmin": 1.15, "wmax": 2.30, "size_deg": 0.80, "ref_magnitude": "H"}}
MIN_STARS_PER_REGION, SEPARATION_DEG, MAX_EXPOSURES = 40, 10.0, 12
BUDGET_BYTES, BUDGET_SECONDS, CAP_TOTAL, ALREADY_USED = 1_500_000_000, 4 * 3600, 5_000_000_000, 2_878_669_440
MIN_N, MAX_SCATTER, FIELD_SPREAD = 20, 0.15, 0.15
EST_FILE_BYTES = {"gaia": 4_300_000, "2mass": 7_400_000}   # the ePSF table of about 3.8 MB does not grow with the cutout (see the amendment)


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_log() -> dict:
    """The state of the code: refuses a dirty tree and a changed reference script."""
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        raise SystemExit("refusing to run on a dirty tree:\n" + dirty)
    for f, want in PINNED.items():
        if sha_file(ROOT / f) != want:
            raise SystemExit(f"{f} is not the pre-registered file")
    h = hashlib.sha256()
    for p in sorted((ROOT / "backend" / "hipparchus").rglob("*.py")):
        h.update(p.name.encode() + sha_file(p).encode())
    return {"git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
            "script_sha256": sha_file(Path(__file__)), "prereg_sha256": sha_file(PREREG), "pinned_scripts": PINNED, "hipparchus_tree_sha256": h.hexdigest()}


# ---------------------------------------------------------------- sky geometry

def galactic_b(ra: float, dec: float) -> float:
    from astropy.coordinates import SkyCoord
    return float(SkyCoord(ra, dec, unit="deg").galactic.b.deg)


def sep_deg(a, b) -> float:
    d1, d2 = math.radians(a[1]), math.radians(b[1])
    c = math.sin(d1) * math.sin(d2) + math.cos(d1) * math.cos(d2) * math.cos(math.radians(a[0] - b[0]))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def tangent(ra0: float, dec0: float, ra: np.ndarray, dec: np.ndarray):
    """Offsets (xi, eta) in degrees of sky positions from a tangent point."""
    r, d, r0, d0 = map(np.radians, (ra, dec, ra0, dec0))
    cosc = np.sin(d0) * np.sin(d) + np.cos(d0) * np.cos(d) * np.cos(r - r0)
    xi = np.cos(d) * np.sin(r - r0) / cosc
    eta = (np.cos(d0) * np.sin(d) - np.sin(d0) * np.cos(d) * np.cos(r - r0)) / cosc
    return np.degrees(xi), np.degrees(eta)


def candidates():
    for ra in range(0, 360, 5):
        for dec in range(-85, 90, 5):
            if 20.0 <= abs(galactic_b(ra, dec)) <= 60.0:
                yield float(ra), float(dec)


# ---------------------------------------------------------------- catalogues

def gaia_stars(ra: float, dec: float, size: float):
    """Isolated Gaia reference stars inside the nominal square, and the number of catalogue rows read."""
    r = size / 2 * math.sqrt(2) + gx.ISO_ARCSEC / 3600 + 0.002
    adql = ("SELECT source_id,ra,dec,pmra,pmdec,phot_g_mean_mag,phot_variable_flag,has_xp_sampled FROM gaiadr3.gaia_source "
            f"WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra:.6f},{dec:.6f},{r:.5f}))=1 AND phot_g_mean_mag<{gx.GMAX_NEIGHBOUR}")
    for k in range(3):
        try:
            raw = gx._post(gx.TAP, {"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": adql}, timeout=300).decode()
            break
        except Exception:  # noqa: BLE001  (a catalogue server hiccup: retried, the rule is not changed)
            if k == 2:
                raise
            time.sleep(10)
    import csv
    import io
    rows = list(csv.DictReader(io.StringIO(raw)))
    for x in rows:
        for k in ("ra", "dec", "pmra", "pmdec", "phot_g_mean_mag"):
            x[k] = float(x[k]) if x[k] not in ("", None) else None
        x["has_xp_sampled"] = x["has_xp_sampled"].lower() == "true"
    pos = np.array([[x["ra"], x["dec"]] for x in rows]) if rows else np.zeros((0, 2))
    xi, eta = tangent(ra, dec, pos[:, 0], pos[:, 1]) if rows else (np.array([]), np.array([]))
    keep = []
    for i, x in enumerate(rows):
        if not (abs(xi[i]) <= size / 2 and abs(eta[i]) <= size / 2):
            continue
        if not (x["has_xp_sampled"] and x["phot_g_mean_mag"] <= gx.GMAX_XP and x["phot_variable_flag"] != "VARIABLE"):
            continue
        d = np.hypot((pos[:, 0] - x["ra"]) * np.cos(np.radians(x["dec"])), pos[:, 1] - x["dec"]) * 3600
        if (d < gx.ISO_ARCSEC).sum() > 1:
            continue
        keep.append({k: x[k] for k in ("source_id", "ra", "dec", "pmra", "pmdec", "phot_g_mean_mag")})
    return keep, len(rows)


def twomass_stars(ra: float, dec: float, size: float):
    import io
    import urllib.parse
    import urllib.request
    from astropy.table import Table
    r = size / 2 * math.sqrt(2) + zp.ISO_ARCSEC / 3600 + 0.002
    adql = ("SELECT ra,dec,j_m,h_m,k_m,ph_qual,cc_flg,gal_contam,mp_flg FROM fp_psc "
            f"WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra:.6f},{dec:.6f},{r:.5f}))=1")
    q = urllib.parse.urlencode({"QUERY": adql, "LANG": "ADQL", "FORMAT": "csv"}).encode()
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(zp.TAP, q), timeout=600) as resp:
                t = Table.read(io.BytesIO(resp.read()), format="ascii.csv")
            break
        except Exception:  # noqa: BLE001
            if k == 2:
                raise
            time.sleep(10)
    rows = [{c: (None if str(t[c][i]) in ("", "--") else (t[c][i].item() if hasattr(t[c][i], "item") else t[c][i])) for c in t.colnames} for i in range(len(t))]
    pos = np.array([[x["ra"], x["dec"]] for x in rows]) if rows else np.zeros((0, 2))
    xi, eta = tangent(ra, dec, pos[:, 0], pos[:, 1]) if rows else (np.array([]), np.array([]))
    keep = []
    for i, x in enumerate(rows):
        if not (abs(xi[i]) <= size / 2 and abs(eta[i]) <= size / 2) or not zp.good(x):
            continue
        d = np.hypot((pos[:, 0] - x["ra"]) * np.cos(np.radians(x["dec"])), pos[:, 1] - x["dec"]) * 3600
        if (d < zp.ISO_ARCSEC).sum() > 1:
            continue
        keep.append({k: x[k] for k in ("ra", "dec", "j_m", "h_m", "k_m")})
    return keep, len(rows)


# ---------------------------------------------------------------- stage 1: select

def retrying(fn):
    """Repeats a catalogue query after a server error or a time-out (waits 20 s, 60 s, 120 s, 240 s, 480 s); the query itself is unchanged."""
    import time, urllib.error
    def wrapped(*a):
        for wait in (20, 60, 120, 240, 480, None):
            try:
                return fn(*a)
            except (urllib.error.URLError, TimeoutError, OSError):
                if wait is None:
                    raise
                time.sleep(wait)
    return wrapped


def stage_select() -> None:
    """Chooses the regions in the written order. The catalogue counts of the next candidates are read six at a time (a speed-up only: the counts do not depend on each other and are replayed in the written order)."""
    from concurrent.futures import ThreadPoolExecutor
    log = run_log()
    out = {"run_log": log, "bands": {}}
    for band, spec in BANDS.items():
        chosen, tried = [], []
        fn = retrying(gaia_stars if band == "gaia" else twomass_stars)
        cands = list(candidates())
        cache: dict = {}
        with ThreadPoolExecutor(6) as pool:
            i = 0
            while i < len(cands) and len(chosen) < 3:
                batch = []
                for c in cands[i:i + 24]:
                    if not any(sep_deg(c, (x["ra"], x["dec"])) < SEPARATION_DEG for x in chosen):
                        batch.append(c)
                for c, res in zip(batch, pool.map(lambda c: fn(c[0], c[1], spec["size_deg"]), batch)):
                    cache[c] = res
                for c in cands[i:i + 24]:
                    if len(chosen) == 3:
                        break
                    if any(sep_deg(c, (x["ra"], x["dec"])) < SEPARATION_DEG for x in chosen):
                        continue
                    stars, nrows = cache[c]
                    tried.append({"ra": c[0], "dec": c[1], "n_reference_stars": len(stars), "n_catalogue_rows": nrows})
                    print(band, c[0], c[1], len(stars), flush=True)
                    if len(stars) >= MIN_STARS_PER_REGION:
                        chosen.append({"ra": c[0], "dec": c[1], "b_deg": round(galactic_b(*c), 2), "stars": stars})
                i += 24
        out["bands"][band] = {"size_deg": spec["size_deg"], "regions": chosen, "candidates_tried": tried, "qualifying_regions": len(chosen)}
    LOCAL.mkdir(exist_ok=True)
    SELECTION.write_text(json.dumps(out))
    print("wrote", SELECTION, {b: v["qualifying_regions"] for b, v in out["bands"].items()})


# ---------------------------------------------------------------- stage 2: estimate

def listing(region):
    return rb.sia_query(region["ra"], region["dec"], rb.Budget(3600), True, cache=CACHE)["observations"]


def band_observations(band: str, region) -> list[dict]:
    spec = BANDS[band]
    obs = [o for o in listing(region) if o["em_max_um"] > spec["wmin"] and o["em_min_um"] < spec["wmax"]]
    return sorted(obs, key=lambda o: (o["mjd_start"], o["detector"]))


def stage_estimate() -> None:
    sel = json.loads(SELECTION.read_text())
    est = {"bands": {}}
    worst = expected = 0
    for band, v in sel["bands"].items():
        est["bands"][band] = []
        for reg in v["regions"]:
            n = len(band_observations(band, reg))
            b_worst = n * EST_FILE_BYTES[band]
            b_exp = min(n, MAX_EXPOSURES * 3) * EST_FILE_BYTES[band]
            worst += b_worst
            expected += b_exp
            est["bands"][band].append({"ra": reg["ra"], "dec": reg["dec"], "n_listed_on_overlapping_detectors": n, "bytes_if_all": b_worst, "bytes_expected": b_exp})
    remaining = CAP_TOTAL - ALREADY_USED
    budget = min(BUDGET_BYTES, remaining)
    est.update({"worst_case_bytes": worst, "expected_bytes": expected, "preregistered_budget_bytes": BUDGET_BYTES, "remaining_cap_bytes": remaining,
                "effective_budget_bytes": budget, "fits": bool(min(worst, budget) <= remaining and budget <= remaining)})
    ESTIMATE.write_text(json.dumps(est, indent=1))
    print(json.dumps({k: v for k, v in est.items() if k != "bands"}, indent=1))


# ---------------------------------------------------------------- stage 3: download

def stage_download() -> None:
    log0 = run_log()
    sel = json.loads(SELECTION.read_text())
    est = json.loads(ESTIMATE.read_text())
    if not est["fits"]:
        raise SystemExit("the estimate does not fit inside the remaining cap: nothing is downloaded")
    log = json.loads(DOWNLOAD_LOG.read_text()) if DOWNLOAD_LOG.exists() else {"run_log": log0, "regions": {}, "total_bytes": 0}
    budget = rb.Budget(BUDGET_SECONDS)
    total = log["total_bytes"]
    for band, v in sel["bands"].items():
        for reg in v["regions"]:
            key = f"{band}:{reg['ra']}:{reg['dec']}"
            if key in log["regions"] and log["regions"][key].get("status") == "done":
                continue
            accepted, files = 0, []
            for o in band_observations(band, reg):
                if accepted >= MAX_EXPOSURES or total >= BUDGET_BYTES or budget.left() <= 0:
                    break
                try:
                    c = cutouts.fetch(o["access_url"], reg["ra"], reg["dec"], BANDS[band]["size_deg"], cache_dir=CACHE / "cutouts", offline=False)
                    p = Path(c["path"])
                    n = p.stat().st_size
                    total += n
                    ep = quality.load(str(p), p.stem, reg["ra"], reg["dec"])
                    lam = float(ep.wavelength_um) if ep.usable else None
                    inband = lam is not None and BANDS[band]["wmin"] <= lam <= BANDS[band]["wmax"]
                    accepted += bool(inband)
                    files.append({"file": p.name, "obs_id": o["obs_id"], "detector": o["detector"], "sha256": sha_file(p), "bytes": n, "centre_wavelength_um": lam, "in_band_at_centre": bool(inband)})
                except Exception as e:  # noqa: BLE001  (a failed download is recorded, not retried with other settings)
                    files.append({"obs_id": o["obs_id"], "error": f"{type(e).__name__}: {str(e)[:120]}"})
                log["total_bytes"] = total
                log["regions"][key] = {"status": "running", "files": files}
                DOWNLOAD_LOG.write_text(json.dumps(log, indent=1))
            stopped = "budget" if total >= BUDGET_BYTES else ("time" if budget.left() <= 0 else "")
            log["regions"][key] = {"status": "done", "accepted_in_band": accepted, "stopped_by": stopped, "files": files}
            DOWNLOAD_LOG.write_text(json.dumps(log, indent=1))
            print(key, "accepted", accepted, f"{total / 1e6:.1f} MB", flush=True)


# ---------------------------------------------------------------- stage 4: measure

def ols_slope(x: np.ndarray, y: np.ndarray):
    n = len(x)
    if n < 3:
        return None
    xm, ym = x.mean(), y.mean()
    sxx = ((x - xm) ** 2).sum()
    if sxx == 0:
        return None
    b = ((x - xm) * (y - ym)).sum() / sxx
    res = y - (ym + b * (x - xm))
    se = math.sqrt((res ** 2).sum() / (n - 2) / sxx)
    return float(b), float(se)


def xp_for(ids: list[str]):
    import csv
    import io
    import zipfile
    xp, grid = {}, None
    for i in range(0, len(ids), 40):
        b = gx._post(gx.DATA, {"RETRIEVAL_TYPE": "XP_SAMPLED", "ID": ",".join(ids[i:i + 40]), "FORMAT": "csv", "DATA_STRUCTURE": "DATAMODEL_STANDARD", "RELEASE": "Gaia DR3"}, timeout=300)
        files = [zipfile.ZipFile(io.BytesIO(b)).read(n).decode() for n in zipfile.ZipFile(io.BytesIO(b)).namelist()] if b[:2] == b"PK" else [b.decode()]
        for t in files:
            rr = list(csv.DictReader(io.StringIO(t)))
            if rr:
                grid = grid or [float(r["wavelength"]) for r in rr]
                xp[rr[0]["source_id"]] = [float(r["flux"]) for r in rr]
    return xp, grid


def stage_measure() -> None:
    log0 = run_log()
    sel = json.loads(SELECTION.read_text())
    dl = json.loads(DOWNLOAD_LOG.read_text())
    xp_path = LOCAL / "zp_xp.json"
    if xp_path.exists():
        xpd = json.loads(xp_path.read_text())
    else:
        ids = sorted({s["source_id"] for r in sel["bands"]["gaia"]["regions"] for s in r["stars"]})
        xp, grid = xp_for(ids)
        xpd = {"xp": xp, "grid": grid}
        xp_path.write_text(json.dumps(xpd))
    rows = []
    for band, v in sel["bands"].items():
        spec = BANDS[band]
        for reg in v["regions"]:
            key = f"{band}:{reg['ra']}:{reg['dec']}"
            for fe in dl["regions"].get(key, {}).get("files", []):
                if "file" not in fe:
                    continue
                f = CACHE / "cutouts" / fe["file"]
                for s in reg["stars"]:
                    ep = quality.load(str(f), f.stem, s["ra"], s["dec"])
                    if not ep.usable:
                        continue
                    lam = float(ep.wavelength_um)
                    if not (spec["wmin"] <= lam <= spec["wmax"]):
                        continue
                    ra, dec = s["ra"], s["dec"]
                    if band == "gaia":
                        dt = (ep.mjd - gx.REF_EPOCH_MJD) / 365.25
                        ra += (s["pmra"] or 0.0) * dt / 3.6e6 / np.cos(np.radians(dec))
                        dec += (s["pmdec"] or 0.0) * dt / 3.6e6
                        if s["source_id"] not in xpd["xp"]:
                            continue
                        exp = gx.expected_jy(xpd["xp"][s["source_id"]], xpd["grid"], lam, float(ep.bandwidth_um))
                        mag = s["phot_g_mean_mag"]
                    else:
                        exp = zp.expected_jy(s, lam)
                        mag = s["h_m"]
                    if exp is None or mag is None:
                        continue
                    x, y = ep.wcs.all_world2pix(ra, dec, 0)
                    ny, nx = ep.image.shape
                    if not (8 < x < nx - 9 and 8 < y < ny - 9):
                        continue
                    p = compare.photometry_v2(ep.image, ep.variance, ep.bad, float(x), float(y))
                    if not np.isfinite(p["flux"]) or p["neighbour_in_aperture"] or not p["flux_err"] > 0:
                        continue
                    meas = p["flux"] * zp.PIX_SR * 1e6
                    rows.append({"band": band, "field": key, "file": fe["file"], "detector": int(ep.detector), "wavelength_um": round(lam, 4), "mag": float(mag),
                                 "snr": round(p["flux"] / p["flux_err"], 1), "expected_jy": exp, "measured_jy": meas, "ratio": meas / exp})
    result = {"label": "EXPERIMENTAL: empirical scale of OUR 2-pixel aperture against reference catalogues; not a calibration of the instrument; no limiting magnitude",
              "run_log": log0, "downloaded_bytes": dl["total_bytes"], "bands": {}}
    for band, v in sel["bands"].items():
        b = {"size_deg": v["size_deg"], "qualifying_regions": v["qualifying_regions"], "regions": [{"ra": r["ra"], "dec": r["dec"], "n_reference_stars": len(r["stars"])} for r in v["regions"]], "detectors": {}}
        br = [r for r in rows if r["band"] == band and r["snr"] >= 10]
        b["n_star_exposures_snr10"] = len(br)
        if v["qualifying_regions"] < 3 or len(br) < MIN_N:
            b["status"] = "NOT TESTED"
            b["reason"] = f"{v['qualifying_regions']} qualifying fields (3 needed) and {len(br)} star-exposures with S/N >= 10 (20 needed)"
        else:
            b["status"] = "TESTED"
            for det in sorted({r["detector"] for r in br}):
                d = [r for r in br if r["detector"] == det]
                ratio = np.array([r["ratio"] for r in d]); lam = np.array([r["wavelength_um"] for r in d]); mag = np.array([r["mag"] for r in d])
                med = float(np.median(ratio)); sc = float(1.4826 * np.median(np.abs(ratio - med)))
                lo = lam <= np.median(lam)
                h = [float(np.median(ratio[m])) if m.sum() else None for m in (lo, ~lo)]
                sem = 1.25 * sc / math.sqrt(len(d))
                a3 = h[0] is not None and h[1] is not None and abs(h[0] - h[1]) <= 2 * sem * math.sqrt(2)
                fm = {k: float(np.median([r["ratio"] for r in d if r["field"] == k])) for k in sorted({r["field"] for r in d})}
                a4 = len(fm) >= 2 and (max(fm.values()) - min(fm.values())) / med <= FIELD_SPREAD
                sl = ols_slope(mag, ratio)
                a5 = sl is not None and abs(sl[0]) <= 1.96 * sl[1]
                crit = {"A1_n_ge_20": len(d) >= MIN_N, "A2_scatter_le_15pct": med > 0 and sc / med <= MAX_SCATTER, "A3_halves_agree": bool(a3),
                        "A4_field_spread_le_15pct": bool(a4), "A5_no_trend_with_brightness": bool(a5)}
                b["detectors"][str(det)] = {"n": len(d), "median_ratio": round(med, 4), "scatter": round(sc, 4), "relative_scatter": round(sc / med, 4) if med else None,
                                            "median_ratio_short_half": h[0], "median_ratio_long_half": h[1], "field_medians": fm,
                                            "field_spread_over_median": round((max(fm.values()) - min(fm.values())) / med, 4) if med else None,
                                            "slope_per_mag": sl[0] if sl else None, "slope_se": sl[1] if sl else None, "criteria": crit,
                                            "verdict": "RELIABLE" if all(crit.values()) else "NOT RELIABLE"}
        result["bands"][band] = b
    result["rows"] = rows
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    for band, b in result["bands"].items():
        print(band, b["status"], b.get("reason", ""), {d: (x["n"], x["verdict"], x["criteria"]) for d, x in b["detectors"].items()})


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else ""
    {"select": stage_select, "estimate": stage_estimate, "download": stage_download, "measure": stage_measure}.get(stage, lambda: sys.exit(__doc__))()

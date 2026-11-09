"""Photometric feasibility of the calibration stars: can each star be measured, before any model is fitted?

The coverage survey (survey_calibration_coverage.py) only says that the archive holds exposures of a star.
Bright standards can be saturated in every exposure, so coverage is not suitability. This probe measures
a spread of exposures of every fit and holdout star with the production code (quality.load and
compare.photometry, unchanged) and records why each exposure is or is not usable.

What it records for an exposure: the production quality issues (flagged pixels by plane name, off-edge,
NaN, bad variance, bad wavelength), the aperture sum and its formal error, the S/N, and the release,
detector, wavelength and time. What it does NOT compute: any statistic across exposures of one star (a ratio,
a scatter, a z-score). Those are the quantities an uncertainty model will be judged on, so nobody looks at
them before the model is frozen. The holdout stars are probed for S/N and flags only.

Rules fixed here, before the first measurement (no commit predates the run):

  Exposures    PER_STAR = 8 exposures per star, evenly spread over the star's exposures sorted by wavelength
               (em_min_um of the archive record), the same rule for every star. A star with no suitable
               exposure among them gets STAGE2 = 16 more, spread over the remaining ones, to see whether
               other wavelengths work. No other exposures are added.
  Suitable     an exposure is suitable if production quality.load finds no reject issue, the aperture sum is
               finite and positive, and flux / flux_err >= SNR_MIN = 10.
  Identity     the star is matched to Gaia DR3 by position (propagated to 2026.0) within MATCH_ARCSEC = 10;
               two Gaia sources within that radius whose G differ by less than 1 mag make it ambiguous.
  Isolation    no other Gaia source with G < G_star + 2.5 within ISOLATION_PX = 7 pixels (6.15 arcsec each).
  Feasible     identity confirmed, isolated, not on the a-priori exclusion list, and at least
               MIN_SUITABLE = 3 suitable exposures.
  Exclusions   fixed from the independent review of the survey, before photometry, and not verified against
               the literature here: HZ 43 (M-dwarf companion about 3 arcsec away), Feige 34 (infrared excess,
               suspected companion), HD 93521 (rapidly rotating pulsating O star), BD+33 2642 (post-AGB star
               with a nebula). They are probed and reported and do not count.
  Sides        a side is adequate with at least MIN_SIDE = 5 feasible stars (the survey's own minimum). If
               either side is not, the result is INSUFFICIENT and the stars are not re-split.

Compatible pairs are not a gate: a pair needs two exposures at the same wavelength, and those can only be
found after downloading every exposure of a star (the wavelength at the target pixel is in the cutout, not
in the archive record). We report how many pairs the probed exposures contain and say that the count is
a lower bound.

D1 only: the survey used D1. D2 to D6 are NOT_TESTED.

Output: submission/benchmark/calibration_photometric_feasibility.json. Needs the network (IRSA cutouts,
Gaia); every answer is cached under data/cache/.
"""

from __future__ import annotations

import argparse
import json
import time
import warnings
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from hipparchus import archive, catalogs, cutouts, quality
from hipparchus.cache_io import atomic_write
from hipparchus.compare import compatibility, photometry

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "submission" / "benchmark" / "calibration_coverage_v3.json"
OUT = ROOT / "submission" / "benchmark" / "calibration_photometric_feasibility.json"
CACHE = ROOT / "data" / "cache" / "calibration_coverage"      # the survey's archive answers
GAIA_CACHE = ROOT / "data" / "cache" / "calibration_probe"
PIXEL_ARCSEC = catalogs.PIXEL_ARCSEC
DETECTOR = "SPHEREx-D1"
PER_STAR, STAGE2, SNR_MIN, MIN_SUITABLE, MIN_SIDE = 8, 16, 10.0, 3, 5
MATCH_ARCSEC, ISOLATION_PX, DELTA_G = 10.0, 7.0, 2.5
SATURATION_PLANES = ("OVERFLOW", "NONLINEAR")     # the planes the project's saturation challenge refuses on
EXCLUDED_A_PRIORI = {"hz_43": "M-dwarf companion about 3 arcsec away", "feige_34": "infrared excess, suspected companion",
                     "hd_93521": "rapidly rotating, pulsating O star", "bdp33_2642": "post-AGB star with a nebula"}
G_BINS = ((-99, 10), (10, 12), (12, 14), (14, 16), (16, 99))
WAVE_BINS = ((0.7, 0.85), (0.85, 0.95), (0.95, 1.05), (1.05, 1.2))


# ---------------------------------------------------------------- pure helpers (tested offline)

def spread(items: list, k: int) -> list:
    """k items evenly spread over the list, the same rule for every star; all of them if there are at most k."""
    if len(items) <= k:
        return list(items)
    idx = sorted({int(round(i)) for i in np.linspace(0, len(items) - 1, k)})
    return [items[i] for i in idx]


def classify(issues: list[tuple[str, str]], flux: float, flux_err: float) -> list[str]:
    """Reasons an exposure is not suitable (empty list = suitable). issues are (code, severity) of the production check."""
    reasons = [code for code, sev in issues if sev == "reject"]
    if not (np.isfinite(flux) and np.isfinite(flux_err)):
        reasons.append("aperture_invalid")
    elif flux <= 0:
        reasons.append("flux_not_positive")
    elif flux_err <= 0 or flux / flux_err < SNR_MIN:
        reasons.append("snr_below_%g" % SNR_MIN)
    return reasons


# True when any saturation flag is present in the counts.
def saturated(flag_counts: dict) -> bool:
    return any(p in flag_counts for p in SATURATION_PLANES)


def gaia_identity(rows: list[dict], ra: float, dec: float) -> dict:
    """Match the star to Gaia by position at 2026.0, and judge isolation (see the rules in the module text)."""
    moved = []
    for r in rows:
        if r["ra"] is None or r["dec"] is None:
            continue
        pr, pd = catalogs.propagate(r["ra"], r["dec"], r["pmra"], r["pmdec"], catalogs.GAIA_EPOCH, 2026.0)
        moved.append((catalogs.sep_arcsec(ra, dec, pr, pd), r))
    moved.sort(key=lambda t: t[0])
    near = [t for t in moved if t[0] <= MATCH_ARCSEC]
    if not near:
        return {"identity": "no_gaia_match", "g": None, "isolated": None}
    d0, star = near[0]
    g = star["g"]
    ambiguous = any(r["g"] is not None and g is not None and abs(r["g"] - g) < 1.0 for _, r in near[1:])
    comparable = [(d, r) for d, r in moved if r is not star and r["g"] is not None and g is not None
                  and r["g"] < g + DELTA_G and d / PIXEL_ARCSEC < ISOLATION_PX]
    return {"identity": "ambiguous" if ambiguous else "confirmed", "gaia_source_id": star["source_id"], "g": g,
            "match_arcsec": round(d0, 2), "isolated": not comparable,
            "nearest_comparable_neighbour_arcsec": round(min(d for d, _ in comparable), 2) if comparable else None}


# Summarise one star's rows: how many are usable and why the others were not.
def star_summary(key: str, ident: dict, rows: list[dict]) -> dict:
    suitable = [r for r in rows if r["suitable"]]
    reasons = Counter(c for r in rows for c in r["reasons"])
    excluded = key in EXCLUDED_A_PRIORI
    feasible = (ident["identity"] == "confirmed" and bool(ident["isolated"]) and not excluded and len(suitable) >= MIN_SUITABLE)
    return {"probed": len(rows), "suitable": len(suitable), "saturation_flagged": sum(r["saturation_flagged"] for r in rows),
            "rejection_reasons": dict(reasons), "gaia": ident, "excluded_a_priori": EXCLUDED_A_PRIORI.get(key),
            "median_snr_of_suitable": float(np.median([r["snr"] for r in suitable])) if suitable else None,
            "feasible": feasible,
            "why_not": None if feasible else [w for w, bad in (
                ("identity_" + ident["identity"], ident["identity"] != "confirmed"), ("not_isolated", ident["isolated"] is False),
                ("excluded_a_priori", excluded), ("fewer_than_%d_suitable_exposures" % MIN_SUITABLE, len(suitable) < MIN_SUITABLE)) if bad]}


# Say whether enough stars on one side of the split are feasible.
def side_verdict(summaries: dict, names: list[str]) -> dict:
    n = sum(summaries[k]["feasible"] for k in names)
    return {"stars": len(names), "feasible": n, "adequate": n >= MIN_SIDE, "needed": MIN_SIDE,
            "feasible_names": [k for k in names if summaries[k]["feasible"]]}


def tables(all_rows: list[dict], g_of: dict) -> dict:
    """Rejection and saturation by Gaia G, wavelength, release and detector."""
    # Summarise the rows grouped by one key, such as band or brightness.
    def block(key_fn, labels):
        out = {}
        for lab in labels:
            sel = [r for r in all_rows if key_fn(r) == lab]
            if sel:
                out[str(lab)] = {"probed": len(sel), "suitable": sum(r["suitable"] for r in sel),
                                 "saturation_flagged": sum(r["saturation_flagged"] for r in sel),
                                 "any_reject": sum(bool(r["reasons"]) for r in sel)}
        return out
    gb = lambda r: next((f"{lo}-{hi}" for lo, hi in G_BINS if g_of.get(r["star"]) is not None and lo <= g_of[r["star"]] < hi), "no_G")
    wb = lambda r: next((f"{lo}-{hi} um" for lo, hi in WAVE_BINS if r["wavelength_um"] is not None and lo <= r["wavelength_um"] < hi), "other")
    return {"by_gaia_G": block(gb, [f"{lo}-{hi}" for lo, hi in G_BINS] + ["no_G"]),
            "by_wavelength": block(wb, [f"{lo}-{hi} um" for lo, hi in WAVE_BINS] + ["other"]),
            "by_release": block(lambda r: r["release"], sorted({r["release"] for r in all_rows})),
            "by_detector": block(lambda r: r["detector"], sorted({r["detector"] for r in all_rows}))}


# ---------------------------------------------------------------- measurements (network)

def measure(star: str, ra: float, dec: float, o: dict) -> tuple[dict, object]:
    """One exposure through the production code. Returns (evidence row, epoch or None)."""
    base = {"star": star, "obs_id": o["obs_id"], "release": o["release"], "detector": o["detector"], "mjd": o.get("mjd_mid")}
    try:
        c = cutouts.fetch(o["access_url"], ra, dec)
        ep = quality.load(c["path"], o["obs_id"], ra, dec, None)
    except Exception as e:  # one broken file must not stop the probe; it is a recorded result
        return {**base, "wavelength_um": None, "issues": [], "flag_counts": {}, "saturation_flagged": False, "flux": None,
                "flux_err": None, "snr": None, "suitable": False, "reasons": ["load_failed:" + type(e).__name__]}, None
    ph = photometry(ep.image, ep.variance, ep.bad, ep.x, ep.y)
    issues = [(i.code, i.severity) for i in ep.issues]
    reasons = classify(issues, ph["flux"], ph["flux_err"])
    snr = ph["flux"] / ph["flux_err"] if np.isfinite(ph["flux"]) and ph["flux_err"] and ph["flux_err"] > 0 else None
    return {**base, "wavelength_um": float(ep.wavelength_um), "bandwidth_um": float(ep.bandwidth_um), "issues": issues,
            "flag_counts": dict(ep.flag_counts), "saturation_flagged": saturated(ep.flag_counts),
            "flux": None if not np.isfinite(ph["flux"]) else float(ph["flux"]),
            "flux_err": None if not np.isfinite(ph["flux_err"]) else float(ph["flux_err"]),
            "n_sky": ph["n_sky"], "n_bad_in_aperture": ph["n_bad"], "snr": None if snr is None else float(snr),
            "suitable": not reasons, "reasons": reasons}, ep


# Return the Gaia rows near a star, from the cache when present.
def gaia_rows(key: str, ra: float, dec: float) -> dict:
    GAIA_CACHE.mkdir(parents=True, exist_ok=True)
    p = GAIA_CACHE / f"gaia_{key}.json"
    if p.exists():
        return json.loads(p.read_text())
    g = catalogs.gaia_cone(ra, dec, radius_arcsec=60.0)
    if g["status"] == "ok":
        atomic_write(p, (json.dumps(g) + "\n").encode())
    return g


# Probe every candidate star and write the feasibility result.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=OUT)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    survey = json.loads(SRC.read_text())
    split = survey["proposed_split"]
    stars = {k: survey["candidates"][k] for k in split["fit"] + split["holdout"]}
    rows_by_star, epochs_by_star, ident = defaultdict(list), defaultdict(list), {}

    for key, c in stars.items():
        g = gaia_rows(key, c["ra"], c["dec"])
        ident[key] = gaia_identity(g["rows"], c["ra"], c["dec"]) if g["status"] == "ok" else {"identity": "gaia_unreachable", "g": None, "isolated": None}
        manifest = archive.query(c["ra"], c["dec"], timeout=60, retries=2, manifest_dir=CACHE)
        wanted = set(c["coverage"]["d1_exposure_ids"])
        obs = sorted((o for o in manifest["observations"] if o["detector"] == DETECTOR and o["obs_id"] in wanted),
                     key=lambda o: (o["em_min_um"], o["obs_id"]))
        stage1 = spread(obs, PER_STAR)
        rest = [o for o in obs if o not in stage1]
        for stage, batch in (("stage1", stage1), ("stage2", None)):
            if stage == "stage2":
                if any(r["suitable"] for r in rows_by_star[key]):
                    break
                batch = spread(rest, STAGE2)
            with ThreadPoolExecutor(args.workers) as pool:
                for row, ep in pool.map(lambda o: measure(key, c["ra"], c["dec"], o), batch):
                    row["stage"] = stage
                    rows_by_star[key].append(row)
                    if ep is not None and row["suitable"]:
                        epochs_by_star[key].append(ep)
        s = rows_by_star[key]
        print(f"{key:14s} G={ident[key].get('g')} {ident[key]['identity']:10s} probed {len(s):2d} suitable {sum(r['suitable'] for r in s):2d} "
              f"saturated {sum(r['saturation_flagged'] for r in s):2d}  {time.perf_counter() - t0:.0f}s", flush=True)

    summaries = {k: star_summary(k, ident[k], rows_by_star[k]) for k in stars}
    for k in stars:  # pairs among the suitable probed exposures: a lower bound, not a gate
        eps = sorted(epochs_by_star[k], key=lambda e: e.mjd)
        summaries[k]["compatible_comparison_pairs_in_probed_sample"] = sum(
            1 for i in range(len(eps)) for j in range(i + 1, len(eps))
            if (lambda v: v.comparable and v.kind == "comparison")(compatibility(eps[i], eps[j])))
    all_rows = [r for k in stars for r in rows_by_star[k]]
    fit, hold = side_verdict(summaries, split["fit"]), side_verdict(summaries, split["holdout"])
    out = {
        "schema_version": 1,
        "label": "MEASURED on real SPHEREx D1 cutouts; feasibility only (flags, S/N, identity); no cross-exposure statistics",
        "rules": __doc__.split("Rules fixed here, before the first measurement (no commit predates the run):")[1].split("D1 only:")[0].strip(),
        "parameters": {"per_star": PER_STAR, "stage2": STAGE2, "snr_min": SNR_MIN, "min_suitable": MIN_SUITABLE, "min_side": MIN_SIDE,
                       "match_arcsec": MATCH_ARCSEC, "isolation_px": ISOLATION_PX, "delta_g": DELTA_G,
                       "saturation_planes": list(SATURATION_PLANES)},
        "source_survey": {"file": "submission/benchmark/calibration_coverage_v3.json", "outcome": survey["outcome"]},
        "fit": fit, "holdout": hold,
        "outcome": "FEASIBLE" if fit["adequate"] and hold["adequate"] else "INSUFFICIENT",
        "outcome_note": "A side needs at least %d feasible stars; the stars are not re-split after this result." % MIN_SIDE,
        "n_exposures_probed": len(all_rows), "n_suitable": sum(r["suitable"] for r in all_rows),
        "tables": tables(all_rows, {k: ident[k].get("g") for k in stars}),
        "rejection_reasons_total": dict(Counter(c for r in all_rows for c in r["reasons"])),
        "stars": summaries, "exposures": all_rows,
        "limitations": ["D1 only; D2 to D6 are NOT_TESTED.",
                        "A spread of at most 8 (24 after stage 2) exposures per star, not all of them; counts are for that sample.",
                        "Compatible pairs need the wavelength at the target pixel, which is in the cutout; the pair counts here are a lower bound.",
                        "Gaia G is not the SPHEREx band; red stars are brighter there. Gaia photometry of stars brighter than G = 6 is unreliable (none here).",
                        "Fit and holdout stars share observing weeks (see calibration_time_overlap.json); this probe does not change that."],
        "runtime_s": time.perf_counter() - t0,
    }
    atomic_write(args.output, (json.dumps(out, indent=1, allow_nan=False, default=str) + "\n").encode())
    print(json.dumps({k: out[k] for k in ("outcome", "fit", "holdout", "n_exposures_probed", "n_suitable", "rejection_reasons_total")}, indent=1, default=str))


if __name__ == "__main__":
    main()

"""Independent ground-based check of the RW Aur brightening (docs/EXTERNAL_CHECK_PROPOSAL.md).

Reads one ASAS-SN Sky Patrol V3 light curve (CSV, kept OUTSIDE the repository), applies the
method and the pass/fail rule exactly as fixed in the proposal, and writes only the derived
comparison plus a checksum of the retrieved file to submission/evidence/external_check_rw_aur.json.
No photometry rows are written.

    python backend/scripts/make_external_check.py LC.csv --retrieved 2026-12-07

Rules (fixed before the groups were computed, see the proposal):
  * epoch groups: the 18 usable SPHEREx D1 epochs of the stored run, split at the two gaps;
  * ground points within +-10 days of each group's mean date, at least 3 points;
  * median magnitude, error = 1.4826*MAD/sqrt(n), floor 0.02 mag;
  * change between groups, error in quadrature; consistent / not consistent / inconclusive at 3x error.
Quality: the primary run hides the Sky Patrol "Default" mask 0x617 (bad pixel, SATURATED aperture,
image not good, negative pixel, poor WCS, poor zero-point fit) and non-detections; the run with every
row is reported as a sensitivity check and does not change the verdict.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

# Evidence folder and the fixed settings of the check, as set in the proposal.
ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "submission" / "evidence"
WINDOW_DAYS = 10.0
MIN_POINTS = 3
ERR_FLOOR = 0.02
K = 3.0
DEFAULT_MASK = 0x617
SATURATED_BIT = 0x2
MJD_OFFSET = 2400000.5
GROUP_SPLITS = (61200.0, 61250.0)  # first epochs after these MJDs start the next group
PAIRS = (("sep2025", "mar2026"), ("sep2025", "sep2026"))


# Dates of the usable SPHEREx epochs, split into the three observing groups.
def groups_from_run(run: dict) -> dict[str, list[float]]:
    mjds = sorted(e["mjd"] for e in run["epochs"] if e.get("usable"))
    out: dict[str, list[float]] = {"sep2025": [], "mar2026": [], "sep2026": []}
    for m in mjds:
        key = "sep2025" if m < 61000 else ("mar2026" if m < GROUP_SPLITS[0] else "sep2026")
        out[key].append(m)
    return out


def spherex_signs(table: dict) -> dict[str, dict]:
    """Direction of the SPHEREx change per group pair: flux ratio above 1 means brighter."""
    res = {}
    for a, b in PAIRS:
        ratios = []
        for p in table["pairs"]:
            ga = "sep2025" if p["a"].startswith("2025W36") else ("mar2026" if p["a"][:8] in ("2026W10_", "2026W11") else "sep2026")
            gb = "mar2026" if p["b"][:8] in ("2026W10_", "2026W11") else "sep2026"
            if (ga, gb) == (a, b):
                ratios.append(p["ratio"])
        res[f"{a}->{b}"] = {
            "n_pairs": len(ratios),
            "flux_ratio_min": min(ratios) if ratios else None,
            "flux_ratio_max": max(ratios) if ratios else None,
            "sign": "brighter" if ratios and min(ratios) > 1 else ("fainter" if ratios and max(ratios) < 1 else "mixed"),
        }
    return res


# Rows of the ground light curve CSV, without the leading comment lines.
def read_curve(path: Path) -> list[dict]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(line for line in fh if not line.startswith("#")))


# Points to keep: drop rows hit by the quality mask, optionally non-detections, and rows without a finite magnitude.
def usable(rows: list[dict], mask: int, detected_only: bool) -> list[tuple[float, float]]:
    pts = []
    for r in rows:
        if detected_only and r["detected"] != "1":
            continue
        if int(float(r["quality"])) & mask:
            continue
        try:
            mjd = float(r["bjd"]) - MJD_OFFSET
            mag = float(r["mag"])
        except ValueError:
            continue
        if math.isfinite(mag):
            pts.append((mjd, mag))
    return pts


# Median magnitude and its error for the ground points near a group's mean date, or not covered if too few.
def group_stats(pts: list[tuple[float, float]], centre: float) -> dict:
    sel = sorted(m for t, m in pts if abs(t - centre) <= WINDOW_DAYS)
    n = len(sel)
    if n < MIN_POINTS:
        return {"centre_mjd": round(centre, 3), "n": n, "covered": False}
    med = statistics.median(sel)
    mad = statistics.median(abs(x - med) for x in sel)
    err = max(ERR_FLOOR, 1.4826 * mad / math.sqrt(n))
    return {"centre_mjd": round(centre, 3), "n": n, "covered": True, "median_mag": round(med, 4), "err_mag": round(err, 4)}


# Compare each group pair with the SPHEREx direction and give the overall verdict with per-pair detail.
def verdict(sx: dict[str, dict], gs: dict[str, dict]) -> tuple[str, dict]:
    detail = {}
    outcomes = []
    for a, b in PAIRS:
        key = f"{a}->{b}"
        ga, gb = gs[a], gs[b]
        if not (ga["covered"] and gb["covered"]):
            detail[key] = {"covered": False, "outcome": "not covered"}
            outcomes.append("not covered")
            continue
        d = gb["median_mag"] - ga["median_mag"]  # negative = brighter
        e = math.hypot(ga["err_mag"], gb["err_mag"])
        ground = "brighter" if d < 0 else "fainter"
        significant = abs(d) >= K * e
        if significant and ground == sx[key]["sign"]:
            out = "consistent"
        elif significant and ground != sx[key]["sign"]:
            out = "opposite"
        else:
            out = "not significant"
        detail[key] = {"covered": True, "delta_mag": round(d, 4), "err_mag": round(e, 4), "n_sigma": round(abs(d) / e, 2),
                       "ground_direction": ground, "spherex_direction": sx[key]["sign"], "outcome": out}
        outcomes.append(out)
    if all(o == "consistent" for o in outcomes):
        v = "consistent"
    elif any(o == "opposite" for o in outcomes):
        v = "not consistent"
    else:
        v = "inconclusive"
    return v, detail


# Run the whole analysis for one mask setting.
def analyse(rows: list[dict], run: dict, table: dict, mask: int, detected_only: bool) -> dict:
    pts = usable(rows, mask, detected_only)
    grp = groups_from_run(run)
    gs = {k: group_stats(pts, sum(v) / len(v)) for k, v in grp.items()}
    gs = {k: {**v, "n_spherex_epochs": len(grp[k])} for k, v in gs.items()}
    v, detail = verdict(spherex_signs(table), gs)
    return {"mask": hex(mask), "detected_only": detected_only, "n_rows_kept": len(pts), "groups": gs, "pairs": detail, "verdict": v}


# The full result: source details, caveats, the primary run, two sensitivity runs and the verdict.
def build(csv_path: Path, retrieved: str) -> dict:
    raw = csv_path.read_bytes()
    rows = read_curve(csv_path)
    run = json.loads((EVID / "rw_aur_spherex-d1.json").read_text())
    table = json.loads((EVID / "floor_pair_table.json").read_text())
    sat = [r for r in rows if int(float(r["quality"])) & SATURATED_BIT and float(r["bjd"]) - MJD_OFFSET > 60800]
    late = [r for r in rows if float(r["bjd"]) - MJD_OFFSET > 60800]
    primary = analyse(rows, run, table, DEFAULT_MASK, True)
    return {
        "label": "EXPERIMENTAL",
        "what": "Independent ground-based check of the RW Aur brightening (docs/EXTERNAL_CHECK_PROPOSAL.md); derived numbers only, no photometry rows.",
        "source": {
            "service": "ASAS-SN Sky Patrol V3",
            "url": "https://asassn-v3.ifa.hawaii.edu/v3/stars/1026680/lc?format=csv",
            "star": "AV3_050749.46+302404.4 (star_id 1026680; Gaia DR3 156430822114424576; 1.5 arcsec from the SPHEREx target position)",
            "release_id": "85548276addd484b7350baf89097b074d920afab0ecdef6fb997ef7de4e4af9b",
            "serve_id": "db0f41e10a70de2f",
            "retrieved": retrieved,
            "file_sha256": hashlib.sha256(raw).hexdigest(),
            "file_bytes": len(raw),
            "rows_in_file": len(rows),
            "rows_after_mjd_60800": len(late),
            "band_used": "g (V-band rows end before the SPHEREx dates)",
            "aperture_pixels": 2.0,
            "pixel_scale_arcsec": 8.0,
            "neighbour_flux_percent": 57,
            "neighbour_flux_note": "Sky Patrol crowding estimate for the g band at the 2 px aperture, from GET /v3/stars/1026680",
        },
        "caveats": [
            "The aperture (2 px of 8 arcsec) holds both RW Aur A and B and a neighbour; Sky Patrol estimates 57 % of the aperture flux comes from neighbours (blend of the binary).",
            "A star this bright can saturate, so the SATURATED_APERTURE flag is applied in the primary run and the rows that carry it are counted (saturated_rows_after_mjd_60800).",
            "ASAS-SN g band (about 0.4 to 0.55 um) differs from SPHEREx D1 (0.75 to 1.12 um): direction and order of magnitude only.",
        ],
        "saturated_rows_after_mjd_60800": len(sat),
        "primary": primary,
        "sensitivity_all_rows": analyse(rows, run, table, 0, False),
        "sensitivity_strict_mask": analyse(rows, run, table, 0x1F7F, True),
        "spherex_directions": spherex_signs(table),
        "rule": {"window_days": WINDOW_DAYS, "min_points": MIN_POINTS, "err_floor_mag": ERR_FLOOR, "n_sigma": K},
        "verdict": primary["verdict"],
        "acknowledgement": "ASAS-SN is supported by the Gordon and Betty Moore Foundation through grants GBMF5490 and GBMF10501, by the Alfred P. Sloan Foundation through grants G-2021-14192 and G-2026-79678, and by the U.S. National Science Foundation through grant AST-2407205 and AST-2407206. Cite Shappee et al. 2014 (ApJ 788, 48) and Kochanek et al. 2017 (PASP 129, 104502).",
    }


# Command line entry: read the light curve and write the result file.
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", type=Path)
    ap.add_argument("--retrieved", required=True)
    ap.add_argument("--out", type=Path, default=EVID / "external_check_rw_aur.json")
    a = ap.parse_args()
    out = build(a.csv, a.retrieved)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"verdict": out["verdict"], "groups": out["primary"]["groups"], "pairs": out["primary"]["pairs"]}, indent=1))


if __name__ == "__main__":
    main()

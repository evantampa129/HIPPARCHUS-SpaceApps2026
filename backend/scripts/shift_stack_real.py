"""ADV-17 (EXPERIMENTAL, SIMULATED movers): shift-and-stack on the stored RW Aur cutouts. Offline, nothing is downloaded.

Epoch sets (all from the 18 usable RW Aur epochs of the local cache):
  G  the 8 epoch pairs that the pair check accepts (two frames each, 182-371 days apart);
  U1 the 11 usable epochs of one 2.6-day visit window (2025 Sep), which the pair check does NOT accept together (different wavelengths);
  U2 the 5 usable epochs of a 6.1-day window (2026 Mar), likewise.
A SIMULATED point source (assumed Gaussian, sigma 1.2 px, flat in wavelength) moves linearly through real cutouts. We stack along a velocity
grid and record whether the best stack recovers it. Controls with no injection: noise-only frames, real frames with shuffled times, real frames.

    python scripts/shift_stack_real.py [--cache DIR] [--quick] [--workers N]      # writes submission/evidence/shift_stack_real.json
                                                                                  # and report/figures/shift_stack_recovery.png
"""

import argparse
import itertools
import json
import math
import os
import sys
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("HIPPARCHUS_PUBLIC", "1")
os.environ.setdefault("HIPPARCHUS_OFFLINE", "1")

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import compare, cutouts, pipeline  # noqa: E402
from hipparchus import shift_stack_real as S  # noqa: E402

OUT = ROOT / "submission" / "evidence" / "shift_stack_real.json"
FIG = ROOT / "report" / "figures" / "shift_stack_recovery.png"
RA, DEC, DETECTOR = 76.956, 30.401, "SPHEREx-D1"
SEED = 20261206
KS = (0.5, 1, 1.5, 2, 3, 4, 6, 8, 12)            # injected flux in units of the single-frame matched-filter flux error
SPEEDS_U = (0.0, 0.3, 0.6, 1.0, 1.4)             # px/day; 0.6-1.4 is the Planet-X-like range
SPEEDS_G = (0.005, 0.02, 0.04)                   # px/day; the longest tracks that fit in a 29 px cutout over 182-371 days
VMAX_U, VMAX_G = 1.6, 0.045
TRACKS_U, TRACKS_G, N_NOISE, N_SHUF = 20, 4, 100, 100
THRESHOLDS = (5.0, 6.0, 7.0)

STATE = {}


# Wilson confidence interval for a fraction k out of n.
def wilson(k, n, z=1.96):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


# Load the stored RW Aur cutouts without any download and keep the usable epochs.
def load(cache):
    f = lambda url, ra, dec, size: cutouts.fetch(url, ra, dec, size, cache_dir=cache, offline=True)  # noqa: E731
    loaded = pipeline.load_epochs(RA, DEC, DETECTOR, fetch_cutout=f)
    eps = [e for e in sorted(loaded["epochs"], key=lambda e: e.mjd) if e.usable]
    return eps, loaded["provenance"]


# Epoch pairs that the pipeline accepts as comparable.
def accepted_pairs(eps):
    return [(a, b) for a, b in itertools.combinations(eps, 2) if compare.compatibility(a, b).comparable
            and compare.compatibility(a, b).kind == "comparison"]


# Build the sets of epochs that the shift-and-stack runs on.
def make_sets(eps):
    sets = {}
    for i, (a, b) in enumerate(accepted_pairs(eps)):
        sets[f"G{i}"] = {"group": "G", "epochs": [a, b], "vmax": VMAX_G, "speeds": SPEEDS_G, "tracks": TRACKS_G, "n_noise": N_NOISE // 8 + 1}
    sets["U1"] = {"group": "U1", "epochs": [e for e in eps if e.mjd < 61000], "vmax": VMAX_U, "speeds": SPEEDS_U, "tracks": TRACKS_U, "n_noise": N_NOISE}
    sets["U2"] = {"group": "U2", "epochs": [e for e in eps if 61100 < e.mjd < 61120], "vmax": VMAX_U, "speeds": SPEEDS_U, "tracks": TRACKS_U, "n_noise": N_NOISE}
    for k, s in sets.items():
        ep = s["epochs"]
        ref = ep[0]
        mid = float(np.mean([e.mjd for e in ep]))
        s["frames"] = [S.Frame(e, ref) for e in ep]
        s["dts"] = [e.mjd - mid for e in ep]
        s["baseline"] = max(s["dts"]) - min(s["dts"])
        s["shape"] = ref.image.shape
        s["vgrid"] = S.velocity_grid(s["baseline"], s["vmax"])
        s["fine_clean"] = [x[:3] for x in S.prepare(s["frames"])]
    return sets


# Draw a random straight track that stays inside the image.
def sample_track(s, speed, rng):
    n = s["shape"][0]
    for _ in range(4000):
        p0 = rng.uniform(S.MARGIN + 2, n - 1 - S.MARGIN - 2, 2)
        a = rng.uniform(0, 2 * np.pi)
        v = speed * np.array([np.cos(a), np.sin(a)])
        if S.track_usable(s["frames"], p0, v, s["dts"]):
            u = S.flux_unit(s["frames"], p0, v, s["dts"])
            if u:
                return p0, v, u
    return None


# Worker task: inject a moving source into one set and see whether the search finds it.
def task_inject(args):
    key, speed, seed = args
    s = STATE["sets"][key]
    rng = np.random.default_rng(seed)
    tr = sample_track(s, speed, rng)
    if tr is None:
        return key, speed, None
    p0, v, u = tr
    res = {}
    for k in KS:
        imgs = S.inject(s["frames"], [f.image for f in s["frames"]], p0, v, s["dts"], k * u)
        fine = [x[:3] for x in S.prepare(s["frames"], images=imgs)]
        best = S.search(fine, s["dts"], s["vgrid"], s["shape"])
        ok = S.recovered(best, p0, v, s["dts"])
        wrong = (best[0] >= S.DETECT_SNR) and not ok
        res[k] = (bool(ok), bool(wrong), float(best[0]))
    return key, speed, {"unit": u, "res": res}


# Worker task: run one control on a set with nothing injected.
def task_control(args):
    key, kind, seed = args
    s = STATE["sets"][key]
    rng = np.random.default_rng(seed)
    if kind == "real":
        best = S.search(s["fine_clean"], s["dts"], s["vgrid"], s["shape"])
        return key, kind, float(best[0])
    if kind == "noise":
        imgs = [np.where(np.isfinite(f.variance), rng.normal(0, np.sqrt(np.where(f.variance > 0, f.variance * f.lam, 0))), 0.0) for f in s["frames"]]
        fine = [x[:3] for x in S.prepare(s["frames"], images=imgs)]
        return key, kind, float(S.search(fine, s["dts"], s["vgrid"], s["shape"])[0])
    n = len(s["dts"])
    while True:
        perm = rng.permutation(n)
        if not (perm == np.arange(n)).all():
            break
    dts = [s["dts"][i] for i in perm]
    return key, kind, float(S.search(s["fine_clean"], dts, s["vgrid"], s["shape"])[0])


EXCL_RADII = (0.0, 4.0, 6.0, 8.0)


def exclude_disc(fine, shape, r):
    """Copy of the fine arrays with no coverage within r reference pixels of the cutout centre (the star), so a track that
    touches the disc in any frame cannot be the best one."""
    if r <= 0:
        return fine
    x0, n, m = S.fine_axes(shape)
    gx = x0 + np.arange(n) / S.Q
    gy = x0 + np.arange(m) / S.Q
    cx, cy = (shape[1] - 1) / 2.0, (shape[0] - 1) / 2.0
    inside = (gx[None, :] - cx) ** 2 + (gy[:, None] - cy) ** 2 <= r ** 2
    return [(fn, fd, cv & ~inside) for fn, fd, cv in fine]


def task_explore(args):
    """Best (S/N, x, y, vx, vy) of a no-injection search with a disc around the star excluded; real or time-shuffled."""
    key, kind, r, seed = args
    s = STATE["sets"][key]
    dts = s["dts"]
    if kind == "shuffled":
        rng = np.random.default_rng(seed)
        while True:
            perm = rng.permutation(len(dts))
            if not (perm == np.arange(len(dts))).all():
                break
        dts = [dts[i] for i in perm]
    best = S.search(exclude_disc(s["fine_clean"], s["shape"], r), dts, s["vgrid"], s["shape"])
    return key, kind, r, [float(x) for x in best]


def explore(sets, workers, quick=False):
    """EXPLORATORY, added after the first full run showed the static residual of RW Aur itself stacking at zero velocity."""
    jobs = []
    for key, s in sets.items():
        n_shuf = 0 if len(s["dts"]) <= 2 else (8 if quick else N_SHUF)
        for r in EXCL_RADII:
            jobs.append((key, "real", r, SEED))
            for t in range(n_shuf):
                jobs.append((key, "shuffled", r, SEED + 9 * 10 ** 6 + 1000 * hash_key(key) + t))
    STATE["sets"] = sets
    with Pool(workers) as pool:
        res = pool.map(task_explore, jobs, chunksize=1)
    groups = {"G": [k for k in sets if k.startswith("G")], "U1": ["U1"], "U2": ["U2"]}
    out = {}
    for g, keys in groups.items():
        per_r = {}
        for r in EXCL_RADII:
            row = {}
            for kind in ("real", "shuffled"):
                v = [b for k, kd, rr, b in res if k in keys and kd == kind and rr == r]
                if not v:
                    continue
                snr = [b[0] for b in v]
                speed = [math.hypot(b[3], b[4]) for b in v]
                near = [math.hypot(b[1] - 14.0, b[2] - 14.0) <= 6.0 for b in v]
                row[kind] = {"n_searches": len(v), "max_snr_median": round(float(np.median(snr)), 2), "max_snr_max": round(float(np.max(snr)), 2),
                             "false_positives_at_6": [int(sum(x >= S.DETECT_SNR for x in snr)), wilson(int(sum(x >= S.DETECT_SNR for x in snr)), len(v))],
                             "best_peak_within_6px_of_centre": int(sum(near)),
                             "best_peak_speed_median_px_per_day": round(float(np.median(speed)), 3)}
            per_r[str(r)] = row
        out[g] = per_r
    return {"why": "The first full run found S/N 8.96 (U1) and 7.85 (U2) in the real frames and 100 of 100 time-shuffled searches at or above 6 in both. "
                   "The best peak sits near the star at about zero velocity: a static residual of a bright, variable, extended source that stacks the same "
                   "whatever the frame order. This block is EXPLORATORY and was added after seeing that, so it is not a pre-specified test: it repeats the "
                   "no-injection searches with a disc of the given radius (reference pixels, radius 0 = none) around the cutout centre excluded for every "
                   "frame. The radii were fixed before running this block.",
            "radii_px": list(EXCL_RADII), "by_set": out}


def task_single(args):
    """One frame alone (no stacking): a static SIMULATED source, blind search over position at the same threshold."""
    key, seed = args
    s = STATE["sets"][key]
    f0 = s["frames"][0]
    rng = np.random.default_rng(seed)
    n = s["shape"][0]
    fine0 = [x[:3] for x in S.prepare([f0])]
    for _ in range(4000):
        p0 = rng.uniform(S.MARGIN + 2, n - 1 - S.MARGIN - 2, 2)
        if S.track_usable([f0], p0, (0.0, 0.0), [0.0]):
            u = S.flux_unit([f0], p0, (0.0, 0.0), [0.0])
            if u:
                break
    else:
        return key, None
    res = {}
    for k in KS:
        imgs = S.inject([f0], [f0.image], p0, (0.0, 0.0), [0.0], k * u)
        fine = [x[:3] for x in S.prepare([f0], images=imgs)]
        best = S.search(fine, [0.0], np.array([[0.0, 0.0]]), s["shape"])
        res[k] = bool(S.recovered(best, p0, (0.0, 0.0), [0.0]))
    return key, res


def aperture_ratio(eps, rng, n=60):
    """Median of (aperture flux error of compare.photometry_v2) / (matched-filter flux error) at random positions."""
    out = []
    for e in eps[:6]:
        f = S.Frame(e, e)
        _, den = S.weights(f)
        for _ in range(n // 6):
            x, y = rng.uniform(6, 22, 2)
            p = compare.photometry_v2(e.image, e.variance, e.bad, x, y)
            xi, yi = int(round(x)), int(round(y))
            if np.isfinite(p["flux_err"]) and p["flux_err"] > 0 and den[yi, xi] > 0 and not f.invalid[yi, xi]:
                out.append(p["flux_err"] * np.sqrt(den[yi, xi]))
    return float(np.median(out)), len(out)


def k_at(ks, frac, level):
    """Flux at which the recovered fraction first reaches `level` (log-linear interpolation); None if it never does."""
    for i, f in enumerate(frac):
        if f >= level:
            if i == 0:
                return ks[0]
            a, b = math.log(ks[i - 1]), math.log(ks[i])
            return round(math.exp(a + (b - a) * (level - frac[i - 1]) / (f - frac[i - 1])), 2)
    return None


# Run all injections and controls across the worker processes and collect the results.
def run(cache, quick, workers):
    eps, prov = load(cache)
    if len(eps) != 18:
        sys.exit(f"expected 18 usable RW Aur epochs in {cache}, found {len(eps)}")
    sets = make_sets(eps)
    STATE["sets"] = sets
    tracks_scale = 0.25 if quick else 1.0
    jobs_i, jobs_c = [], []
    base = SEED
    for key, s in sets.items():
        nt = max(2, int(round(s["tracks"] * tracks_scale)))
        for si, sp in enumerate(s["speeds"]):
            for t in range(nt):
                jobs_i.append((key, sp, base + 1000 * hash_key(key) + 100 * si + t))
        jobs_c.append((key, "real", base))
        for t in range(max(4, int(round(s["n_noise"] * tracks_scale)))):
            jobs_c.append((key, "noise", base + 7 * 10 ** 6 + 1000 * hash_key(key) + t))
        if len(s["dts"]) > 2:
            for t in range(max(4, int(round(N_SHUF * tracks_scale)))):
                jobs_c.append((key, "shuffled", base + 9 * 10 ** 6 + 1000 * hash_key(key) + t))
    jobs_s = [(k, base + 5 * 10 ** 6 + 100 * hash_key(k) + t) for k in ("U1", "U2") for t in range(max(4, int(round(TRACKS_U * 2 * tracks_scale))))]
    with Pool(workers) as pool:
        ri = pool.map(task_inject, jobs_i, chunksize=1)
        rc = pool.map(task_control, jobs_c, chunksize=1)
        rs = pool.map(task_single, jobs_s, chunksize=1)

    groups = {"G": [k for k in sets if k.startswith("G")], "U1": ["U1"], "U2": ["U2"]}
    out_sets = {}
    for g, keys in groups.items():
        s0 = sets[keys[0]]
        rec = {}
        for sp in s0["speeds"]:
            rows = [r for k, spd, r in ri if k in keys and spd == sp and r is not None]
            cells = {}
            for k in KS:
                n = len(rows)
                nrec = sum(r["res"][k][0] for r in rows)
                nwr = sum(r["res"][k][1] for r in rows)
                cells[str(k)] = {"n": n, "recovered": nrec, "fraction": round(nrec / n, 3) if n else None, "ci95": wilson(nrec, n), "wrong_track_detections": nwr}
            fr = [cells[str(k)]["fraction"] or 0.0 for k in KS]
            rec[str(sp)] = {"tracks": len(rows), "median_unit_flux_error": float(np.median([r["unit"] for r in rows])) if rows else None, "by_flux": cells,
                            "k50": k_at(list(KS), fr, 0.5), "k90": k_at(list(KS), fr, 0.9)}
        fp = {}
        for kind in ("real", "noise", "shuffled"):
            v = [x for k, kd, x in rc if k in keys and kd == kind]
            if not v:
                fp[kind] = None
                continue
            fp[kind] = {"n_searches": len(v), "max_snr_median": round(float(np.median(v)), 2), "max_snr_95th": round(float(np.percentile(v, 95)), 2),
                        "max_snr_max": round(float(np.max(v)), 2),
                        "false_positives": {str(t): [int(sum(x >= t for x in v)), wilson(int(sum(x >= t for x in v)), len(v))] for t in THRESHOLDS}}
        ncell = {"frames": len(s0["frames"]) if g != "G" else 2, "baseline_days": ([round(sets[k]["baseline"], 1) for k in keys] if g == "G" else round(s0["baseline"], 2)),
                 "velocity_cells": len(s0["vgrid"]) if g != "G" else [len(sets[k]["vgrid"]) for k in keys],
                 "track_length_px_at_planet_x_rates": (None if g == "G" else [round(0.6 * s0["baseline"], 1), round(1.4 * s0["baseline"], 1)]),
                 "masked_fraction_mean": round(float(np.mean([f.invalid.mean() for k in keys for f in sets[k]["frames"]])), 3),
                 "variance_inflation_lambda_median": round(float(np.median([f.lam for k in keys for f in sets[k]["frames"]])), 2)}
        single = None
        if g in ("U1", "U2"):
            rr = [r for k, r in rs if k == g and r is not None]
            fr = [sum(r[k] for r in rr) / len(rr) for k in KS]
            single = {"n_tracks": len(rr), "recovered_fraction_by_flux": {str(k): round(f, 3) for k, f in zip(KS, fr)},
                      "k50": k_at(list(KS), fr, 0.5), "k90": k_at(list(KS), fr, 0.9),
                      "note": "first frame of the set alone, a static SIMULATED source, blind search over position at the same threshold"}
        out_sets[g] = {"single_frame_reference": single, "geometry": ncell, "recovery_by_speed_px_per_day": rec, "false_positive_controls": fp,
                       "obs_ids": [[e.obs_id for e in sets[k]["epochs"]] for k in keys] if g == "G" else [e.obs_id for e in s0["epochs"]]}

    rng = np.random.default_rng(SEED)
    ratio, nr = aperture_ratio(sets["U1"]["epochs"], rng)
    shortest = min(sets[k]["baseline"] for k in groups["G"])
    result = {
        "label": "EXPERIMENTAL", "movers": "SIMULATED",
        "method": __doc__.strip().split("\n\n")[0],
        "design": {
            "target": "RW Aur (D1), 29 x 29 px cutouts", "n_usable_epochs": len(eps), "detect_snr_fixed_before_running": S.DETECT_SNR,
            "recovery_rule": f"best stacked S/N >= {S.DETECT_SNR} and start and end of the recovered track within {S.TOL_PX} px of the true track",
            "psf": f"assumed circular Gaussian sigma {S.SIGMA_PX} px, flat in wavelength (not the SPHEREx ePSF)",
            "flux_unit": "single-frame matched-filter flux error at the injection position (median over frames); the median ratio of the aperture flux error "
                         f"(compare.photometry_v2, the unit of injection_recovery_real_cutouts.json) to this unit is {ratio:.2f} (n={nr})",
            "background": f"{S.BG_BOX}-pixel median filter per frame; variance inflated by lambda >= 1 to the scatter of the filtered pixels; pixels above {S.STATIC_Z} sigma masked",
            "velocity_grid": "step = 0.5 px / baseline per axis (track end off by <= 0.25 px per axis), disc of radius vmax",
            "tracks_per_speed": {"G": f"{TRACKS_G} per accepted pair", "U1": TRACKS_U, "U2": TRACKS_U}, "flux_levels": list(KS),
            "quick_run": bool(quick), "seed": SEED,
        },
        "pair_check_gate": {
            "accepted_pairs": len(groups["G"]), "largest_mutually_accepted_group": 2,
            "pair_baselines_days": [round(sets[k]["baseline"], 1) for k in groups["G"]],
            "planet_x_rate_px_per_day": [0.6, 1.4],
            "displacement_over_shortest_accepted_baseline_px": [round(0.6 * shortest, 1), round(1.4 * shortest, 1)],
            "cutout_size_px": 29,
            "days_to_cross_cutout_at_those_rates": [round(29 / 1.4, 1), round(29 / 0.6, 1)],
            "note": "At 0.6 to 1.4 px/day a track crosses the 29 px cutout in about 21 to 48 days, far less than the 182 to 371 days between the frames of an accepted pair, so no accepted pair can test Planet-X-like rates.",
        },
        "sets": out_sets,
        "inputs": {"cutout_sha256": {oid: prov[oid]["cutout"]["sha256"] for oid in sorted({e.obs_id for s in sets.values() for e in s["epochs"]})}},
    }
    result["exploratory_added_after_the_first_full_run"] = explore(sets, workers, quick)
    return result


# Stable number for a set name, used to seed its random draws.
def hash_key(key):
    return {"U1": 90, "U2": 91}.get(key, int(key[1:]) if key[1:].isdigit() else 99)


# Draw the shift-and-stack figure.
def figure(res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ks = list(KS)
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.9))
    for a, g, sp_list, title in ((ax[0], "U1", SPEEDS_U, "U1: 11 frames, 2.6 days (not accepted by the pair check)"),
                                  (ax[1], "U2", SPEEDS_U, "U2: 5 frames, 6.1 days (not accepted)"),
                                  (ax[2], "G", SPEEDS_G, "G: accepted pairs, 182-371 days apart")):
        rec = res["sets"][g]["recovery_by_speed_px_per_day"]
        for sp in sp_list:
            c = rec[str(sp)]["by_flux"]
            y = [c[str(k)]["fraction"] for k in ks]
            a.plot(ks, y, marker="o", ms=3, label=f"{sp} px/day")
        a.set_xscale("log")
        a.set_ylim(-0.02, 1.02)
        a.set_xlabel("injected flux (single-frame matched-filter errors)")
        a.set_title(title, fontsize=8.5)
        a.grid(alpha=.3)
        a.legend(fontsize=7, title="speed", title_fontsize=7)
    ax[0].set_ylabel("fraction recovered (SIMULATED movers)")
    fig.suptitle("Shift-and-stack on real RW Aur cutouts (EXPERIMENTAL): recovery of SIMULATED movers", fontsize=10)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140)
    plt.close(fig)


# Command-line entry: run the shift-and-stack test and write the result.
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.environ.get("HIPPARCHUS_CACHE_DIR", str(ROOT / "data" / "cache")))
    ap.add_argument("--quick", action="store_true", help="a quarter of the tracks and controls; writes nothing unless --write")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--explore-only", action="store_true", help="recompute only the exploratory block of the stored evidence and write it back")
    a = ap.parse_args()
    if a.explore_only:
        eps, _ = load(Path(a.cache))
        stored = json.loads(OUT.read_text())
        stored["exploratory_added_after_the_first_full_run"] = explore(make_sets(eps), a.workers)
        OUT.write_text(json.dumps(stored, indent=1, sort_keys=False) + "\n")
        print("wrote the exploratory block to", OUT)
        return
    res = run(Path(a.cache), a.quick, a.workers)
    if a.quick and not a.write:
        print(json.dumps({g: {"k50": {sp: r["k50"] for sp, r in v["recovery_by_speed_px_per_day"].items()}, "fp": v["false_positive_controls"]}
                          for g, v in res["sets"].items()}, indent=1))
        return
    OUT.write_text(json.dumps(res, indent=1, sort_keys=False) + "\n")
    figure(res, FIG)
    print(f"wrote {OUT} and {FIG}")


if __name__ == "__main__":
    main()

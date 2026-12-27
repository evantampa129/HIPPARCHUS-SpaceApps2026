"""E1 real movers, E2 injection-recovery, E3 false tracks, for hipparchus.skymovers v0.1. See PLAN.md (written first)."""
import json, sys, warnings, dataclasses
from pathlib import Path
import numpy as np
from hipparchus import cutouts, pipeline, skyview, fov as fovmod, archive
import skymovers
warnings.filterwarnings("ignore")
HERE = Path(__file__).parent
FILMS = HERE.resolve().parents[2] / "frontend/public/sky"
PX = skyview.GRID_PIXEL_ARCSEC
METHOD = sys.argv[1] if len(sys.argv) > 1 else "0.1"
# catalogue position (deg) at a catalogue epoch: Barnard Gaia DR3 (2016.0); WISE 0855 the challenge page's WISE position (2010.4); eps Ind B: eps Ind A Gaia motion, no independent position
POS = {"barnard": (269.44850252543836, 4.739420051112412, 2016.0), "wise0855": (133.795129, -7.245147, 2010.4)}


def truth_path(name, film, t):
    """(east, north) arcsec from the film centre where the catalogue puts the source at year t; None if there is no independent position."""
    if name not in POS:
        return None
    ra, dec, t0 = POS[name]
    pme, pmn = TRUTH[name]
    return np.array([(ra - film["ra"]) * np.cos(np.radians(film["dec"])) * 3600 + pme * (t - t0), (dec - film["dec"]) * 3600 + pmn * (t - t0)])
TRUTH = {"barnard": (-0.80, 10.36), "eps_indi_b": (3.98, -2.47), "wise0855": (-8.12, 0.67)}
year = lambda m: 2000.0 + (m - 51544.5) / 365.25


def visit_frames(eps, film):
    grid, n = skyview.sky_grid(film["ra"], film["dec"], film["fov_arcmin"])
    yy, xx = np.mgrid[0:n, 0:n]
    ra, dec = grid.all_pix2world(xx, yy, 0)
    groups = skyview.group_epochs(eps, "visit")
    return groups, [skyview.combine_frame([skyview.to_grid(e, ra, dec) for e in g]) for g in groups], [float(np.mean([e.mjd for e in g])) for g in groups]


def inject(eps, film, sources, snr_of):
    """Add point sources to each exposure's image, at their sky position of that date. amp = snr * noise / sqrt(n in visit) * gain of a 3x3 matched filter."""
    groups = skyview.group_epochs(eps, "visit")
    nv = {e.obs_id: len(g) for g in groups for e in g}
    out = []
    for e in eps:
        img = e.image.copy()
        noise = float(np.sqrt(np.nanmedian(e.variance)))
        yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
        sig = max(e.psf_fwhm_arcsec / 6.15 / 2.355, 0.6)
        for s, snr in zip(sources, snr_of):
            dt = year(e.mjd) - 2026.0
            east, north = s[0] + s[2] * dt, s[1] + s[3] * dt
            ra = film["ra"] + east / 3600 / np.cos(np.radians(film["dec"]))
            x, y = (float(v) for v in e.wcs.world_to_pixel_values(ra, film["dec"] + north / 3600))
            # matched-filter S/N of a Gaussian of amplitude A in white noise is A * sig * sqrt(pi) / noise
            amp = snr * noise / (sig * np.sqrt(np.pi)) / np.sqrt(nv[e.obs_id])
            img += amp * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2))
        out.append(dataclasses.replace(e, image=img))
    return out


def recovered(tracks, src):
    for t in tracks:
        dt = t["year"] - 2026.0
        want = np.array([src[0] + src[2] * dt, src[1] + src[3] * dt])
        if np.hypot(*(np.array(t["position_arcsec"]) - want)) <= 5 and np.hypot(*(np.array(t["velocity_arcsec_yr"]) - np.array(src[2:]))) <= 2.5:
            return t
    return None


def main():
    rng = np.random.default_rng(20261227 if METHOD == "0.1" else 20261228)
    films = {}
    for p in sorted(FILMS.glob("*.json")):
        if p.stem == "index":
            continue
        film = json.loads(p.read_text())
        size = fovmod.parse_fov(str(film["fov_arcmin"])).size_deg
        films[p.stem] = (film, pipeline.load_epochs(film["ra"], film["dec"], film["detector"], 60, size=size)["epochs"])
    out = {"version": METHOD, "E1": {}, "E2": [], "E3": []}
    base_tracks = {}
    for name, (film, eps) in films.items():
        _, frames, mjds = visit_frames(eps, film)
        tracks = skymovers.find(frames, mjds, PX, METHOD)
        base_tracks[name] = tracks
        entry = {"n_visits": len(frames), "tracks": [{k: t[k] for k in ("n_visits", "speed_arcsec_yr", "velocity_arcsec_yr", "position_arcsec", "year", "rms_arcsec", "median_snr")} for t in tracks]}
        if name in TRUTH:
            pme, pmn = TRUTH[name]
            def ok(t):
                if np.hypot(t["velocity_arcsec_yr"][0] - pme, t["velocity_arcsec_yr"][1] - pmn) > 2.5:
                    return False
                want = truth_path(name, film, t["year"])
                t["offset_from_catalogue_arcsec"] = None if want is None else round(float(np.hypot(*(np.array(t["position_arcsec"]) - want))), 2)
                return want is None or t["offset_from_catalogue_arcsec"] <= 5
            entry["found"] = any([ok(t) for t in tracks])
            entry["offsets"] = [t.get("offset_from_catalogue_arcsec") for t in tracks]
        out["E1"][name] = entry
        print("E1", name, entry.get("found", ""), entry.get("offsets", ""), len(tracks), [(t["speed_arcsec_yr"], t["position_arcsec"]) for t in tracks], flush=True)
    # E2
    for name, (film, eps) in films.items():
        for trial in range(12):
            sources, snrs = [], []
            for _ in range(4):
                e, n = rng.uniform(-120, 120, 2)
                speed, th = rng.uniform(4, 15), rng.uniform(0, 2 * np.pi)
                sources.append((float(e), float(n), float(speed * np.sin(th)), float(speed * np.cos(th))))
                snrs.append(float(rng.choice([5, 10, 20, 50])))
            _, frames, mjds = visit_frames(inject(eps, film, sources, snrs), film)
            tracks = skymovers.find(frames, mjds, PX, METHOD)
            span = year(max(mjds)) - year(min(mjds))
            for s, snr in zip(sources, snrs):
                sp = float(np.hypot(s[2], s[3]))
                out["E2"].append({"field": name, "n_visits": len(frames), "snr": snr, "speed": round(sp, 2), "span": round(span, 2),
                                  "detectable_displacement": bool(sp * span >= 6.0), "recovered": recovered(tracks, s) is not None})
        print("E2", name, "done", flush=True)
    # E3: visit times shuffled (static sky in the wrong order), plus the unshuffled fields without a catalogued mover
    for name, (film, eps) in films.items():
        _, frames, mjds = visit_frames(eps, film)
        for trial in range(20):
            perm = rng.permutation(len(frames))
            if np.all(perm == np.arange(len(frames))):
                continue
            tr = skymovers.find([frames[i] for i in perm], mjds, PX, METHOD)
            out["E3"].append({"field": name, "kind": "shuffled", "tracks": len(tracks_unmatched(tr, name, film))})
        if name not in TRUTH:
            out["E3"].append({"field": name, "kind": "no catalogued mover", "tracks": len(base_tracks[name])})
    (HERE / f"results_{METHOD}.json").write_text(json.dumps(out, indent=1))
    e2 = out["E2"]
    for snr in (5, 10, 20, 50):
        s = [r for r in e2 if r["snr"] == snr and r["detectable_displacement"]]
        print("E2 snr", snr, "recovered", sum(r["recovered"] for r in s), "of", len(s))
    print("E2 injected but too slow for the span:", sum(not r["detectable_displacement"] for r in e2), "of", len(e2))
    for k in ("shuffled", "no catalogued mover"):
        v = [r["tracks"] for r in out["E3"] if r["kind"] == k]
        print("E3", k, "mean tracks per field", round(float(np.mean(v)), 3), "n", len(v))


def tracks_unmatched(tr, name, film):
    return tr


if __name__ == "__main__":
    main()

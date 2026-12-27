"""Secondary check (no pass mark): v1 and v2 on real known asteroids, scored against JPL Horizons. Also asks JPL sb_ident
about v2 tracks on the uninjected validation sequences (description only)."""
import json, math, sys, warnings
from pathlib import Path
import numpy as np
from hipparchus import motion as M, mover_search as MS, mover_stack as V2, quality
warnings.simplefilter("ignore")
HERE = Path(__file__).resolve().parent

def score(tracks, frames, truth):
    best = None
    vis = M.visits([f.mjd for f in frames])
    for t in tracks:
        seps, good = [], set()
        for k, f in enumerate(frames):
            p = t["frames"].get(f.obs_id)
            if not p or not p["detected"]:
                continue
            x, y = (float(q) for q in f.wcs.celestial.world_to_pixel_values(*truth[f.obs_id]))
            s = math.hypot(p["x"] - x, p["y"] - y) * M.pixel_scale_arcsec(f.wcs)
            seps.append(s)
            if s <= 12:
                good.add(int(vis[k]))
        if seps:
            r = {"track": t["id"], "median_sep_arcsec": round(float(np.median(seps)), 2), "visits_within_12": len(good),
                 "recovered": bool(np.median(seps) <= 12 and len(good) >= 3), "speed": t["speed_arcsec_per_hour"]}
            if best is None or (r["recovered"], -r["median_sep_arcsec"]) > (best["recovered"], -best["median_sep_arcsec"]):
                best = r
    return {"n_tracks": len(tracks), "best": best, "recovered": bool(best and best["recovered"])}

def main():
    out = {"asteroids": []}
    for s in json.loads((HERE / "asteroid_manifest.json").read_text()):
        paths = [(HERE / "cache_asteroid" / f["file"], f) for f in s["files"]]
        truth = {f["obs_id"]: f["horizons"] for _, f in paths}
        fr = sorted((V2.load(str(p), f["obs_id"]) for p, f in paths), key=lambda f: f.mjd)
        ep = [quality.load(str(p), f["obs_id"], s["ra"], s["dec"]) for p, f in paths]
        row = {"number": s["number"], "day": s["day"], "detector": s["detector"], "frames": len(fr), "v1_usable": sum(e.usable for e in ep),
               "visits": int(len(np.unique(M.visits([f.mjd for f in fr]))))}
        row["v1"] = score(MS.search(ep)["tracks"], fr, truth)
        row["v2"] = score(V2.search(fr)["tracks"], fr, truth)
        out["asteroids"].append(row)
        print(row, flush=True)
    if len(sys.argv) > 1:          # validation output of evaluate.py
        d = json.loads(Path(sys.argv[1]).read_text())
        out["baseline_tracks"] = []
        for q in d["sequences"]:
            for t in q["baseline"]["v2"]:
                ans = MS.sb_ident(t["mjd_ref"], t["ra"], t["dec"])
                near = []
                for o in ans["objects"]:
                    kr = next((k for k in o if k.startswith("Astrometric RA")), None)
                    kd = next((k for k in o if k.startswith("Astrometric Dec")), None)
                    if kr and kd:
                        from astropy.coordinates import SkyCoord
                        import astropy.units as u
                        c = SkyCoord(o[kr], o[kd], unit=(u.hourangle, u.deg))
                        sep = float(c.separation(SkyCoord(t["ra"] * u.deg, t["dec"] * u.deg)).arcsec)
                        near.append((round(sep, 1), o.get("Object name")))
                row = {"sequence": q["name"], "snr": t["snr"], "speed": t["speed_arcsec_per_hour"], "answered": ans["ok"], "nearest": min(near) if near else None}
                out["baseline_tracks"].append(row)
                print(row, flush=True)
    (HERE / "asteroid_results.json").write_text(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()

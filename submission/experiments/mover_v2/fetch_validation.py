"""Apply SAMPLE_RULE.md: list, choose and download. Runs no detection or search."""
import hashlib, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from astropy.coordinates import SkyCoord
import astropy.units as u
from hipparchus import archive, cutouts, motion as M

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"
MAX_CUTOUTS, SIZE = 400, 0.05

def main():
    seqs, total = [], 0
    log = []
    for lon in range(15, 360, 30):
        c = SkyCoord(lon * u.deg, 0 * u.deg, frame="barycentricmeanecliptic").icrs
        ra, dec = round(float(c.ra.deg), 5), round(float(c.dec.deg), 5)
        ans = archive.query(ra, dec, manifest_dir=HERE / "listings")
        obs = ans["observations"]
        cand = []
        for det in sorted({o["detector"] for o in obs}):
            rows = sorted((o for o in obs if o["detector"] == det), key=lambda o: o["mjd_start"])
            groups = [[rows[0]]]
            for o in rows[1:]:
                if o["mjd_start"] - groups[-1][-1]["mjd_start"] > 2.0:
                    groups.append([])
                groups[-1].append(o)
            for g in groups:
                g = g[:20]
                nv = len(np.unique(M.visits([o["mjd_start"] for o in g])))
                if nv >= 3 and len(g) >= 5:
                    cand.append((-nv, g[0]["mjd_start"], det, g))
        cand.sort(key=lambda r: r[:3])
        log.append({"lon": lon, "ra": ra, "dec": dec, "status": ans["archive_status"], "exposures": len(obs), "qualifying": len(cand), "errors": ans.get("errors")})
        for nv, t0, det, g in cand[:2]:
            if total + len(g) > MAX_CUTOUTS:
                continue
            total += len(g)
            seqs.append({"name": f"L{lon:03d}_{det.split('-')[-1]}_{t0:.1f}", "lon": lon, "ra": ra, "dec": dec, "detector": det, "obs": g})
        print(log[-1], flush=True)

    def get(job):
        s, o = job
        try:
            r = cutouts.fetch(o["access_url"], s["ra"], s["dec"], SIZE, cache_dir=CACHE, offline=False)
            return {"file": Path(r["path"]).name, "obs_id": o["obs_id"], "sha256": r["sha256"], "url": r["url"]}
        except Exception as e:
            return {"error": f"{type(e).__name__}: {e}", "obs_id": o["obs_id"]}

    failed, kept = [], []
    for s in seqs:
        with ThreadPoolExecutor(3) as ex:
            res = list(ex.map(get, [(s, o) for o in s["obs"]]))
        failed += [r for r in res if "error" in r]
        files = [r for r in res if "error" not in r]
        mjd = {o["obs_id"]: o["mjd_start"] for o in s.pop("obs")}
        if len(files) >= 5 and len(np.unique(M.visits([mjd[f["obs_id"]] for f in files]))) >= 3:
            kept.append({**s, "files": files})
        print(s["name"], len(files), "files", flush=True)
    size = sum(p.stat().st_size for p in CACHE.glob("*.fits"))
    (HERE / "validation_manifest.json").write_text(json.dumps({"positions": log, "sequences": kept, "failed": failed, "bytes": size}, indent=1))
    print("sequences", len(kept), "frames", sum(len(s["files"]) for s in kept), "bytes", size, "failed", len(failed))

if __name__ == "__main__":
    main()

"""Known-asteroid test of mover_stack 2.0: the locked plan ../KNOWN_ASTEROID_TEST_PLAN.md with ADDENDUM.md. Run once.

    cd backend && PYTHONPATH=$PWD python ../submission/experiments/mover_v2/known_asteroids/run.py select|empty|fetch|freeze|search|score
"""
import dataclasses, hashlib, json, math, os, sys, time, warnings
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import httpx
import numpy as np
import astropy.units as u
from astropy.coordinates import SkyCoord
from astropy.io import fits

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parent))
from asteroid_check import score
from hipparchus import archive, cutouts, known_objects as KO, motion as M, mover_search as MS, mover_stack as V2, quality

warnings.simplefilter("ignore")
WORK = ROOT / "data" / "cache" / "known_asteroids"
BLOCKS, PER_BLOCK, TRIES = [1000, 10000, 50000, 100000], 25, 200
EXCLUDED = set(range(500, 519))          # already searched; Kleopatra 216, Tamriko 2052 and Agnes 847 are outside every block
DAYS = [60888.5 + 10 * i for i in range(12)]          # MJD of 2025-08-01 12:00 UT and every 10 days
SIZE, MAX_BYTES, PERMS, N_EMPTY = 0.2, 9.5e9, 50, 15


def save(name, obj):
    (HERE / name).write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def retry(fn, tries=5):
    for k in range(tries):
        try:
            return fn()
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(5 * (k + 1))


def horizons(number, mjds):
    def ask():
        r = httpx.get(KO.HORIZONS_URL, headers=KO.HEADERS, timeout=120, params={
            "format": "json", "COMMAND": f"'{number};'", "EPHEM_TYPE": "OBSERVER", "CENTER": f"'500@{KO.SPHEREX_ID}'",
            "TLIST": " ".join(f"{m:.8f}" for m in mjds), "TLIST_TYPE": "MJD", "TIME_TYPE": "UT", "QUANTITIES": "'1,9,23'",
            "ANG_FORMAT": "DEG", "CSV_FORMAT": "YES", "EXTRA_PREC": "YES", "OBJ_DATA": "NO"})
        r.raise_for_status()
        lines = r.json()["result"].split("$$SOE")[1].split("$$EOE")[0].strip().splitlines()
        if len(lines) != len(mjds):
            raise ValueError("row count")
        rows = []
        for line in lines:
            c = [x.strip() for x in line.split(",")]
            # date, sun flag, moon flag, RA, Dec, APmag, S-brt, S-O-T, /r
            rows.append({"ra": float(c[3]), "dec": float(c[4]), "v": float(c[5]) if c[5].replace(".", "").isdigit() else None, "elong": float(c[7])})
        return rows
    return retry(ask)


def listing(ra, dec):
    def ask():
        a = archive.query(ra, dec, manifest_dir=WORK / "listings")
        if a["archive_status"] != "live":
            raise RuntimeError("listing not complete")
        return a["observations"]
    return retry(ask)


def groups(obs, day):
    """Per detector, the earliest 20 exposures within 0.75 day of `day` that span at least 3 visits and 5 frames."""
    for det in sorted({o["detector"] for o in obs}):
        rows = sorted((o for o in obs if o["detector"] == det and abs(o["mjd_mid"] - day) <= 0.75), key=lambda o: o["mjd_mid"])[:20]
        if len(rows) >= 5 and len(np.unique(M.visits([o["mjd_mid"] for o in rows]))) >= 3:
            yield det, rows


def qualify(number):
    """Geometry only: no image is opened."""
    try:
        eph = horizons(number, DAYS)
        for day, e in zip(DAYS, eph):
            if not 60 <= e["elong"] <= 120:
                continue
            obs = listing(round(e["ra"], 5), round(e["dec"], 5))
            for det, rows in groups(obs, day):
                pos = horizons(number, [o["mjd_mid"] for o in rows])
                if all(abs((p["ra"] - e["ra"] + 180) % 360 - 180) * math.cos(math.radians(e["dec"])) <= 0.08 and abs(p["dec"] - e["dec"]) <= 0.08 for p in pos):
                    v = [p["v"] for p in pos if p["v"] is not None]
                    return {"number": number, "status": "target", "day": day, "ra": round(e["ra"], 5), "dec": round(e["dec"], 5), "detector": det,
                            "v": round(float(np.median(v)), 2) if v else None,
                            "obs": [{"obs_id": o["obs_id"], "url": o["access_url"], "mjd": o["mjd_mid"]} for o in rows]}
        return {"number": number, "status": "no"}
    except Exception as ex:
        return {"number": number, "status": "unresolved", "error": type(ex).__name__}


def select():
    out = {"targets": [], "tried": []}
    with ThreadPoolExecutor(4) as pool:
        for block in BLOCKS:
            got, n = [], block
            numbers = [x for x in range(block, block + TRIES) if x not in EXCLUDED]
            for i in range(0, len(numbers), 4):
                for r in pool.map(qualify, numbers[i:i + 4]):
                    if len(got) < PER_BLOCK:
                        out["tried"].append({"number": r["number"], "status": r["status"], **({"error": r["error"]} if "error" in r else {})})
                        if r["status"] == "target":
                            got.append({**r, "block": block})
                print(block, "tried", i + 4, "targets", len(got), flush=True)
                if len(got) >= PER_BLOCK:
                    break
            out["targets"] += got
            save("selection.json", out)


def fetch_order(targets):
    by = [[t for t in targets if t["block"] == b] for b in BLOCKS]
    return [b[i] for i in range(PER_BLOCK) for b in by if i < len(b)]


def sb(ra, dec, mjd, half, vlim):
    """Known small bodies in a box, observer SPHEREx."""
    def ask():
        jd = mjd + 2400000.5
        with httpx.Client(timeout=KO.TIMEOUT_S, headers=KO.HEADERS) as c:
            r = c.get(KO.IDENTIFY_URL, params={"obs-time": f"{jd:.6f}", "xobs": KO._spacecraft(c, jd), "fov-ra-center": KO.sexagesimal(ra, True),
                "fov-dec-center": KO.sexagesimal(dec, False), "fov-ra-hwidth": f"{half / max(math.cos(math.radians(dec)), 0.01):.4f}",
                "fov-dec-hwidth": f"{half:.4f}", "two-pass": "true", "mag-required": "false", "vmag-lim": str(vlim)})
            r.raise_for_status()
            return KO.parse(r.json())
    return retry(ask)


def empty():
    out = {"fields": [], "tried": []}
    for t in fetch_order(load("selection.json")["targets"]):
        if len(out["fields"]) >= N_EMPTY:
            break
        c = SkyCoord(t["ra"] * u.deg, t["dec"] * u.deg).barycentricmeanecliptic
        p = SkyCoord((c.lon.deg + 1.0) * u.deg, c.lat, frame="barycentricmeanecliptic").icrs
        ra, dec = round(float(p.ra.deg), 5), round(float(p.dec.deg), 5)
        status = "not covered"
        try:
            for det, rows in groups(listing(ra, dec), t["day"]):
                n = sum(len(sb(ra, dec, rows[k]["mjd_mid"], SIZE / 2, 19)) for k in (0, -1))
                status = "objects" if n else "empty"
                if not n:
                    out["fields"].append({"name": f"empty_{t['number']}", "ra": ra, "dec": dec, "day": t["day"], "detector": det,
                                          "obs": [{"obs_id": o["obs_id"], "url": o["access_url"], "mjd": o["mjd_mid"]} for o in rows]})
                break
        except Exception as ex:
            status = f"unresolved ({type(ex).__name__})"
        out["tried"].append({"from_target": t["number"], "status": status})
        print(t["number"], status, len(out["fields"]), flush=True)
        save("empty.json", out)


def units():
    sel, emp = load("selection.json"), load("empty.json")
    return [("empty", f["name"], f) for f in emp["fields"]] + [("target", t["number"], t) for t in fetch_order(sel["targets"])]


def fetch():
    cache, total, out = WORK / "cutouts", 0, []
    for kind, name, unit in units():
        if total + 20 * 6e6 > MAX_BYTES:          # room for one more unit at the largest size seen for a cutout
            out.append({"kind": kind, "name": name, "files": [], "note": "not fetched: byte limit"})
            continue

        def get(o):
            try:
                r = cutouts.fetch(o["url"], unit["ra"], unit["dec"], SIZE, cache_dir=cache, offline=False)
                return {"obs_id": o["obs_id"], "file": Path(r["path"]).name, "sha256": r["sha256"], "url": r["url"], "bytes": Path(r["path"]).stat().st_size}
            except Exception as ex:
                return {"obs_id": o["obs_id"], "error": type(ex).__name__}

        with ThreadPoolExecutor(4) as pool:
            res = list(pool.map(get, unit["obs"]))
        files = [r for r in res if "file" in r]
        for r in files:
            with fits.open(cache / r["file"]) as h:
                r["mjd_avg"] = float(h["IMAGE"].header["MJD-AVG"])
        if kind == "target" and files:
            try:
                for r, p in zip(files, horizons(name, [r["mjd_avg"] for r in files])):
                    r["horizons"] = [p["ra"], p["dec"]]
            except Exception as ex:
                files, res = [], res + [{"error": type(ex).__name__}]
        total += sum(r["bytes"] for r in files)
        out.append({"kind": kind, "name": name, "files": files, "errors": [r for r in res if "error" in r]})
        save("manifest.json", {"units": out, "bytes": total})
        free = os.statvfs(ROOT).f_bavail * os.statvfs(ROOT).f_frsize
        print(kind, name, len(files), "files", round(total / 1e9, 2), "GB; free", round(free / 1e9, 1), flush=True)
        if free < 10e9:
            raise SystemExit("stopped: less than 10 GB free")


CODE = ["backend/hipparchus/mover_stack.py", "backend/hipparchus/mover_search.py", "backend/hipparchus/motion.py", "backend/hipparchus/quality.py",
        "submission/experiments/mover_v2/asteroid_check.py", "submission/experiments/mover_v2/known_asteroids/run.py",
        "submission/experiments/mover_v2/known_asteroids/ADDENDUM.md", "submission/experiments/mover_v2/known_asteroids/selection.json",
        "submission/experiments/mover_v2/known_asteroids/empty.json", "submission/experiments/mover_v2/known_asteroids/manifest.json"]


def freeze():
    (HERE / "FROZEN.sha256").write_text("".join(f"{hashlib.sha256((ROOT / f).read_bytes()).hexdigest()}  {f}\n" for f in CODE))


def usable(u_):
    return len(u_["files"]) >= 5 and len(np.unique(M.visits([f["mjd_avg"] for f in u_["files"]]))) >= 3


def one(u_):
    kind, name, files = u_["kind"], u_["name"], u_["files"]
    unit = {str(n): d for _, n, d in units()}[str(name)]
    paths = [(WORK / "cutouts" / f["file"], f) for f in files]
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"] for p, f in paths)
    fr = sorted((V2.load(str(p), f["obs_id"]) for p, f in paths), key=lambda f: f.mjd)
    t0 = time.time()
    found = V2.search(fr)
    row = {"kind": kind, "name": name, "frames": len(fr), "visits": int(len(np.unique(M.visits([f.mjd for f in fr])))), "seconds_v2": round(time.time() - t0, 1),
           "tracks_v2": [{k: t[k] for k in ("id", "snr", "speed_arcsec_per_hour", "ra", "dec", "mjd_ref", "n_visits")} for t in found["tracks"]]}
    if kind == "target":
        truth = {f["obs_id"]: f["horizons"] for f in files}
        ep = sorted((quality.load(str(p), f["obs_id"], unit["ra"], unit["dec"]) for p, f in paths), key=lambda e: e.mjd)
        row["v_mag"], row["block"] = unit["v"], unit["block"]
        v1 = MS.search(ep)["tracks"]
        row["v1"], row["v2"] = score(v1, fr, truth), score(found["tracks"], fr, truth)
        rng = np.random.default_rng([20261228, name])
        mjd = np.array([f.mjd for f in fr])
        row["perm_runs"] = PERMS
        row["perm_with_track"] = sum(bool(V2.search([dataclasses.replace(f, mjd=float(x)) for f, x in zip(fr, rng.permutation(mjd))])["tracks"]) for _ in range(PERMS))
    return row


def search():
    for line in (HERE / "FROZEN.sha256").read_text().splitlines():
        h, f = line.split("  ")
        assert hashlib.sha256((ROOT / f).read_bytes()).hexdigest() == h, f"changed after the freeze: {f}"
    ck = HERE / "checkpoint.jsonl"
    done = {str(json.loads(x)["name"]) for x in ck.read_text().splitlines()} if ck.exists() else set()
    todo = [x for x in load("manifest.json")["units"] if usable(x) and str(x["name"]) not in done]
    with Pool(3) as pool, ck.open("a") as out:
        for row in pool.imap_unordered(one, todo):
            out.write(json.dumps(row) + "\n"); out.flush()
            print(row["kind"], row["name"], row["seconds_v2"], "s", len(row["tracks_v2"]), "tracks", row.get("perm_with_track"), flush=True)


def wilson(k, n):
    if not n:
        return None
    z, p = 1.96, k / n
    d = 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, mid - half), 3), round(min(1.0, mid + half), 3)]


def mark(k, n, limit, at_least, min_n):
    r = {"k": k, "n": n, "value": round(k / n, 3) if n else None, "limit": limit, "ci95": wilson(k, n), "measurable": n >= min_n}
    r["met"] = (r["value"] >= limit if at_least else r["value"] <= limit) if r["measurable"] else None
    return r


def score_all():
    rows = [json.loads(x) for x in (HERE / "checkpoint.jsonl").read_text().splitlines()]
    t = sorted((r for r in rows if r["kind"] == "target"), key=lambda r: r["name"])
    e = [r for r in rows if r["kind"] == "empty"]
    unmatched = []
    for r in t:
        r["unknown_tracks"] = []
        for tr in r["tracks_v2"]:
            if r["v2"]["recovered"] and tr["id"] == r["v2"]["best"]["track"]:
                continue
            try:
                near = [o for o in sb(tr["ra"], tr["dec"], tr["mjd_ref"], 0.03, 23)
                        if math.hypot(*M.to_plane([o["ra"]], [o["dec"]], tr["ra"], tr["dec"])) <= 30]
            except Exception:
                near = []
            if not near:
                r["unknown_tracks"].append(tr["id"])
        if r["unknown_tracks"]:
            unmatched.append(r["name"])
    r1 = [r for r in t if r["v_mag"] is not None and r["v_mag"] <= 16.0]
    r2 = [r for r in t if r["v_mag"] is not None and 16.0 < r["v_mag"] <= 17.5]
    faint = [r for r in t if r["v_mag"] is None or r["v_mag"] > 17.5]
    marks = {"R1": mark(sum(r["v2"]["recovered"] for r in r1), len(r1), 0.80, True, 20),
             "R2": mark(sum(r["v2"]["recovered"] for r in r2), len(r2), 0.50, True, 20),
             "F1": mark(sum(r["perm_with_track"] for r in t), sum(r["perm_runs"] for r in t), 0.05, False, 1000),
             "F3": mark(len(unmatched), len(t), 0.10, False, 20),
             "E1": mark(sum(bool(r["tracks_v2"]) for r in e), len(e), 0.10, False, 10)}
    v1n, v2n = sum(r["v1"]["recovered"] for r in t), sum(r["v2"]["recovered"] for r in t)
    marks["against_v1"] = {"v1": v1n, "v2": v2n, "n": len(t), "measurable": len(t) >= 20, "met": (v2n >= v1n) if len(t) >= 20 else None}
    if any(m["met"] is False for m in marks.values()):
        verdict = "FAIL"
    elif all(marks[k]["measurable"] for k in ("R1", "F1", "F3", "against_v1", "E1")):
        verdict = "PASS"
    else:
        verdict = "INCONCLUSIVE"
    save("results.json", {"verdict": verdict, "marks": marks, "faint": {"recovered_v2": sum(r["v2"]["recovered"] for r in faint), "n": len(faint)},
                          "targets": t, "empty_fields": e})
    print(verdict, json.dumps(marks, indent=1))


if __name__ == "__main__":
    {"select": select, "empty": empty, "fetch": fetch, "freeze": freeze, "search": search, "score": score_all}[sys.argv[1]]()

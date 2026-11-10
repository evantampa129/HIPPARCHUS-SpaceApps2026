"""Download the cutouts of the 24 control stars and record their SHA-256. Download only: no file is opened as an image and no flux is read.

    python backend/scripts/fetch_control_cutouts.py [--cap-bytes N]

Rule (docs/PREREGISTRATION_CONTROL_FLOOR.md): one detector per star (most exposures, ties to the lowest name), at most 30 epochs chosen by hipparchus.epoch_select,
0.10 degree cutouts. Files go to data/cache/control_floor/cutouts (not committed). The log with each file's SHA-256 and the running total is written to local/control_download_log.json.
A star whose next epoch would pass the cap is not started; the run stops there.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import run_benchmark as rb  # noqa: E402
from hipparchus import cutouts, epoch_select  # noqa: E402

CACHE = ROOT / "data" / "cache" / "control_floor"
LOG = ROOT / "local" / "control_download_log.json"
TARGETS = ROOT / "submission" / "control_stars" / "targets.json"
SIZE_DEG, EPOCH_CAP, MIN_EXPOSURES = 0.10, 30, 20


def main(cap: int) -> None:
    stars = json.loads(TARGETS.read_text())["stars"]
    log = json.loads(LOG.read_text()) if LOG.exists() else {"cap_bytes": cap, "stars": {}}
    budget, total = rb.Budget(6 * 3600), sum(s.get("bytes", 0) for s in log["stars"].values())
    for st in stars:
        sid = str(st["gaia_source_id"])
        if sid in log["stars"] and log["stars"][sid].get("status") in ("done", "dropped"):
            continue
        if total >= cap:
            print("cap reached, stopping", flush=True)
            break
        q = rb.sia_query(st["ra"], st["dec"], budget, True, cache=CACHE)
        per: dict[str, int] = {}
        for o in q["observations"]:
            per[o["detector"]] = per.get(o["detector"], 0) + 1
        det = sorted(per, key=lambda d: (-per[d], d))[0] if per else None
        if not det or per[det] < MIN_EXPOSURES:
            log["stars"][sid] = {"status": "dropped", "reason": f"fewer than {MIN_EXPOSURES} exposures on one detector", "per_detector": per, "bytes": 0}
        else:
            obs = [o for o in q["observations"] if o["detector"] == det]
            obs = epoch_select.select(obs, EPOCH_CAP) if len(obs) > EPOCH_CAP else obs
            files, nbytes = [], 0
            for o in obs:
                try:
                    c = cutouts.fetch(o["access_url"], st["ra"], st["dec"], SIZE_DEG, cache_dir=CACHE / "cutouts", offline=False)
                    p = Path(c["path"])
                    files.append({"file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size})
                    nbytes += p.stat().st_size
                except Exception as e:  # noqa: BLE001  (a failed download is recorded, not retried with other settings)
                    files.append({"obs_id": o["obs_id"], "error": f"{type(e).__name__}: {str(e)[:120]}"})
                if total + nbytes >= cap:
                    break
            log["stars"][sid] = {"status": "done", "detector": det, "n_listed": per[det], "n_requested": len(obs), "files": files, "bytes": nbytes}
        total = sum(s.get("bytes", 0) for s in log["stars"].values())
        log["total_bytes"] = total
        LOG.parent.mkdir(exist_ok=True)
        LOG.write_text(json.dumps(log, indent=1))
        print(sid, log["stars"][sid]["status"], f"{total / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[sys.argv.index("--cap-bytes") + 1]) if "--cap-bytes" in sys.argv else 4_900_000_000)

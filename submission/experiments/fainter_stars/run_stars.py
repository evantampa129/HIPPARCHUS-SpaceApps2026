"""Download SPHEREx cutouts of the stars kept by select_stars.py and run the UNCHANGED pipeline on each, in the fixed order.

Cap: 1.5 GB of new files in total (stops early, with a safety margin for 6 parallel downloads of at most 20 MiB each).
Logs every new file (url, bytes, sha256) to downloads.tsv and writes one result file per star under local/fainter_stars/ (git-ignored).
Run from backend/:  .venv/bin/python ../submission/experiments/fainter_stars/run_stars.py
"""
import json
import threading
from pathlib import Path

from hipparchus import cutouts
from hipparchus.api import _public
from hipparchus.pipeline import analyze

HERE = Path(__file__).parent
OUT = Path(__file__).resolve().parents[3] / "local" / "fainter_stars"
CAP = 1_500_000_000
MARGIN = 6 * cutouts.MAX_BYTES
lock = threading.Lock()
state = {"bytes": 0, "stopped": False}
LOG = HERE / "downloads.tsv"


def capped_fetch(url, ra, dec, size=cutouts.DEFAULT_SIZE_DEG, **kw):
    with lock:
        if state["bytes"] + MARGIN > CAP:
            state["stopped"] = True
            raise RuntimeError("download cap reached: not downloaded")
    c = cutouts.fetch(url, ra, dec, size, **kw)
    if not c["cached"]:
        n = Path(c["path"]).stat().st_size
        with lock:
            state["bytes"] += n
            with LOG.open("a") as f:
                f.write(f"{c['url']}\t{n}\t{c['sha256']}\n")
    return c


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not LOG.exists():
        LOG.write_text("url\tbytes\tsha256\n")
    sel = json.loads((HERE / "selection.json").read_text())["results"]
    for r in [x for x in sel if x["kept"]]:
        dest = OUT / (r["name"].replace(" ", "_") + ".json")
        if dest.exists():
            continue
        print(r["name"], r["detector"], "new bytes so far", state["bytes"], flush=True)
        res = analyze(r["ra"], r["dec"], r["detector"], fetch_cutout=capped_fetch)
        dest.write_text(json.dumps({"star": r, "capped": state["stopped"], "result": _public(res)}, default=str))
        print("  done", r["name"], "valid pairs:", len(res.get("comparisons", [])), "failed:", len(res.get("failed_downloads", [])), flush=True)
    print("TOTAL new bytes", state["bytes"], "cap hit:", state["stopped"])


if __name__ == "__main__":
    main()

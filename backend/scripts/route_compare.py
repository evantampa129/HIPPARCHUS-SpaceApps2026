"""Phase 2 of docs/EXPERIMENTS_DATA.md: the same 5 cutouts through the IRSA cutout service and through byte-range reads of the AWS open-data bucket."""
from __future__ import annotations
import hashlib, io, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
import httpx, numpy as np
from astropy.io import fits
sys.path.insert(0, str(Path(__file__).parent))
import run_benchmark as rb
from hipparchus import archive

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "experiments" / "route_comparison.json"
S3 = "https://nasa-irsa-spherex.s3.amazonaws.com/"
IBE = "https://irsa.ipac.caltech.edu/ibe/data/spherex/"
SIZE = 0.10
FIELD = 0  # calibration field 0 (RA 90, Dec +10), first five exposures of its detector
IMAGES = ("IMAGE", "FLAGS", "VARIANCE", "ZODI")


# Running totals of bytes and requests used by one way of reading the data.
class Counter:
    def __init__(self): self.bytes = 0; self.requests = 0


# Read a byte range of one stored file and add it to the counter.
def rng(c: httpx.Client, key: str, a: int, b: int, ctr: Counter) -> bytes:
    r = c.get(S3 + key, headers={"Range": f"bytes={a}-{b}"}); r.raise_for_status()
    ctr.bytes += len(r.content); ctr.requests += 1
    return r.content


def hdus(c, key, ctr):
    """Header cards and data offsets of every HDU, by reading one 2880-byte block at a time (headers only)."""
    out, pos = [], 0
    while True:
        blocks, cards = b"", []
        while True:
            try: blk = rng(c, key, pos + len(blocks), pos + len(blocks) + 2879, ctr)
            except httpx.HTTPStatusError: return out
            blocks += blk
            if b"END" + b" " * 77 in blk or any(blk[i:i + 80].startswith(b"END ") for i in range(0, 2880, 80)): break
        h = fits.Header.fromstring(blocks.decode("ascii", "ignore"))
        n = abs(h["BITPIX"]) // 8
        dims = [h[f"NAXIS{i}"] for i in range(1, h["NAXIS"] + 1)]
        size = n * int(np.prod(dims)) if dims else 0
        size += h.get("PCOUNT", 0)
        out.append({"name": h.get("EXTNAME", "PRIMARY"), "header": h, "data_off": pos + len(blocks), "dims": dims, "bitpix": h["BITPIX"], "size": size})
        pos += len(blocks) + ((size + 2879) // 2880) * 2880
        if pos >= out[0].get("file_size", 1 << 62): return out


def s3_cutout(c, key, ra, dec, ctr, svc_hdr, svc_shape):
    """Read the box the service used (from the CRPIX shift) with one range request per image row; also read FLAGS, EPSF and WCS-WAVE whole."""
    from astropy.wcs import WCS
    info = hdus(c, key, ctr)
    full = {x["name"]: x for x in info}
    img = full["IMAGE"]
    nx, ny = img["dims"]
    xa = int(round(img["header"]["CRPIX1"] - svc_hdr["CRPIX1"]))
    ya = int(round(img["header"]["CRPIX2"] - svc_hdr["CRPIX2"]))
    ny_c, nx_c = svc_shape
    w = WCS(img["header"], relax=True).celestial
    x0, y0 = w.all_world2pix(ra, dec, 0)
    own = [int(round(x0 - (nx_c - 1) / 2)), int(round(y0 - (ny_c - 1) / 2))]
    planes = {}
    for name in ("IMAGE", "VARIANCE", "ZODI"):
        x = full[name]
        # Read one image row from the stored file.
        def row(y, x=x):
            o = x["data_off"] + (y * nx + xa) * 4
            return np.frombuffer(rng(c, key, o, o + nx_c * 4 - 1, ctr), dtype=">f4")
        planes[name] = np.array([row(y) for y in range(ya, ya + ny_c)])
    whole = {}
    for name in ("FLAGS", "EPSF", "WCS-WAVE"):
        x = full[name]
        whole[name] = len(rng(c, key, x["data_off"], x["data_off"] + x["size"] - 1, ctr))
    return planes, {"service_box_origin_xy": [xa, ya], "box_from_target_wcs_origin_xy": own}, whole


# Compare the cost of the two ways of getting a cutout and write the result; refuses to overwrite.
def main():
    if OUT.exists(): sys.exit("route_comparison.json exists")
    d = json.loads((ROOT / "submission" / "method_v2" / "calibration_fields.json").read_text())["fields"][FIELD]
    q = rb.sia_query(d["ra"], d["dec"], rb.Budget(600), online=True, cache=archive.DATA_DIR / "cache" / "method_v2")
    obs = [o for o in q["observations"] if o["detector"] == d["detector"]][:5]
    rows = []
    scratch = Path(sys.argv[1]); scratch.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120, follow_redirects=True) as c:
        for o in obs:
            t = time.time()
            r = c.get(o["access_url"], params={"center": f"{d['ra']},{d['dec']}", "size": str(SIZE)}); r.raise_for_status()
            t_srv = time.time() - t
            data = r.content
            (scratch / (o["obs_id"] + ".fits")).write_bytes(data)
            key = o["access_url"].split("/spherex/")[1]
            ctr = Counter()
            hs = fits.open(io.BytesIO(data))
            t = time.time()
            planes, box, whole = s3_cutout(c, key, d["ra"], d["dec"], ctr, hs["IMAGE"].header, hs["IMAGE"].data.shape)
            t_s3 = time.time() - t
            cmp = {}
            for name, s in planes.items():
                a = hs[name].data.astype(np.float32); s = s.astype(np.float32)
                same = bool(np.array_equal(np.isnan(a), np.isnan(s)) and np.array_equal(a[np.isfinite(a)], s[np.isfinite(s)]))
                both = np.isfinite(a) & np.isfinite(s)
                cmp[name] = {"identical": same, "max_abs_diff": float(np.max(np.abs(a[both] - s[both]))) if both.any() else None, "shape": list(a.shape)}
            rows.append({"obs_id": o["obs_id"], "service_seconds": round(t_srv, 2), "service_bytes": len(data),
                         "service_sha256": hashlib.sha256(data).hexdigest(), "s3_seconds": round(t_s3, 2), "s3_bytes": ctr.bytes,
                         "s3_requests": ctr.requests, "s3_bytes_whole_hdus_flags_epsf_wcswave": whole, "box": box,
                         "s3_file_bytes": int(c.head(S3 + key).headers["content-length"]), "pixel_comparison": cmp, "service_hdus": [h.name for h in hs]})
            print(rows[-1]["obs_id"], rows[-1]["service_seconds"], rows[-1]["service_bytes"], rows[-1]["s3_seconds"], rows[-1]["s3_bytes"], rows[-1]["s3_requests"], {k: v["identical"] for k, v in cmp.items()}, flush=True)
    OUT.write_text(json.dumps({"title": "Phase 2: cutout service versus AWS open-data bucket (calibration data)", "run_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                               "bucket": "s3://nasa-irsa-spherex (no-sign-request, read through HTTPS byte ranges)", "cutout_deg": SIZE, "rows": rows}, indent=1))

if __name__ == "__main__":
    main()

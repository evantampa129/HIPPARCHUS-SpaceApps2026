"""Real before/after thumbnails for the three home cards and the home blink, made from the STORED SPHEREx cutouts only (no archive access, no AI, no synthetic image).

    HIPPARCHUS_CHALLENGE_CACHE=../data/cache HIPPARCHUS_OFFLINE=1 HIPPARCHUS_PUBLIC=1 python scripts/make_case_thumbs.py [--write]

For RW Aurigae and WISE 0855-0714 the two images are the two exposures of the pair the card talks about (the same render the app shows). Barnard's Star has no valid pair (the comparison is
refused), so its two thumbnails are its first and last exposure, drawn with the flagged pixels marked. Writes frontend/src/assets/cases/*.webp and frontend/src/caseThumbs.json (dates, wavelength).
"""
import io
import json
import sys
from pathlib import Path

from PIL import Image

# Repository root, the folder of the thumbnails and the metadata file the app reads.
ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "frontend" / "src" / "assets" / "cases"
OUT = ROOT / "frontend" / "src" / "caseThumbs.json"
# Side of each square thumbnail in pixels.
SIZE = 288
# Display name of each card star.
STAR = {"rw_aur": "RW Aurigae", "barnard": "Barnard's Star", "wise0855": "WISE 0855-0714"}
# Stars too faint to see on a scale that ends at the brightest pixel, and how far above the source's own peak that scale ends instead.
FAINT = {"wise0855": 2.0}


# Resize a rendered PNG to the thumbnail size and encode it as WebP.
def _webp(png: bytes) -> bytes:
    im = Image.open(io.BytesIO(png)).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "WEBP", quality=82, method=6)
    return b.getvalue()


# Render the before and after thumbnails of the three cards through the app's own routes, with their date and wavelength.
def build() -> tuple[dict, dict[str, bytes]]:
    from fastapi.testclient import TestClient
    from hipparchus import api
    c = TestClient(api.app)
    targets = {t["id"]: t for t in c.get("/targets").json()}
    meta, files = {}, {}
    for tid in ("rw_aur", "wise0855", "barnard"):
        t = targets[tid]
        r = c.get("/analyze", params=dict(ra=t["ra"], dec=t["dec"], detector=t["detector"])).json()
        aid, eps = r["analysis_id"], {e["obs_id"]: e for e in r["epochs"]}
        comps = r["comparisons"]
        if tid == "rw_aur":
            i = max(range(len(comps)), key=lambda k: comps[k].get("flux_ratio") or 0)
        elif tid == "wise0855":
            i = max(range(len(comps)), key=lambda k: abs(comps[k].get("significance") or 0))
        else:
            i = None
        import numpy as np
        from hipparchus import render
        A = api._get(aid)
        if i is not None:
            p = comps[i]
            ea, eb = eps[p["a"]], eps[p["b"]]
            pair = (A["comparisons"] + A["null_tests"])[i]
            images = [pair["_arrays"]["a"], pair["_arrays"]["b"]]
            note = "the pair the card talks about"
        else:
            ordered = sorted(r["epochs"], key=lambda e: e["mjd"])
            ea, eb = ordered[0], ordered[-1]
            images = None
            note = "first and last exposure; flagged pixels are marked"
        full = [next(x for x in A["_epochs"] if x.obs_id == e["obs_id"]) for e in (ea, eb)]
        # One scale for both pictures of a card, so the pair compares like with like.
        if images is None:
            images = [np.nan_to_num(e.image, nan=np.nan) for e in full]
            usable = [np.where(e.bad, np.nan, e.image) for e in A["_epochs"] if e.usable]
            lim = render.stretch_limits(*(usable or [A["_epochs"][0].image]))
        else:
            lim = render.stretch_limits(*images)
        if tid in FAINT:   # a faint source: the shared scale starts at the sky level and ends at the source, so one bright pixel does not turn the card black
            joined = np.concatenate([np.asarray(x)[np.isfinite(x)].ravel() for x in images])
            peak = max(float(np.nanmax(x[x.shape[0] // 2 - 2:x.shape[0] // 2 + 3, x.shape[1] // 2 - 2:x.shape[1] // 2 + 3])) for x in images)
            sky = float(np.percentile(joined, 50))
            lim = (sky, sky + FAINT[tid] * (peak - sky))
        for tag, e, image in zip(("a", "b"), full, images):
            filled = np.nan_to_num(image, nan=lim[0], posinf=lim[1], neginf=lim[0])
            files[f"{tid}_{tag}.webp"] = _webp(render.epoch_png(image, e.bad, e.x, e.y, lim))
            files[f"{tid}_{tag}_clean.webp"] = _webp(render.epoch_png(filled, np.zeros_like(e.bad), e.x, e.y, lim))
        meta[tid] = {"star": STAR[tid], "a": {"file": f"{tid}_a.webp", "date": ea["date_obs"][:10], "obs_id": ea["obs_id"]},
                     "b": {"file": f"{tid}_b.webp", "date": eb["date_obs"][:10], "obs_id": eb["obs_id"]},
                     "wavelength_um": round(ea["wavelength_um"], 3), "detector": t["detector"].split("-")[-1], "release": "+".join(sorted({x["provenance"]["obs"]["release"].replace("spherex_", "").upper() for x in (ea, eb)})), "note": note,
                     "clean": {"a": f"{tid}_a_clean.webp", "b": f"{tid}_b_clean.webp"}}
    return meta, files


# Print the metadata, or with --write save the images and the JSON.
def main() -> int:
    meta, files = build()
    text = json.dumps({"_note": "Made by backend/scripts/make_case_thumbs.py from the stored SPHEREx cutouts. Real data only.", "cases": meta}, indent=2) + "\n"
    if "--write" not in sys.argv:
        print(text)
        return 0
    ASSETS.mkdir(parents=True, exist_ok=True)
    for n, b in files.items():
        (ASSETS / n).write_bytes(b)
    OUT.write_text(text)
    print(f"wrote {len(files)} images and {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

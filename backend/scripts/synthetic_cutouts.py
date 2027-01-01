"""SYNTHETIC offline cutout dataset for the offline demonstration and the candidates E2E. NOT SPHEREx DATA, NOT EVIDENCE.

Every pixel is generated here from a seeded random number generator (seed = SHA-256 of the exposure name). What is copied from stored
records is only METADATA that the application needs to find a file: exposure names, detectors, mid-exposure MJDs, product URLs of the stored
archive listings. No file is downloaded and no real image is read. The FITS files carry SYNTH = T in the primary header and the dataset
carries cache/SYNTHETIC_CUTOUTS.json, which the candidate API and the application use to label what they serve (see candidates_api.synthetic_marker).

    python backend/scripts/synthetic_cutouts.py --out <new directory>      # build (refuses to overwrite); the browser suites and the tests build their own copy
    python backend/scripts/synthetic_cutouts.py --check <directory>        # verify against its DEMO_MANIFEST.json
    python backend/scripts/synthetic_cutouts.py --digests <directory>      # print the SHA-256 of every file (backend/tests/fixtures/synthetic_offline.digests.json)

The output is deterministic (seeded noise, no clock): backend/tests/test_synthetic_cutouts.py compares a fresh build with the committed digests, so
what the E2E suites serve is exactly what a reviewer can regenerate. The pixels are not committed: a patch of source files cannot carry FITS files.

The layout is that of the real offline demonstration (cache/, manifests/, DEMO_MANIFEST.json), so the same environment variables select it:
    HIPPARCHUS_OFFLINE=1 HIPPARCHUS_SYNTHETIC_CUTOUTS=1 HIPPARCHUS_CACHE_DIR=<dir>/cache HIPPARCHUS_RUNTIME_MANIFEST_DIR=<dir>/manifests
    HIPPARCHUS_DEMO_DIR=<dir>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "offline-demo/1"
LABEL = ("SYNTHETIC offline demonstration dataset: generated pixels that imitate the layout of SPHEREx cutouts. NOT SPHEREx data and NOT "
         "scientific evidence; it exists only so that the application and its browser tests can run offline and deterministically.")
NOT_A_VALIDATION = "Synthetic pixels cannot validate a method or support any astrophysical statement. Nothing here validates a method."
SYNTH_URL = "synthetic-fixture://{key}"

# The two preset targets of the application (api.TARGETS) and the exposures we generate for each.
RW_AUR = {"id": "rw_aur", "ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1", "listing": "obs_76.9560_+30.4010.json"}
BARNARD = {"id": "barnard", "ra": 269.4463, "dec": 4.7667, "detector": "SPHEREx-D6", "listing": "obs_269.4463_+4.7667.json"}
# Four D1 epochs: A, B, C sit at one wavelength (3 comparable pairs), D at another (refused against each of them).
RW_AUR_EPOCHS = {"2025W36_1A_0233_2": 1.100, "2026W10_2B_0591_3": 1.100, "2026W37_1A_0234_2": 1.100, "2026W10_2B_0591_4": 1.250}
BARNARD_EPOCHS = 2                       # the two earliest D6 exposures of the stored listing; both carry saturated pixels: the tool refuses them
CANDIDATE = "hc-6f2e8ca680bf"            # its five exposures of the development field; the second candidate shares three of them
SECOND_CANDIDATE = "hc-8df9b490a668"

PLANES = {  # SPHEREx FLAGS bit names (the published mask definition); the bit values are what the application decodes
    "TRANSIENT": 0, "OVERFLOW": 1, "SUR_ERROR": 2, "NONFUNC": 6, "DICHROIC": 7, "MISSING_DATA": 9, "HOT": 10, "COLD": 11, "FULLSAMPLE": 12,
    "PHANMISS": 14, "NONLINEAR": 15, "PERSIST": 17, "OUTLIER": 19, "CROSSTALK": 20, "SOURCE": 21, "GHOST": 22, "GHOST_FPA": 23, "GHOST_EXT": 24,
    "STREAK": 25, "BLOOM": 26, "SNOWBALL": 27, "HALO": 28}
NSIDE_STAMP = 29                         # the preset cutouts
NSIDE_FIELD = 61                         # the development-field exposures hold both candidates


# SHA-256 of a file, as hex.
def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# Random generator seeded from an observation ID, so the same ID always gives the same noise.
def _rng(obs_id: str) -> np.random.Generator:
    return np.random.default_rng(int(hashlib.sha256(("synthetic|" + obs_id).encode()).hexdigest()[:16], 16))


# Convert a modified Julian date to an ISO time string.
def _mjd_to_date(mjd: float) -> str:
    from astropy.time import Time
    return Time(mjd, format="mjd").isot[:23]


def write_cutout(path: Path, *, obs_id: str, detector: int, mjd: float, centre: tuple[float, float], stars: list[tuple[float, float]], nside: int,
                 wavelength_um: float, saturate_at_first_star: bool = False) -> None:
    """One synthetic exposure: sky + zodi + noise, a Gaussian 'star' at each position in `stars`, a few flag-plane pixels, a plain TAN WCS."""
    rng = _rng(obs_id)
    scale = 6.15 / 3600.0
    cx = (nside - 1) / 2 + float(rng.uniform(-0.4, 0.4))
    cy = (nside - 1) / 2 + float(rng.uniform(-0.4, 0.4))
    hdr = fits.Header()
    hdr["WCSAXES"] = 2
    hdr["CRPIX1"], hdr["CRPIX2"] = cx + 1, cy + 1
    hdr["PC1_1"], hdr["PC1_2"], hdr["PC2_1"], hdr["PC2_2"] = -scale, 0.0, 0.0, scale
    hdr["CDELT1"], hdr["CDELT2"] = 1.0, 1.0
    hdr["CUNIT1"], hdr["CUNIT2"] = "deg", "deg"
    hdr["CTYPE1"], hdr["CTYPE2"] = "RA---TAN", "DEC--TAN"
    hdr["CRVAL1"], hdr["CRVAL2"] = centre
    hdr["LONPOLE"], hdr["RADESYS"] = 180.0, "ICRS"
    wcs = WCS(hdr)
    yy, xx = np.mgrid[0:nside, 0:nside]
    sky = np.zeros((nside, nside))
    first = None
    for ra, dec in stars:
        x, y = wcs.world_to_pixel_values(ra % 360.0, dec)
        first = first or (float(x), float(y))
        sky += 2.0 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.3 ** 2))
    zodi = np.full((nside, nside), 0.34)
    image = zodi + 0.25 + sky + rng.normal(0.0, 0.03, (nside, nside))
    variance = np.full((nside, nside), 0.0009) + 0.0002 * np.clip(sky, 0, None)
    flags = np.zeros((nside, nside), dtype=np.int32)
    bit = lambda n: 1 << PLANES[n]
    for k, (ra, dec) in enumerate(stars):
        x, y = wcs.world_to_pixel_values(ra % 360.0, dec)
        xi, yi = int(round(float(x))), int(round(float(y)))
        # We keep the pipeline-rejecting planes outside the 2-pixel aperture of the target, so an exposure passes the quality checks, but a
        # reader still sees set pixels of the named planes in the stamp around it. SOURCE (not rejecting) marks the star itself.
        flags[max(yi - 2, 0):yi + 3, max(xi - 2, 0):xi + 3] |= bit("SOURCE")
        flags[yi + 4:yi + 7, xi + 4:xi + 7] |= bit("TRANSIENT")
        flags[yi - 6:yi - 4, xi - 3:xi + 1] |= bit("HALO")
        flags[yi + 3, xi - 7:xi - 4] |= bit("OUTLIER")
        flags[yi - 4:yi - 2, xi + 5:xi + 7] |= bit("DICHROIC")
    if saturate_at_first_star and first is not None:
        xi, yi = int(round(first[0])), int(round(first[1]))
        flags[yi - 1:yi + 2, xi - 1:xi + 2] |= bit("OVERFLOW")           # saturation on the target: the application must refuse to compare it
    for _ in range(12):                                                    # scattered hot pixels, away from the first target
        flags[int(rng.integers(0, nside)), int(rng.integers(0, nside))] |= bit("HOT")
    if first is not None:
        xi, yi = int(round(first[0])), int(round(first[1]))
        flags[yi - 2:yi + 3, xi - 2:xi + 3] &= ~bit("HOT")

    ih = hdr.copy()
    ih["EXTNAME"], ih["BUNIT"] = "IMAGE", "MJy / sr"
    ih["DETECTOR"], ih["OBSID"] = detector, obs_id
    ih["PSF_FWHM"] = 7.5
    ih["DATE-OBS"], ih["MJD-OBS"], ih["MJD-AVG"] = _mjd_to_date(mjd), mjd, mjd
    ih["SYNTH"] = (True, "generated test data, not SPHEREx")
    # The spectral WCS (key W): a lookup table on a 9 x 9 grid of parent-detector pixels; we make it constant so that the wavelength at the
    # target is exactly the value asked for, and the parent offset puts the cutout inside the grid.
    for k, v in {"WCSAXESW": 2, "WCSNAMEW": "SYNTHETIC per-pixel wavelength and bandwidth", "CRPIX1W": -170.0, "CRPIX2W": -1873.0 + 1700.0,
                 "CDELT1W": 1, "CDELT2W": 1, "CUNIT1W": "um", "CUNIT2W": "um", "CTYPE1W": "WAVE-TAB", "CTYPE2W": "WAVE-TAB", "CRVAL1W": 1, "CRVAL2W": 1,
                 "PV1_3W": 1, "PV2_3W": 2, "PS1_0W": "WCS-WAVE", "PS2_0W": "WCS-WAVE", "PS1_1W": "VALUES", "PS2_1W": "VALUES", "PS1_2W": "X",
                 "PS2_2W": "Y"}.items():
        ih[k] = v
    grid = np.array([1, 256, 511, 766, 1021, 1275, 1530, 1785, 2040], dtype=np.int32)
    values = np.zeros((1, 9, 9, 2), dtype=np.float32)
    values[..., 0], values[..., 1] = wavelength_um, wavelength_um / 50.0
    table = fits.BinTableHDU.from_columns([
        fits.Column(name="X", format="9J", array=grid[None, :], dim="(9)"), fits.Column(name="Y", format="9J", array=grid[None, :], dim="(9)"),
        fits.Column(name="VALUES", format="162E", array=values.reshape(1, -1), dim="(2,9,9)")], name="WCS-WAVE")
    table.header["DETECTOR"] = str(detector)
    fh = fits.Header()
    for name, b in PLANES.items():
        fh[f"MSKN{b:04d}"], fh[f"MSKM{b:04d}"], fh[f"MSKD{b:04d}"] = name, 1 << b, f"synthetic flag plane {name}"
    prim = fits.PrimaryHDU()
    prim.header["SYNTH"] = (True, "SYNTHETIC FIXTURE, NOT SPHEREx")
    hl = fits.HDUList([prim, fits.ImageHDU(image.astype(np.float32), header=ih, name="IMAGE"), fits.ImageHDU(flags, header=fh, name="FLAGS"),
                       fits.ImageHDU(variance.astype(np.float32), name="VARIANCE"), fits.ImageHDU(zodi.astype(np.float32), name="ZODI"), table])
    path.parent.mkdir(parents=True, exist_ok=True)
    hl.writeto(path, overwrite=False, output_verify="silentfix")


# Mean position of a list of points.
def _centre(positions: list[tuple[float, float]]) -> tuple[float, float]:
    return float(np.mean([p[0] for p in positions])), float(np.mean([p[1] for p in positions]))


# Generate the synthetic evidence folder with its cutouts and manifest.
def build(out: Path) -> dict:
    sys.path.insert(0, str(ROOT / "backend"))
    from hipparchus import archive, cutouts
    if out.exists():
        raise SystemExit(f"{out} exists; not overwriting (remove it on purpose to rebuild)")
    cache, man = out / "cache", out / "manifests"
    cache.mkdir(parents=True)
    man.mkdir()
    files, listings = [], []
    size = cutouts.DEFAULT_SIZE_DEG

    # Write one synthetic cutout and add it to the manifest.
    def put(role, target, key, obs_id, detector, release, mjd, **kw):
        fp = cache / f"{key}.fits"
        write_cutout(fp, obs_id=obs_id, detector=int(detector[-1]), mjd=mjd, **kw)
        meta = {"url": SYNTH_URL.format(key=key), "sha256": sha256(fp), "bytes": fp.stat().st_size, "synthetic": True}
        (cache / f"{key}.json").write_text(json.dumps(meta))
        files.append({"role": role, "target": target, "obs_id": obs_id, "release": release, "detector": detector, "mjd_mid": mjd, "cache_key": key,
                      "fits_sha256": meta["sha256"], "bytes": meta["bytes"], "product_url": None, "cutout_url": meta["url"]})

    for t in (RW_AUR, BARNARD):
        lst = json.loads((ROOT / "data" / "manifests" / t["listing"]).read_text())
        by = {o["obs_id"]: o for o in lst["observations"] if o["detector"] == t["detector"]}
        chosen = [by[i] for i in RW_AUR_EPOCHS] if t["id"] == "rw_aur" else sorted(by.values(), key=lambda o: o["mjd_mid"])[:BARNARD_EPOCHS]
        for o in chosen:
            key = cutouts._key(o["access_url"], t["ra"], t["dec"], size)
            lam = RW_AUR_EPOCHS.get(o["obs_id"], 2.0)
            put("preset_epoch", t["id"], key, o["obs_id"], o["detector"], o["release"], o["mjd_mid"], centre=(t["ra"], t["dec"]), stars=[(t["ra"], t["dec"])],
                nside=NSIDE_STAMP, wavelength_um=lam, saturate_at_first_star=t["id"] == "barnard")
        keep = {o["obs_id"] for o in chosen}
        sub = dict(lst)
        sub["observations"] = [o for o in lst["observations"] if o["obs_id"] in keep and o["detector"] == t["detector"]]
        sub["demo_subset"] = {"original_n_observations": len(lst["observations"]), "kept": sorted(keep),
                              "note": "SYNTHETIC dataset: observation records are the stored listing's metadata, verbatim; the cutouts are generated"}
        outp = archive._manifest_path(t["ra"], t["dec"], man)
        outp.write_text(json.dumps(sub, indent=1) + "\n")
        listings.append({"target": t["id"], "file": f"manifests/{outp.name}", "sha256": sha256(outp), "source_listing_sha256": sha256(ROOT / "data" / "manifests" / t["listing"]),
                         "n_original": len(lst["observations"]), "n_kept": len(sub["observations"]), "comparable_pairs": []})

    # --- the development-field exposures of candidate 1 (names, detectors and MJDs come from the stored field manifest); candidate 2's three shared ones are among them
    field = json.loads((ROOT / "submission" / "benchmark" / "discovery_field_manifest.json").read_text())
    cands = {c["candidate_id"]: c for c in json.loads((ROOT / "submission" / "benchmark" / "discovery_candidates.json").read_text())["candidates"]}
    import re
    obs_of = lambda c: sorted(set(re.findall(r"\b20\d\dW\d\d_\dA_\d{4}_\d\b", json.dumps(c["measurements"]))))
    positions = [(cands[c]["ra"], cands[c]["dec"]) for c in (CANDIDATE, SECOND_CANDIDATE)]
    byid = {e["obs_id"]: e for e in field["exposures"]}
    for i, o in enumerate(obs_of(cands[CANDIDATE])):
        e = byid[o]
        put("candidate_exposure", CANDIDATE, Path(e["path"]).stem, o, e["detector"], e.get("release"), e["mjd_mid"], centre=_centre(positions), stars=positions,
            nside=NSIDE_FIELD, wavelength_um=1.0 + 0.01 * i)
    shared = set(obs_of(cands[CANDIDATE])) & set(obs_of(cands[SECOND_CANDIDATE]))
    manifest = {
        "schema_version": SCHEMA, "synthetic": True, "label": LABEL, "scientific_status": "EXPERIMENTAL", "not_a_validation": NOT_A_VALIDATION,
        "provenance": {"archive": "none: generated by backend/scripts/synthetic_cutouts.py", "dois": {},
                       "acknowledgment": "The observation records in manifests/ are metadata of stored IRSA listings of SPHEREx (NASA/IPAC Infrared Science Archive); every pixel is synthetic."},
        "redistribution": {"status": "UNVERIFIED", "note": "The pixels are generated and free to share; the listing metadata comes from IRSA records whose redistribution terms were not verified."},
        "selection": {"rw_aur": "4 synthetic D1 epochs: three at 1.100 um (3 comparable pairs) and one at 1.250 um (refused by the wavelength rule)",
                      "barnard": "the 2 earliest D6 exposures of the stored listing, with synthetic saturated pixels on the target: the application must refuse to compare them",
                      "candidate": f"the {len(obs_of(cands[CANDIDATE]))} exposures of {CANDIDATE}; {len(shared)} are shared with {SECOND_CANDIDATE}"},
        "files": files, "listings": listings,
        "unavailable_offline": [
            "All-Sky Explorer: the sky viewer and its HiPS layers need the network; offline it shows its own unavailable message.",
            "Any target other than RW Aurigae and Barnard's Star, and any exposure not listed in DEMO_MANIFEST.json: no stored listing or cutout.",
            f"Candidate {SECOND_CANDIDATE}: only the {len(shared)} of its 65 exposures that it shares with candidate 1 are included; its other cutouts are unavailable. Its stored evidence is shown in full.",
            "WISE 0855-0714 (a preset): not included; the analysis reports that no stored listing exists offline.",
            "Live archive queries and new cutouts: disabled in offline mode (HIPPARCHUS_OFFLINE=1)."],
        "total_bytes": sum(f["bytes"] for f in files)}
    (cache / "SYNTHETIC_CUTOUTS.json").write_text(json.dumps({"synthetic": True, "label": LABEL, "generator": "backend/scripts/synthetic_cutouts.py"}, indent=1) + "\n")
    (out / "DEMO_MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def comparable_pairs(out: Path) -> None:
    """We record, in the manifest, which RW Aurigae pairs the application's own rule accepts, so a browser test can compare against it."""
    sys.path.insert(0, str(ROOT / "backend"))
    from hipparchus import quality
    from hipparchus.compare import compatibility
    m = json.loads((out / "DEMO_MANIFEST.json").read_text())
    eps = {f["obs_id"]: quality.load(str(out / "cache" / f"{f['cache_key']}.fits"), f["obs_id"], RW_AUR["ra"], RW_AUR["dec"]) for f in m["files"] if f["target"] == "rw_aur"}
    ids = sorted(eps, key=lambda i: eps[i].mjd)
    pairs = [[a, b] for i, a in enumerate(ids) for b in ids[i + 1:] if compatibility(eps[a], eps[b]).comparable]
    if len(pairs) != 3:
        raise SystemExit(f"expected 3 comparable synthetic RW Aurigae pairs, got {len(pairs)}")
    for l in m["listings"]:
        if l["target"] == "rw_aur":
            l["comparable_pairs"] = pairs
    (out / "DEMO_MANIFEST.json").write_text(json.dumps(m, indent=1) + "\n")


# SHA-256 of every file under a folder, keyed by relative path.
def digests(out: Path) -> dict[str, str]:
    return {p.relative_to(out).as_posix(): sha256(p) for p in sorted(out.rglob("*")) if p.is_file()}


# Check a generated folder against its manifest and return an error count.
def check(out: Path) -> int:
    m = json.loads((out / "DEMO_MANIFEST.json").read_text())
    bad, expected = [], {"DEMO_MANIFEST.json", "cache/SYNTHETIC_CUTOUTS.json"}
    if not m.get("synthetic") or not (out / "cache" / "SYNTHETIC_CUTOUTS.json").is_file():
        bad.append("not marked synthetic")
    for f in m["files"]:
        for ext in (".fits", ".json"):
            p = out / "cache" / f"{f['cache_key']}{ext}"
            expected.add(f"cache/{p.name}")
            if not p.is_file() or (ext == ".fits" and sha256(p) != f["fits_sha256"]):
                bad.append(p.name)
        if fits.getheader(out / "cache" / f"{f['cache_key']}.fits", 0).get("SYNTH") is not True:
            bad.append(f"{f['cache_key']}.fits is not marked SYNTHETIC")
    for l in m["listings"]:
        expected.add(l["file"])
        if sha256(out / l["file"]) != l["sha256"]:
            bad.append(l["file"])
    extra = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file() and str(p.relative_to(out)) not in expected)
    print("mismatch:", bad, "unlisted files:", extra)
    return 1 if bad or extra else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--check", type=Path)
    ap.add_argument("--digests", type=Path)
    a = ap.parse_args()
    if a.digests:
        print(json.dumps(digests(a.digests.resolve()), indent=1, sort_keys=True))
        sys.exit(0)
    if a.check:
        sys.exit(check(a.check))
    if not a.out:
        ap.error("--out or --check")
    mf = build(a.out.resolve())
    comparable_pairs(a.out.resolve())
    print(f"built {len(mf['files'])} synthetic cutouts, {mf['total_bytes'] / 1e6:.2f} MB, in {a.out}")

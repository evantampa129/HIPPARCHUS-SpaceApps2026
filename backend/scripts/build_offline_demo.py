"""Build the offline demonstration dataset from cutouts that are ALREADY in the local cache.

We copy, byte for byte, a few verified cutouts and their sidecars into demo/offline/cache, write the matching archive
listings (the stored observation records, verbatim, restricted to the demo exposures) into demo/offline/manifests, and
record every file's SHA-256, product URL and cutout URL in demo/offline/DEMO_MANIFEST.json. Nothing is downloaded, recomputed or edited.

    python backend/scripts/build_offline_demo.py            # build (needs the local cache), refuses to overwrite
    python backend/scripts/build_offline_demo.py --check    # verify demo/offline against its manifest (no cache needed)

Run the app on it with:  HIPPARCHUS_OFFLINE=1 HIPPARCHUS_CACHE_DIR=demo/offline/cache HIPPARCHUS_RUNTIME_MANIFEST_DIR=demo/offline/manifests
                         HIPPARCHUS_DEMO_DIR=demo/offline
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

from hipparchus.protection import is_protected_name

# Repository root, demo output folder and manifest schema name.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
DEMO = ROOT / "demo" / "offline"
SCHEMA = "offline-demo/1"

# We chose the smallest set that still supports every step of the journey (see the selection notes in the manifest).
RW_AUR_EPOCHS = ["2025W36_1A_0233_2", "2026W10_2B_0591_3", "2026W37_1A_0234_2", "2026W10_2B_0591_4"]   # 3 comparable pairs
BARNARD_EPOCHS = 2                       # the two earliest cached D6 exposures: the tool must REFUSE to compare them
CANDIDATE = "hc-6f2e8ca680bf"            # its 5 exposures of the development field

# What the offline demo cannot do, written into its manifest.
UNAVAILABLE = [
    "All-Sky Explorer: the sky viewer and its HiPS layers need the network; offline it shows its own unavailable message.",
    "Any target other than RW Aurigae and Barnard's Star, and any exposure not listed in DEMO_MANIFEST.json: no stored listing or cutout.",
    "Candidate hc-8df9b490a668: only the 3 of its 65 exposures that it shares with candidate 1 are included; its other cutouts are unavailable. Its stored evidence is shown in full.",
    "WISE 0855-0714 (a preset): not included; the analysis reports that no stored listing exists offline.",
    "Live archive queries and new cutouts: disabled in offline mode (HIPPARCHUS_OFFLINE=1).",
]


# SHA-256 of a file's bytes.
def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# Copy the chosen cached cutouts and listings into the demo folder and write its manifest.
def build() -> None:
    import re as _re

    from hipparchus import api, archive, cutouts, quality
    from hipparchus.compare import compatibility
    if DEMO.exists():
        raise SystemExit(f"{DEMO} exists; not overwriting (remove it on purpose to rebuild)")
    cache = cutouts.CACHE_DIR
    size = cutouts.DEFAULT_SIZE_DEG
    files, listings = [], []
    (DEMO / "cache").mkdir(parents=True)
    (DEMO / "manifests").mkdir()

    # Copy one cached cutout and its sidecar into the demo after checking the sidecar hash, and record it.
    def take(role: str, target: str, key: str, obs_id: str, detector: str | None, source_url: str, release: str | None, mjd) -> None:
        fits, side = cache / f"{key}.fits", cache / f"{key}.json"
        meta = json.loads(side.read_text())
        if sha256(fits) != meta["sha256"]:
            raise SystemExit(f"{fits.name}: cache hash does not match its sidecar; refusing to package")
        shutil.copyfile(fits, DEMO / "cache" / fits.name)
        shutil.copyfile(side, DEMO / "cache" / side.name)
        files.append({"role": role, "target": target, "obs_id": obs_id, "release": release, "detector": detector, "mjd_mid": mjd,
                      "cache_key": key, "fits_sha256": meta["sha256"], "bytes": fits.stat().st_size, "product_url": source_url,
                      "cutout_url": meta["url"]})

    # --- the two preset targets: the stored listing restricted to the demo exposures, records verbatim
    for t in api.TARGETS[:2]:
        lst = json.loads(archive._manifest_path(t["ra"], t["dec"]).read_text())
        by = {o["obs_id"]: o for o in lst["observations"] if o["detector"] == t["detector"]}
        cached = [o for o in sorted(by.values(), key=lambda o: o["mjd_mid"]) if (cache / f"{cutouts._key(o['access_url'], t['ra'], t['dec'], size)}.fits").exists()]
        chosen = [by[i] for i in RW_AUR_EPOCHS] if t["id"] == "rw_aur" else cached[:BARNARD_EPOCHS]
        eps = {}
        for o in chosen:
            key = cutouts._key(o["access_url"], t["ra"], t["dec"], size)
            take("preset_epoch", t["id"], key, o["obs_id"], o["detector"], o["access_url"], o["release"], o["mjd_mid"])
            eps[o["obs_id"]] = quality.load(str(cache / f"{key}.fits"), o["obs_id"], t["ra"], t["dec"])
        pairs = [(a, b) for i, a in enumerate(eps) for b in list(eps)[i + 1:] if compatibility(eps[a], eps[b]).comparable]
        if t["id"] == "rw_aur" and len(pairs) < 3:
            raise SystemExit("the RW Aurigae demo epochs no longer form 3 comparable pairs")
        if t["id"] == "barnard" and pairs:
            raise SystemExit("the Barnard demo epochs were expected to be refused")
        keep = {o["obs_id"] for o in chosen}
        sub = dict(lst)
        sub["observations"] = [o for o in lst["observations"] if o["obs_id"] in keep and o["detector"] == t["detector"]]
        sub["demo_subset"] = {"original_n_observations": len(lst["observations"]), "kept": sorted(keep),
                              "note": "observation records verbatim; only the demo exposures are kept"}
        out = archive._manifest_path(t["ra"], t["dec"], DEMO / "manifests")
        out.write_text(json.dumps(sub, indent=1) + "\n")
        listings.append({"target": t["id"], "file": f"manifests/{out.name}", "sha256": sha256(out), "source_listing_sha256": sha256(archive._manifest_path(t["ra"], t["dec"])),
                         "n_original": len(lst["observations"]), "n_kept": len(sub["observations"]), "comparable_pairs": [list(p) for p in pairs]})

    # --- the development-field exposures of candidate 1 (paths come from the stored field manifest)
    field = json.loads((ROOT / "submission" / "benchmark" / "discovery_field_manifest.json").read_text())
    cands = json.loads((ROOT / "submission" / "benchmark" / "discovery_candidates.json").read_text())["candidates"]
    rec = next(c for c in cands if c["candidate_id"] == CANDIDATE)
    obs = sorted(set(_re.findall(r"\b20\d\dW\d\d_\dA_\d{4}_\d\b", json.dumps(rec["measurements"]))))
    byid = {e["obs_id"]: e for e in field["exposures"]}
    for o in obs:
        e = byid[o]
        take("candidate_exposure", CANDIDATE, Path(e["path"]).stem, o, e.get("detector"), e["url"], e.get("release"), e.get("mjd_mid"))

    manifest = {
        "schema_version": SCHEMA,
        "label": "Offline demonstration dataset: real SPHEREx cutouts already in the local cache; no new download, nothing edited.",
        "scientific_status": "EXPERIMENTAL",
        "not_a_validation": "The data only let the application run offline. Nothing here validates a method.",
        "provenance": {"archive": "NASA/IPAC Infrared Science Archive (IRSA), SPHEREx", "dois": archive.RELEASE_DOI,
                       "acknowledgment": "This work is based on data from SPHEREx, a NASA mission, obtained from the NASA/IPAC Infrared Science Archive (IRSA); see docs/RESOURCES_AND_ATTRIBUTIONS.md for the full wording."},
        "redistribution": {"status": "UNVERIFIED",
                           "note": "IRSA lists the data as public and asks for the acknowledgment above. No explicit redistribution licence was found while preparing this package, so the package stays local and is not staged until the maintainer confirms the terms."},
        "selection": {"rw_aur": "4 D1 epochs forming 3 comparable pairs (time baselines 183 to 371 days); the smallest set with several pairs and a time baseline",
                      "barnard": "the 2 earliest cached D6 exposures; the application must refuse to compare them (saturation)",
                      "candidate": f"the {len(obs)} exposures of {CANDIDATE} in the development field"},
        "files": files, "listings": listings, "unavailable_offline": UNAVAILABLE,
        "total_bytes": sum(f["bytes"] for f in files),
        "environment": {"HIPPARCHUS_OFFLINE": "1", "HIPPARCHUS_CACHE_DIR": "demo/offline/cache", "HIPPARCHUS_RUNTIME_MANIFEST_DIR": "demo/offline/manifests", "HIPPARCHUS_DEMO_DIR": "demo/offline"},
    }
    (DEMO / "DEMO_MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"built {len(files)} cutouts, {manifest['total_bytes'] / 1e6:.1f} MB, in {DEMO.relative_to(ROOT)}")


# Verify the demo folder against its manifest: hashes, sidecars, and no unlisted files.
def check() -> int:
    m = json.loads((DEMO / "DEMO_MANIFEST.json").read_text())
    bad, expected = [], {"DEMO_MANIFEST.json"}
    for f in m["files"]:
        for ext, h in ((".fits", f["fits_sha256"]), (".json", None)):
            p = DEMO / "cache" / f"{f['cache_key']}{ext}"
            expected.add(f"cache/{p.name}")
            if not p.is_file() or (h and sha256(p) != h):
                bad.append(p.name)
        side = json.loads((DEMO / "cache" / f"{f['cache_key']}.json").read_text())
        if side["sha256"] != f["fits_sha256"] or side["url"] != f["cutout_url"]:
            bad.append(f"{f['cache_key']}.json sidecar")
    for l in m["listings"]:
        expected.add(l["file"])
        if sha256(DEMO / l["file"]) != l["sha256"]:
            bad.append(l["file"])
    extra = sorted(str(p.relative_to(DEMO)) for p in DEMO.rglob("*") if p.is_file() and str(p.relative_to(DEMO)) not in expected)
    if "PROTECTED" in json.dumps(m) or is_protected_name(json.dumps(m)):
        bad.append("protected name in manifest")
    print("mismatch:", bad, "unlisted files:", extra)
    return 1 if bad or extra else 0


if __name__ == "__main__":
    sys.exit(check() if "--check" in sys.argv else (build() or 0))

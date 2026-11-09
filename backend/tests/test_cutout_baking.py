"""The preset cutouts are fetched at image build time and checked against checksums pinned in the repository."""
import hashlib
import io
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((ROOT / "deploy" / "cutouts_manifest.json").read_text())


# Load the cutout fetch script as a module.
def _fetch_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fetch_cutouts", ROOT / "backend/scripts/fetch_cutouts.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_the_pinned_manifest_covers_every_preset_epoch():
    # RULE CHANGE: the 7 stored cutouts of the known-asteroid example of "Find moving objects" are pinned with the presets (159 + 7).
    assert MANIFEST["presets"] == {"rw_aur": 56, "barnard": 58, "wise0855": 45, "kleopatra_example": 7}
    assert MANIFEST["n_files"] == len(MANIFEST["files"]) == 166
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) and f["bytes"] > 0 for f in MANIFEST["files"].values())
    assert MANIFEST["total_bytes"] == sum(f["bytes"] for f in MANIFEST["files"].values())


def test_the_manifest_names_exactly_the_files_the_presets_read():
    from hipparchus import api, cutouts, mover_example
    want = {n for t in api.TARGETS for n in cutouts.preset_cutout_files([t])} | set(mover_example.cutout_files())
    assert set(MANIFEST["files"]) == want


# Make a fake URL opener that serves the given files by name.
def _fake(files: dict):
    def opener(url, timeout=0):
        return io.BytesIO(files[url.rsplit("/", 1)[1]])
    return opener


def test_a_verified_download_writes_the_files_and_the_cache_sidecars(tmp_path):
    f = _fetch_module()
    data = {"a.fits": b"abc", "b.fits": b"defg"}
    m = {"dataset": "x/y", "files": {k: {"sha256": hashlib.sha256(v).hexdigest(), "bytes": len(v), "url": "https://example/" + k} for k, v in data.items()}}
    mp = tmp_path / "m.json"; mp.write_text(json.dumps(m))
    assert f.fetch_all(mp, tmp_path / "out", "https://host/cutouts", _fake(data)) == 2
    assert (tmp_path / "out" / "a.fits").read_bytes() == b"abc"
    side = json.loads((tmp_path / "out" / "a.json").read_text())
    assert side["sha256"] == m["files"]["a.fits"]["sha256"] and "url" in side


def test_one_wrong_byte_stops_the_build(tmp_path):
    f = _fetch_module()
    good = {"a.fits": b"abc"}
    m = {"dataset": "x/y", "files": {"a.fits": {"sha256": hashlib.sha256(b"abc").hexdigest(), "bytes": 3, "url": "u"}}}
    mp = tmp_path / "m.json"; mp.write_text(json.dumps(m))
    with pytest.raises(SystemExit, match="checksum or size differs"):
        f.fetch_all(mp, tmp_path / "out", "https://host/c", _fake({"a.fits": b"abd"}))
    with pytest.raises(SystemExit):
        f.fetch_all(mp, tmp_path / "out2", "https://host/c", _fake({"a.fits": b"abcd"}))
    assert good  # the matching case is the previous test


def test_the_live_image_fetches_and_verifies_at_build_and_the_staging_ships_the_inputs():
    d = (ROOT / "deploy" / "Dockerfile.live").read_text()
    assert "fetch_cutouts.py /tmp/cutouts_manifest.json data/cache" in d
    s = (ROOT / "deploy" / "deploy_space.sh").read_text()
    assert "deploy/cutouts_manifest.json" in s and "backend/scripts/fetch_cutouts.py" in s


def test_a_baked_file_that_matches_the_manifest_is_not_downloaded(tmp_path):
    f = _fetch_module()
    data = {"a.fits": b"abc", "b.fits": b"defg"}
    m = {"dataset": "x/y", "files": {k: {"sha256": hashlib.sha256(v).hexdigest(), "bytes": len(v), "url": "https://example/" + k} for k, v in data.items()}}
    mp = tmp_path / "m.json"; mp.write_text(json.dumps(m))
    out = tmp_path / "out"; out.mkdir()
    (out / "a.fits").write_bytes(b"abc")                      # baked in, correct

    # Fake opener that fails the test if a file that is already baked gets downloaded.
    def opener(url, timeout=0):
        assert url.endswith("b.fits"), f"a baked file was downloaded: {url}"
        return io.BytesIO(data["b.fits"])
    assert f.fetch_all(mp, out, "https://host/c", opener) == 2
    assert json.loads((out / "a.json").read_text())["sha256"] == m["files"]["a.fits"]["sha256"]   # its sidecar is still written


def test_a_wrong_baked_file_is_replaced_by_the_download(tmp_path):
    f = _fetch_module()
    m = {"dataset": "x/y", "files": {"a.fits": {"sha256": hashlib.sha256(b"abc").hexdigest(), "bytes": 3, "url": "u"}}}
    mp = tmp_path / "m.json"; mp.write_text(json.dumps(m))
    out = tmp_path / "out"; out.mkdir()
    (out / "a.fits").write_bytes(b"xyz")
    f.fetch_all(mp, out, "https://host/c", _fake({"a.fits": b"abc"}))
    assert (out / "a.fits").read_bytes() == b"abc"


def test_staging_bakes_only_verified_preset_files_and_refuses_a_changed_one(tmp_path):
    import subprocess
    man = {"dataset": "x/y", "files": {"a.fits": {"sha256": hashlib.sha256(b"abc").hexdigest(), "bytes": 3, "url": "u"}}}
    mp = tmp_path / "m.json"; mp.write_text(json.dumps(man))
    src = tmp_path / "cache"; src.mkdir()
    (src / "a.fits").write_bytes(b"abc"); (src / "other.fits").write_bytes(b"not in the manifest")
    env = {"PATH": "/usr/bin:/bin", "HIPPARCHUS_SPACE_MODE": "live", "HIPPARCHUS_BAKE_CACHE_DIR": str(src), "HIPPARCHUS_CUTOUTS_MANIFEST": str(mp)}
    ok = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(tmp_path / "o1")], capture_output=True, text=True, env=env, timeout=300)
    assert ok.returncode == 0, ok.stderr[-400:]
    assert sorted(p.name for p in (tmp_path / "o1" / "data" / "baked").iterdir()) == [".keep", "ACKNOWLEDGEMENTS.txt", "a.fits"]
    (src / "a.fits").write_bytes(b"abd")
    bad = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(tmp_path / "o2")], capture_output=True, text=True, env=env, timeout=300)
    assert bad.returncode != 0 and "baking refused" in bad.stderr


def test_the_live_image_copies_the_baked_directory_before_the_checked_fetch():
    d = (ROOT / "deploy" / "Dockerfile.live").read_text()
    assert d.index("COPY data/baked data/cache") < d.index("python /tmp/fetch_cutouts.py")


def test_the_baked_cutouts_carry_the_sphe_rex_and_irsa_acknowledgements():
    a = (ROOT / "deploy" / "CUTOUTS_ACKNOWLEDGEMENTS.txt").read_text()
    for s in ("Spectro-Photometer for the History of the Universe", "NASA/IPAC Infrared Science Archive", "CC0", "irsa.ipac.caltech.edu/data_use_terms.html"):
        assert s in a, s
    assert 'ACKNOWLEDGEMENTS.txt' in (ROOT / "deploy" / "deploy_space.sh").read_text()

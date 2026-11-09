"""The preset cutouts are fetched at image build time and checked against checksums pinned in the repository."""
import hashlib
import io
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((ROOT / "deploy" / "cutouts_manifest.json").read_text())


def _fetch_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fetch_cutouts", ROOT / "backend/scripts/fetch_cutouts.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_the_pinned_manifest_covers_every_preset_epoch():
    assert MANIFEST["presets"] == {"rw_aur": 56, "barnard": 58, "wise0855": 45}
    assert MANIFEST["n_files"] == len(MANIFEST["files"]) == 159
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) and f["bytes"] > 0 for f in MANIFEST["files"].values())
    assert MANIFEST["total_bytes"] == sum(f["bytes"] for f in MANIFEST["files"].values())


def test_the_manifest_names_exactly_the_files_the_presets_read():
    from hipparchus import api, cutouts
    want = {n for t in api.TARGETS for n in cutouts.preset_cutout_files([t])}
    assert set(MANIFEST["files"]) == want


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

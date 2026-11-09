"""Reproducibility manifest: hashes, change detection, honest exit status, scrubbing. Offline, stdlib only."""

import json
from pathlib import Path

import pytest
from hipparchus import manifest as mf


# Temporary project root with two small input files.
@pytest.fixture
def root(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.json").write_text('{"x": 1}')
    (tmp_path / "data" / "b.txt").write_text("bbb")
    return tmp_path


# Build a manifest for the two inputs with default settings, overridable per test.
def _build(root, **kw):
    args = dict(inputs=["data/a.json", "data/b.txt"], modules=["hipparchus.manifest"], parameters={"n": 3, "seed": 7},
                exit_status=0, job_type="demo", root=root, include_git=False)
    args.update(kw)
    return mf.build_manifest(**args)


def test_records_hashes_versions_and_utc(root):
    m = _build(root)
    assert m["inputs"][0] == {"path": "data/a.json", "sha256": mf.sha256_file(root / "data/a.json"), "size_bytes": 8}
    assert m["code"]["modules"]["hipparchus.manifest"]["sha256"] == mf.sha256_file(Path(mf.__file__))
    env = m["environment"]
    assert env["python"].count(".") == 2 and "numpy" in env["packages"] and "astropy" in env["packages"]
    assert m["run"]["started_utc"].endswith("Z")


def test_content_id_is_reproducible_and_ignores_time_and_status(root):
    a = _build(root, started_utc="2026-01-01T00:00:00Z", exit_status=0)
    b = _build(root, started_utc="2027-01-01T00:00:00Z", exit_status=1)
    assert a["content_id"] == b["content_id"]
    assert _build(root, parameters={"n": 4, "seed": 7})["content_id"] != a["content_id"]
    assert _build(root, inputs=["data/b.txt", "data/a.json"])["content_id"] == a["content_id"]  # order does not matter


def test_detects_changed_and_missing_input(root):
    m = _build(root)
    assert mf.verify(m, root)["ok"] is True
    (root / "data/a.json").write_text('{"x": 2}')
    rep = mf.verify(m, root)
    assert rep["ok"] is False and {r["path"]: r["status"] for r in rep["inputs"]}["data/a.json"] == "CHANGED"
    (root / "data/b.txt").unlink()
    assert {r["path"]: r["status"] for r in mf.verify(m, root)["inputs"]}["data/b.txt"] == "MISSING"


def test_detects_edited_manifest(root):
    m = _build(root)
    m["parameters"]["n"] = 99
    rep = mf.verify(m, root)
    assert rep["self_consistent"] is False and rep["ok"] is False


def test_verify_refuses_paths_outside_root(root):
    m = _build(root)
    m["inputs"][0]["path"] = "../../etc/passwd"
    assert mf.verify(m, root)["inputs"][0]["status"] == "REFUSED"
    m["inputs"][0]["path"] = "/etc/passwd"
    assert mf.verify(m, root)["inputs"][0]["status"] == "REFUSED"


def test_exit_status_is_honest(root):
    assert _build(root, exit_status=0)["run"]["outcome"] == "ok"
    assert _build(root, exit_status=2)["run"]["outcome"] == "failed"
    assert _build(root, exit_status=-9)["run"]["outcome"] == "failed"
    unknown = _build(root, exit_status=None)["run"]
    assert unknown["exit_status"] is None and unknown["outcome"] == "unknown"
    with pytest.raises(TypeError):
        mf.build_manifest(inputs=[], root=root)       # no default: the caller must say what it observed
    with pytest.raises(TypeError):
        _build(root, exit_status=True)
    with pytest.raises(TypeError):
        _build(root, exit_status="0")


def test_input_outside_root_or_missing_is_refused(root, tmp_path_factory):
    other = tmp_path_factory.mktemp("elsewhere") / "f.txt"
    other.write_text("x")
    with pytest.raises(ValueError):
        _build(root, inputs=[other])
    with pytest.raises(FileNotFoundError):
        _build(root, inputs=["data/none.txt"])


def test_scrubs_home_and_tokens(root):
    home = str(Path.home())
    params = {"path": f"{home}/secret_project/x.fits", "hf_token": "abc", "note": "Bearer abcdefghijklmnop1234",
              "url": "https://user:pw@example.org/x", "k": "hf_" + "A" * 30, "other": "/home/someone/else/f",
              "nested": {"api_key": "zzz", "list": [f"{home}/a", "password=hunter2"]}, "sha": "a" * 64}
    m = _build(root, parameters=params, error=f"failed in {home}/x with token=abcdef123")
    blob = json.dumps(m)
    for leak in (home, "abc\"", "abcdefghijklmnop1234", "pw@", "A" * 30, "someone", "zzz", "hunter2", "abcdef123"):
        assert leak not in blob, leak
    assert m["parameters"]["sha"] == "a" * 64         # hashes survive
    assert m["parameters"]["hf_token"] == mf.REDACTED
    assert m["scrubbed"] is True


def test_jsonable_refuses_unknown_objects_and_encodes_nonfinite():
    assert mf.jsonable({"a": float("nan"), "b": float("inf")}) == {"a": "NaN", "b": "Infinity"}
    with pytest.raises(TypeError):
        mf.jsonable({"a": object()})
    with pytest.raises(TypeError):
        mf.jsonable({1: "x"})


def test_write_read_roundtrip_is_atomic(root):
    m = _build(root)
    p = root / "out" / "m.json"
    mf.write_manifest(p, m)
    assert mf.read_manifest(p) == m
    assert not list(p.parent.glob(".*.tmp"))


def test_module_hash_follows_code_on_disk(root, monkeypatch):
    (root / "mymod_for_manifest.py").write_text("X = 1\n")
    monkeypatch.syspath_prepend(str(root))
    m = _build(root, modules=["mymod_for_manifest"])
    assert mf.verify(m, root)["ok"] is True
    (root / "mymod_for_manifest.py").write_text("X = 2\n")
    rep = mf.verify(m, root)
    assert rep["modules"][0]["status"] == "CHANGED" and rep["ok"] is False
